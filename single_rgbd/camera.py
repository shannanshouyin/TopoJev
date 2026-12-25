"""One physical, registered Habitat RGB-D pair. All bearings are CCW-positive."""
import math
import numpy as np
from PIL import Image

WIDTH, HEIGHT, HFOV = 640, 480, 79
TURN_ANGLES = (-120, -90, -60, 60, 90, 120, 180)
SCAN_STEP = 30


def wrap(deg):
    return (deg + 180) % 360 - 180


def check_frame(raw):
    channels = {k for k in raw if k.startswith(('rgb', 'depth'))}
    if channels != {'rgb', 'depth'}:
        raise ValueError('Expected one RGB-D pair: %r' % channels)
    if raw['rgb'].shape != (HEIGHT, WIDTH, 3) or raw['depth'].shape != (HEIGHT, WIDTH, 1):
        raise ValueError('RGB and depth must be 640x480')


def capture(raw):
    check_frame(raw)
    return {k: raw[k].copy() for k in ('rgb', 'depth')}


def rotate(adapter, degrees, *, scan=False):
    """Run actual Habitat turn primitives. Sample a sweep before each 30 degree arc."""
    if (scan and degrees != 360) or (not scan and degrees not in TURN_ANGLES):
        raise ValueError('Invalid turn')
    arc = SCAN_STEP if scan else abs(degrees)
    count = round(arc / adapter.turn_angle)
    if count <= 0 or not math.isclose(count * adapter.turn_angle, arc):
        raise ValueError('Turn is not an integral number of simulator steps')
    n = 360 // SCAN_STEP if scan else 1
    if adapter.done or adapter.steps + n * count >= adapter.budget:
        raise RuntimeError('Insufficient primitive budget for turn and stop')
    origin = adapter.position()
    start = adapter.steps
    views = []
    for i in range(n):
        if scan:
            views.append(capture(adapter.read_camera()))
        for _ in range(count):
            if not adapter.primitive('turn_left' if degrees > 0 else 'turn_right'):
                raise RuntimeError('Environment terminated during rotation')
        if not np.allclose(origin, adapter.position(), atol=1e-5, rtol=0):
            raise RuntimeError('Camera rotation caused translation')
    if not scan:
        views.append(capture(adapter.read_camera()))
    return views, adapter.steps - start


def save_pair(raw, directory, name, far):
    check_frame(raw)
    rgb = directory / (name + '.jpg')
    depth = directory / (name + '_depth.png')
    visual = directory / (name + '_depth.jpg')
    Image.fromarray(raw['rgb']).save(rgb, quality=94)
    z = np.nan_to_num(raw['depth'][:, :, 0], nan=0.0).clip(0., 1.)
    Image.fromarray(np.rint(z * far * 1000).astype(np.uint16)).save(depth)
    bright = np.where(z > 0, 255 - 235 * z, 0).astype(np.uint8)
    Image.fromarray(bright).convert('RGB').save(visual, quality=94)
    return {'path': str(rgb), 'depth_mm': str(depth), 'depth_image': str(visual)}


def restrict_predictor(predictor):
    """The predictor pads 11 empty image slots internally. Suppress their features and out-of-FOV logits."""
    def predict(rgb, depth):
        if len(rgb) != 12 or len(depth) != 12:
            raise ValueError('Single-agent waypoint inference required')
        rgb = rgb.clone()
        depth = depth.clone()
        rgb[1:] = 0
        depth[1:] = 0
        scores = predictor(rgb, depth)
        if tuple(scores.shape) != (1, 120, 12):
            raise ValueError('Unexpected waypoint heatmap dimensions')
        import torch
        angles = torch.arange(120, device=scores.device) * 3
        hidden = ((angles + 180) % 360 - 180).abs() > HFOV / 2
        return scores.masked_fill(hidden[None, :, None], float('-inf'))
    return predict
