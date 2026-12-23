"""MV2 checks using deterministic measured positions, without a simulator."""
import unittest
from types import SimpleNamespace
import numpy as np
from movement import recovery_for, filter_moves, move_checked
from harness_config import load_config
from vln_harness.control import execute_route


class Steps:
    def __init__(self, rises, contacts=(), budget=50):
        self.pos = np.zeros(3)
        self.steps = self.distance = self.collisions = self.stops = 0
        self.rises = iter(rises)
        self.contacts = contacts
        self.budget = budget

    def position(self):
        return self.pos.copy()

    def orientation(self):
        return [0,0,0,1]

    def primitive(self, name):
        if self.steps >= self.budget:
            return False
        assert name == 'move_forward'
        self.steps += 1
        self.pos += [0, next(self.rises), -.25]
        self.distance += .25
        self.collisions += int(self.steps in self.contacts)
        return True

    def stop_stage(self):
        self.stops += 1
        return True


def move():
    return dict(act=4, cur_vp='0', front_vp='0', front_pos=[0,0,0],
                ghost_vp='g0', ghost_pos=[0,0,-1], back_path=[])


class Validation(unittest.TestCase):
    def setUp(self):
        self.cfg = load_config(movement_validation=True, mv_version='2.0')

    def test_legacy_and_level(self):
        old = execute_route(Steps([.15]*4), move(), load_config(movement_validation=True))
        self.assertEqual(old['execution_status'], 'partial')
        self.assertNotIn('mv_version',old)
        flat = execute_route(Steps([0]*4), move(), self.cfg)
        self.assertEqual(flat['execution_status'], 'reached')
        self.assertEqual(flat['transition'], 'level')
        self.assertEqual(flat['low_level_steps'], 3)
        with self.assertRaises(ValueError):
            load_config(mv_version='2.0')
        with self.assertRaises(ValueError):
            load_config(movement_validation=True, mv_version='3.0')

    def test_measured_ascent_and_descent(self):
        for rise, label in [(.15,'ascending'),(-.15,'descending')]:
            row = execute_route(Steps([rise]*4), move(), self.cfg)
            self.assertEqual(row['transition'], label)
            self.assertEqual(row['execution_status'], 'reached')
            self.assertEqual(row['execution_reason'], 'elevation_progress')
            self.assertAlmostEqual(row['target_residual_m'], .6)
            self.assertEqual(row['horizontal_residual_m'], 0)
            self.assertAlmostEqual(row['elevation_change_m'], rise*4)
            self.assertEqual(row['movement_progress'], 1.)

    def test_untrusted_height(self):
        sims = [Steps([.15]*4, contacts=(2,)), Steps([0,0,.8,0]), Steps([.15]*4, budget=3),
                Steps([.25,-.2,.25,.25])]
        for sim in sims:
            self.assertEqual(execute_route(sim,move(),self.cfg)['execution_status'],'partial')
        sim = Steps([.15]*4)
        self.assertEqual(move_checked(sim,[0,0,-1],self.cfg,predicted=True,
                                      source=[0,0,0],prior_contact=True)['status'],'partial')
        sim = Steps([.15]*4)
        self.assertEqual(move_checked(sim,[0,0,-1],self.cfg,predicted=True,
                                      source=[0,1,0])['status'],'partial')

    def test_stop_and_backtrack_require_3d(self):
        for action in [dict(act=0,cur_vp='0',stop_vp='1',stop_pos=[0,0,-1]),
                       dict(move(),front_vp='1',front_pos=[0,0,-1],ghost_pos=[0,0,-2])]:
            action['back_path']=[('1',[0,0,-1])]
            sim=Steps([.15]*4)
            row=execute_route(sim, action, self.cfg)
            self.assertEqual(row['execution_status'],'partial')
            self.assertEqual(row['graph_predecessor'],'0')
            self.assertEqual(len(row['legs']),1)
            self.assertEqual(sim.stops,0)
        other_floor = dict(act=0, cur_vp='0',stop_vp='1',stop_pos=[0,3,0],back_path=[('1',[0,3,0])])
        self.assertEqual(execute_route(Steps([]),other_floor,self.cfg)['execution_status'],'partial')

    def test_recovery_by_approach(self):
        recovery = recovery_for(self.cfg)
        graph=SimpleNamespace(ghost_aug_pos={'new':np.array([0,0,-1.1])})
        def check(step, y=0):
            snap=dict(legal_move_ids=['new'])
            filter_moves(recovery,graph,np.array([0,y,0]),step,snap)
            return snap['discouraged_move_ids'], snap['suppressed_move_ids']
        row=dict(action='move',execution_status='partial',target_position_snapshot=[0,0,-1],
                 position_after=[0,0,0])
        recovery.record(row,0)
        self.assertEqual(check(1),(['new'],[]))
        recovery.record(row,1)
        self.assertEqual(check(2),([],['new']))
        self.assertEqual(check(2,3),([],[]))
        self.assertEqual(check(5),([],[]))
        recovery.record(dict(row,execution_status='reached'),5)
        recovery.record(dict(row,execution_status='blocked'),6)
        self.assertEqual(check(7),([],['new']))
