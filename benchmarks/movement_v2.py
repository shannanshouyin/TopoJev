"""MV2: interpret measured motion. No scene geometry, images or scorer data."""
import numpy as np

PROMPT = """
Movement validation 2.0: horizontal_residual_m is ground-plane error, vertical_residual_m
is absolute height error. The last leg's transition describes measured elevation,
not scene semantics. elevation_progress means a predicted level waypoint was reached
horizontally during continuous height change. It does not prove a floor change or
completion. Visited nodes and STOP still require 3D arrival. Check recovery_advice
and discouraged_move_ids before retrying. Reassess partial approaches from the
new observation. A movement receipt never establishes instruction completion.
"""


def horizontal(vector):
    return float(np.hypot(vector[0], vector[2]))


def residuals(target, after):
    offset = target - after
    return dict(horizontal_residual_m=horizontal(offset),
                vertical_residual_m=abs(float(offset[1])))


class MotionTrace:
    """Capture per-leg telemetry. Missing collision telemetry disables relaxation."""
    def __init__(self, sim):
        self.collisions = getattr(sim, 'collisions', None)
        self.rise = self.run = self.largest_rise = 0.
        self.forwards = 0
        self.step = float(getattr(sim, 'forward_step', .25))

    def forward(self, old, new):
        delta = new - old
        self.forwards += 1
        self.run += horizontal(delta)
        self.rise += abs(float(delta[1]))
        self.largest_rise = max(self.largest_rise, abs(float(delta[1])))

    def finish(self, sim, leg, config, predicted, source, prior_contact=False):
        before, after, target = (np.asarray(leg[k]) for k in
                                 ('position_before','position_after','target_position'))
        errors = residuals(target, after)
        elevation = float(after[1] - before[1])
        start = horizontal(target - before)
        advance = start - errors['horizontal_residual_m']
        contacts = None if self.collisions is None else sim.collisions - self.collisions
        tol = config['arrival_tolerance_m']
        eps = config['minimum_progress_m']
        transition = 'level' if abs(elevation) < eps else ('ascending' if elevation > 0 else 'descending')
        leg.update(errors, elevation_change_m=elevation, transition=transition, collision_count=contacts,
                   movement_progress=round(advance/start, 4) if start > 1e-6 else None,
                   horizontal_progress_m=advance, predicted_frontier=predicted)
        # A frontier inherits its source height. Only reinterpret *that* model error.
        # Require a real, sustained, largely monotonic ascent/descent on this leg.
        if (predicted and not prior_contact and leg['status'] == 'partial'
                and leg['reason'] == 'command_finished_outside_tolerance'
                and contacts == 0 and self.forwards >= 2 and advance >= eps
                and errors['horizontal_residual_m'] <= tol
                and abs(target[1] - source[1]) <= .10 and abs(target[1] - before[1]) <= tol
                and abs(elevation) >= max(eps, .8*self.rise)
                and self.largest_rise <= self.step + eps and abs(elevation) <= self.run + eps):
            leg.update(status='reached', reason='elevation_progress')


def enrich(receipt, config):
    last = receipt['legs'][-1]
    dest = np.array(receipt['target_position_snapshot'])
    after = np.array(receipt['position_after'])
    # Target errors refer to the requested endpoint even on a failed intermediate leg.
    receipt.update(residuals(dest, after), mv_version='2.0',
                   elevation_change_m=float(after[1] - receipt['position_before'][1]),
                   transition=last['transition'], movement_progress=last['movement_progress'])
    status = receipt['execution_status']
    if status == 'reached':
        if last['reason'] == 'elevation_progress':
            receipt['execution_reason'] = 'elevation_progress'
        advice = 'observe_next'
    elif status == 'blocked':
        advice = 'change_approach'
    elif 'budget' in receipt['execution_reason']:
        advice = 'budget_or_environment_done'
    elif last['collision_count']:
        advice = 'reassess_after_contact'
    elif last['horizontal_residual_m'] <= config['arrival_tolerance_m']:
        advice = 'verify_height_or_floor'
    else:
        advice = 'reassess_position'
    receipt['recovery_advice'] = advice


class Recovery:
    """One soft warning, then a bounded cooldown. Do not punish a new approach."""
    def __init__(self):
        self.records = []

    @staticmethod
    def matches(record, destination, origin):
        return (np.linalg.norm(record['destination'] - destination) < .5 and
                np.linalg.norm(record['origin'] - origin) < .75)

    def record(self, receipt, step):
        if receipt['action'] != 'move':
            return
        target = np.asarray(receipt['target_position_snapshot'])
        origin = np.asarray(receipt['position_after'])
        if receipt['execution_status'] == 'reached':
            self.records = [r for r in self.records if np.linalg.norm(r['destination']-target) >= .5]
            return
        self.records = [r for r in self.records if step-r['step'] <= 6]
        previous = next((r for r in self.records if self.matches(r, target, origin)), None)
        if previous is None:
            previous = dict(attempts=0)
            self.records.append(previous)
        attempts = previous['attempts'] + 1
        hard = receipt['execution_status'] == 'blocked' or attempts >= 2
        previous.update(origin=origin, destination=target, step=step, attempts=attempts, hard=hard)
        if attempts >= 2:
            receipt['recovery_advice'] = 'replan_after_repeated_failure'

    def filter(self, graph, position, step, snapshot):
        blocked, discouraged = [], []
        for key in snapshot['legal_move_ids']:
            for r in self.records:
                if step-r['step'] <= 3 and self.matches(r, graph.ghost_aug_pos[key], position):
                    (blocked if r['hard'] else discouraged).append(key)
                    break
        snapshot['discouraged_move_ids'] = discouraged
        return blocked
