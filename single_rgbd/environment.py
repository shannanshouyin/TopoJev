import math
import numpy as np
from habitat_baselines.common.baseline_registry import baseline_registry
from vln_harness.environment import ValidatedVLNEnv, NativePrimitives
from gpt_vln.backend import append_json, write_json
from vendor.graph_utils import heading_from_quaternion
from .camera import rotate, wrap


class CameraPrimitives(NativePrimitives):
    def read_camera(self):
        state = self.env._env.sim.get_agent_state()
        return self.env.get_observation_at(state.position, state.rotation)


@baseline_registry.register_env(name='SingleRGBDEnv')
class SingleRGBDEnv(ValidatedVLNEnv):
    def reset(self):
        self.captures = 0
        return super().reset()

    def turn_camera(self, degrees, initial=False):
        adapter = CameraPrimitives(self)
        if initial and (self.captures or adapter.steps):
            raise ValueError('Initial sweep is only available at reset')
        before = heading_from_quaternion(adapter.orientation())
        frames, count = rotate(adapter, degrees, scan=initial)
        after = heading_from_quaternion(adapter.orientation())
        if abs(wrap(math.degrees(after - before) - degrees)) > .05:
            raise RuntimeError('Measured turn differs from requested turn')
        receipt = dict(action='initial_scan' if initial else 'turn', degrees=degrees,
                       position=adapter.position(), heading_before_rad=before, heading_after_rad=after,
                       low_level_steps=count, primitive_step=adapter.steps, views=len(frames),
                       remaining_primitives=adapter.budget-adapter.steps)
        self.captures += 1
        append_json(self.episode_dir/'turns.jsonl', receipt)
        write_json(self.episode_dir/'trajectory.json', self.trajectory)
        return frames, receipt
