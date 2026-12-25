"""Opt-in RxR MV1 controller. Existing R2R and vanilla RxR runs keep their source fingerprints."""
import json
from pathlib import Path
import random

import numpy as np
from vln_harness import runner
from vln_harness.environment import ValidatedVLNEnv, HabitatSimActions as Actions
from vln_harness.protocol import build_config
from gpt_vln.backend import append_json
from habitat_baselines.common.baseline_registry import baseline_registry
from common import sha


@baseline_registry.register_env(name='RxRTryoutMVEnv')
class RxRTryoutMVEnv(ValidatedVLNEnv):
    """Bound local recovery to one sweep per high-level command, including backtracking."""

    def __init__(self, config, dataset=None):
        if config.MODEL.task_type != 'rxr' or config.TASK_CONFIG.SIMULATOR.TURN_ANGLE != 30:
            raise ValueError('RxR tryout needs the RxR 30-degree action space')
        self._seed = config.TASK_CONFIG.SEED
        super().__init__(config, dataset)

    def reset(self):
        obs = super().reset()
        # Keep the first side independent of shard order, resumes and the planner RNG.
        self._rng = random.Random('{}:{}'.format(self._seed, self._env.current_episode.episode_id))
        self._available = False
        return obs

    def step(self, action, vis_info=None, *args, **kwargs):
        self._available = bool(action.get('tryout'))
        return super().step(action, vis_info, *args, **kwargs)

    def wrap_act(self, act, vis_info):
        obs = super().wrap_act(act, vis_info)
        if (act == Actions.MOVE_FORWARD and self._available
                and self._env.sim.previous_step_collided and not self._done()):
            self._available = False
            event = {'collision_step': self.low_steps, 'tried_deg': [], 'shift_deg': None}
            self._sweep(event, vis_info)
            event.update(end_step=self.low_steps, exhausted=self._done())
            append_json(self.episode_dir / 'tryout.jsonl', event)
        return obs

    def _done(self):
        return self.low_steps >= self.primitive_budget or self._env.episode_over

    def _turn_units(self, units, vis_info):
        for _ in range(abs(units)):
            if self._done():
                return False
            super().wrap_act(Actions.TURN_LEFT if units > 0 else Actions.TURN_RIGHT, vis_info)
        return True

    def _sweep(self, event, vis_info):
        # Bidirectional sweep. Every action passes through LoggedNavigationEnv for scoring.
        # Do not consult the navmesh, goal or evaluator. MV measures the resulting
        # pose, including the detour, before it consumes a waypoint or declares STOP.
        side = self._rng.choice((1, -1))
        current = 0
        for offset in (3, 2, 1, -1, -2, -3):
            heading = side * offset
            if not self._turn_units(heading - current, vis_info) or self._done():
                return
            current = heading
            event['tried_deg'].append(30 * heading)
            before = self._env.sim.get_agent_state().position.copy()
            super().wrap_act(Actions.MOVE_FORWARD, vis_info)
            delta = self._env.sim.get_agent_state().position - before
            if np.linalg.norm(delta) >= self.harness_config['minimum_progress_m']:
                event['shift_deg'] = 30 * heading
                break
        if not self._turn_units(-current, vis_info) or self._done():
            return
        if event['shift_deg'] is not None:
            # Retry the interrupted forward once. Normal MV handles remaining
            # steps, stall detection, goal tolerance and graph updates.
            super().wrap_act(Actions.MOVE_FORWARD, vis_info)


def tryout_config(args, output):
    if args.benchmark != 'rxr' or not args.features['movement_validation']:
        raise ValueError('Use this entry point only with --benchmark rxr --movement-validation on')
    if args.features.get('mv_version', '1.0') != '1.0':
        raise ValueError('This experiment requires MV1.0')
    config, checkpoint = build_config(args, output)
    if not config.IL.tryout or config.TASK_CONFIG.SIMULATOR.HABITAT_SIM_V0.ALLOW_SLIDING:
        raise ValueError('RxR tryout requires native tryout on and sliding off')
    args.features['rxr_tryout'] = {'max_sweeps_per_command': 1, 'source_sha256': sha(Path(__file__))}
    config.defrost()
    config.ENV_NAME = 'RxRTryoutMVEnv'
    config.HARNESS_OPTIONS = json.dumps(args.features, sort_keys=True)
    config.freeze()
    return config, checkpoint


def main():
    # Scope the alternative environment to this entry point. The shared runner
    # freezes its name, options and source hash before checking for resume.
    original = runner.build_config
    try:
        runner.build_config = tryout_config
        runner.main()
    finally:
        runner.build_config = original
