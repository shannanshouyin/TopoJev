"""WP2. Reproject only captured depth to the pretrained 90-degree camera array.

No new waypoints are synthesized. Learned logits for the current field of view
may use context from earlier turns at this same stationary pose.
"""
from functools import lru_cache
import math
import numpy as np
import torch

from .camera import HEIGHT, WIDTH, HFOV, SCAN_STEP, wrap, check_frame

SIZE = 256
SLOTS = 360 // SCAN_STEP


@lru_cache(maxsize=SLOTS)
def ray_map(offset):
    """Map virtual pinhole rays to a real RGB-D sensor at a relative CCW yaw."""
    u = (np.arange(SIZE, dtype=np.float32) + .5) / (SIZE/2) - 1
    x, y = np.meshgrid(u, u)
    a = math.radians(offset)
    # Positive x points right. The source camera faces left of the virtual one.
    z = math.cos(a) - x * math.sin(a)
    right = math.cos(a)*x + math.sin(a)
    f = WIDTH / (2 * math.tan(math.radians(HFOV / 2)))
    valid = (z > 1e-5) & (np.abs(right)*f < WIDTH/2*z) & (np.abs(y)*f < HEIGHT/2*z)
    indices = np.flatnonzero(valid)
    col = np.floor(right[valid]*f/z[valid]+WIDTH/2).astype(int).clip(0, WIDTH-1)
    row = np.floor(y[valid]*f/z[valid]+HEIGHT/2).astype(int).clip(0, HEIGHT-1)
    # Depth is along the source optical axis. Convert it to virtual axial depth.
    return indices, row*WIDTH+col, z[valid]


def render_depth(frames, slot):
    """Prefer the most front-facing measured ray at overlaps. Never fill holes."""
    out = np.zeros(SIZE*SIZE, np.float32)
    quality = np.zeros_like(out)
    for bearing, (_, depth) in frames.items():
        offset = wrap(bearing - slot)
        if abs(offset) >= 45 + HFOV/2:
            continue
        dst, src, scale = ray_map(offset)
        sample = depth.ravel()[src]
        valid = (scale > quality[dst]) & np.isfinite(sample) & (sample > 0)
        idx = dst[valid]
        out[idx] = np.minimum(sample[valid]/scale[valid], 1.)
        quality[idx] = scale[valid]
    return out.reshape(SIZE, SIZE, 1)


class ViewCache:
    def __init__(self):
        self.clear()

    def clear(self):
        self.position = None
        self.scans = []

    def add(self, frames, position, heading, event):
        if len(frames) not in (1, SLOTS):
            raise ValueError('One forward frame or a full physical sweep required')
        if self.position is not None and not np.allclose(position, self.position, rtol=0, atol=1e-5):
            self.clear()
        self.position = np.array(position, copy=True)
        for index, frame in enumerate(frames):
            check_frame(frame)
            self.scans.append((heading + math.radians(index * SCAN_STEP),
                               'obs%d_v%d' % (event, index), frame['depth'].copy()))
        relative = {}
        for yaw, label, depth in self.scans:
            angle = wrap(math.degrees(yaw-heading))
            offset = round(angle/SCAN_STEP)*SCAN_STEP
            if abs(angle-offset) > .05:
                raise ValueError('Turn not aligned to 30-degree observation slots')
            relative[wrap(offset)] = (label, depth)
        return relative


def projected_depths(relative):
    # The network reads 12 consecutive CCW sensor keys and reorders them clockwise.
    maps = np.zeros((SLOTS,SIZE,SIZE,1), dtype=np.float32)
    observed = []
    for j in range(SLOTS):
        slot = j * SCAN_STEP
        if not any(abs(wrap(b-slot)) <= HFOV/2 for b in relative):
            continue
        maps[j] = render_depth(relative, slot)
        if np.any(maps[j] > 0):
            observed.append(j)
    return maps, observed


