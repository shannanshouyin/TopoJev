import json
import random
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from vln_harness.tests.test_adapters import environment, move, Actions
from vln_harness.rxr_tryout import RxRTryoutMVEnv, tryout_config


class TryoutTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)

    def make(self, **kwargs):
        env = environment(self.root, turn=30, **kwargs)
        env.__class__ = RxRTryoutMVEnv
        env._rng = random.Random(3)
        return env

    def test_reject_r2r(self):
        with self.assertRaises(ValueError):
            tryout_config(SimpleNamespace(benchmark='r2r'), self.root)

    def test_blocked(self):
        env = self.make(blocked=True)
        env.step(move((0,0,-2)))
        self.assertEqual(env.feedback['execution_status'], 'blocked')
        self.assertIsNone(self.event()['shift_deg'])
        self.assertEqual(len(self.event()['tried_deg']), 6)
        self.assertAlmostEqual(env._env.sim.angle, 0)
        self.assertEqual(env.low_steps, env.feedback['low_level_steps'])

    def event(self):
        return json.loads((self.root/'tryout.jsonl').read_text())

    def test_budget(self):
        env = self.make(blocked=True, budget=4)
        self.assertTrue(env.step(move())[2])
        self.assertEqual(env.low_steps, 4)
        self.assertTrue(self.event()['exhausted'])
        self.assertFalse(env.feedback['subtask_stop_declared'])

    def test_no_tryout(self):
        env = self.make(blocked=True)
        env.step(dict(move(), tryout=False))
        self.assertEqual(env.low_steps, 3)
        self.assertFalse((self.root/'tryout.jsonl').exists())

    def test_probe_then_mv(self):
        env = self.make()
        sim = env._env.sim
        base = sim.step_without_obs
        def do(action):
            sim.blocked = action == Actions.MOVE_FORWARD and abs(sim.pos[0]) < .01 and abs(sim.angle) < .01
            base(action)
        sim.step_without_obs = do
        env.step(move())
        self.assertEqual(env.feedback['execution_status'], 'reached')
        self.assertEqual(abs(self.event()['shift_deg']), 90)
        self.assertAlmostEqual(env.feedback['target_residual_m'], .25)
        self.assertAlmostEqual(env.traveled, 1.25)
        self.assertEqual(env.low_steps, 12)
        self.assertEqual(len(env.trajectory), 13)

    def test_side_step_alone_is_not_arrival(self):
        env = self.make()
        sim = env._env.sim
        base = sim.step_without_obs
        def do(action):
            sim.blocked = abs(sim.angle) < .01
            base(action)
        sim.step_without_obs = do
        env.step(move())
        self.assertNotEqual(env.feedback['execution_status'], 'reached')
        self.assertGreater(env.feedback['target_residual_m'], .35)
        self.assertAlmostEqual(env.traveled, .25)