def combine_logits(native, calibrated):
    """Pool two predictions from the same frozen model before the usual top-5 NMS."""
    from vlnce_baselines.waypoint_pred.utils import nms
    native = native.masked_fill(~torch.isfinite(calibrated), -float('inf'))
    base = native.flatten(1).log_softmax(1).reshape_as(native)
    context = calibrated.flatten(1).log_softmax(1).reshape_as(calibrated)
    mixed = torch.logaddexp(base, context)
    # Protect one distant *existing* native peak against the short-range bias
    # of partially observed pinhole views. The original NMS still sets the cap.
    probs = base.exp()
    wrapped = torch.cat((probs[:, -1:], probs, probs[:, :1]), dim=1)
    peaks = nms(wrapped[:, None], max_predictions=5, sigma=(7., 5.))[:, 0, 1:-1]
    distances = (peaks > 0).long() * torch.arange(1, 13, device=peaks.device)
    far = distances.amax(dim=(1,2), keepdim=True)
    best = peaks.masked_fill(distances != far, -1.).flatten(1).argmax(1, keepdim=True)
    flat = mixed.flatten(1)
    protected = flat.scatter(1, best, flat.amax(1, keepdim=True) + 1.)
    # The upper half of the network's distance range starts at 1.5 m.
    return torch.where(far >= 6, protected.reshape_as(mixed), mixed)


def mask_predictor(predictor, observed, sweep, original_depth=None):
    """Mask missing keys inside the transformer and unsupported output directions."""
    def predict(rgb, depth):
        if len(rgb) != SLOTS or len(depth) != SLOTS:
            raise ValueError('WP2 requires a single agent')
        keep = torch.zeros(SLOTS, device=depth.device, dtype=torch.bool)
        keep[[(-j) % SLOTS for j in observed]] = True
        # A single agent uses one device. Keep its 12 views together.
        net = getattr(predictor, 'module', predictor)
        logits = net(rgb, depth, observed_slots=keep[None])
        bins = torch.arange(120, device=depth.device)
        allowed = keep[torch.div(bins + 5, 10, rounding_mode='floor') % SLOTS]
        if not sweep:
            allowed = allowed & (((bins*3+180)%360-180).abs() <= HFOV/2)
        if not bool(allowed.any()):
            # The softmax cannot consume an all -inf heatmap. Drop its placeholders
            # before graph insertion, leaving historical frontiers available.
            return torch.zeros_like(logits)
        logits = logits.masked_fill(~allowed[None,:,None], -float('inf'))
        if original_depth is None:
            return logits
        original = torch.zeros_like(depth)
        original[0] = original_depth[0]
        return combine_logits(net(rgb, original), logits)
    return predict


def adapt(batch, cache, frames, pos, heading, event, predictor, depth_encoder):
    relative = cache.add(frames, pos, heading, event)
    if len(frames) == SLOTS:
        # Keep the complete physical opening sweep identical to WP1.
        return predictor, dict(version='2.0', event=event, sweep=True,
                               sources=[dict(bearing_deg=b, view_id=v[0]) for b,v in relative.items()],
                               observed_slots_ccw=list(range(SLOTS)))
    maps, observed = projected_depths(relative)
    # Context alone cannot authorize candidates for a completely invalid current frame.
    if len(frames) == 1 and not np.any(np.isfinite(frames[0]['depth']) & (frames[0]['depth'] > 0)):
        observed = []
    original = depth_encoder({'depth':batch['depth']}) if observed else None
    mapped = torch.as_tensor(maps, device=batch['depth'].device)
    blank = torch.zeros_like(batch['rgb'])
    for j in range(SLOTS):
        suffix = '_%d' % (j * SCAN_STEP) if j else ''
        batch['depth'+suffix] = mapped[j:j+1]
        # RGB graph features remain bound to real images. The predictor uses depth.
        batch.setdefault('rgb'+suffix, blank)
    metadata = dict(version='2.0', event=event, sweep=False,
                    sources=[dict(bearing_deg=b, view_id=v[0]) for b,v in relative.items()],
                    observed_slots_ccw=observed,
                    valid_fraction=[round(float(np.count_nonzero(m))/m.size,4) for m in maps])
    return mask_predictor(predictor, observed, False, original), metadata
