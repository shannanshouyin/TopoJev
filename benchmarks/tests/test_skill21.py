"""Skill 2.1 evidence checks without simulator, network, or API keys."""
import json
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch

from decision import choose
from harness_config import load_config
from planner import FeaturePlanner, Planner
from skill21 import TaskRepresentation

PRESETS = Path(__file__).resolve().parents[2] / 'configs/harness_ablation'


def snapshot(step=0):
    return dict(instruction='Exit the room. Stop near the sofa.', current_node_id='0',
                decision_step=step, legal_move_ids=['g1'], legal_stop_ids=['0'], legal_inspect_ids=[])


def frame(label, step=0):
    return dict(view_id=label, capture_step=step, capture_node='0')


def proposal(ref):
    return dict(active_clause_id='c0', goal_status='unconfirmed', goal_evidence_refs=[],
                clause_updates=[dict(clause_id='c0', status='satisfied', evidence_refs=[ref])])


class Skill21Tests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.rep = TaskRepresentation(self.root)

    def test_turn_and_historical_frame(self):
        rep = self.rep
        rep.observe(snapshot(), [], [frame('obs0_v3')])
        rep.observe(snapshot(1), [], [frame('obs1_v0', 1)])
        self.assertEqual(rep.context()['evidence_catalog']['obs:1']['view_refs'], ['obs:1:v0'])
        update = dict(proposal('obs0_v3'), goal_status='supported', goal_evidence_refs=['obs1_v0'])
        self.assertTrue(rep.commit(update, 1))
        self.assertEqual(rep.state['c0']['evidence_refs'], ['obs:0:v3'])
        self.assertEqual(rep.goal['evidence_refs'], ['obs:1:v0'])
        self.assertEqual(update['goal_evidence_refs'], ['obs1_v0'])
        for bad in ('v0', 'obs:1:v3', 'obs2_v0', 'obs:2', 'obs:0:v11'):
            self.assertFalse(rep.commit(proposal(bad), 1))
        self.assertEqual(rep.goal['status'], 'supported')

    def test_panorama_inspect_scope_and_receipts(self):
        rep = self.rep
        rep.observe(snapshot(), [], [frame('v3')])
        self.assertTrue(rep.commit(proposal('v3'), 0))
        self.assertFalse(rep.commit(proposal('inspect:0:g1'), 0))
        rep.inspected('g1', 0)
        self.assertTrue(rep.commit(proposal('inspect:0:g1'), 0))
        self.assertFalse(rep.commit(proposal('v3'), 0))
        rep.observe(snapshot(1), [dict(action='move')], [frame('v1', 1)])
        self.assertFalse(rep.commit(proposal('v3'), 1))
        self.assertFalse(rep.commit(proposal('exec:0'), 1))
        self.assertTrue(rep.commit(proposal('obs:0:v3'), 1))
        self.assertTrue(rep.commit(proposal('obs:1'), 1))

    def test_invalid_captures(self):
        for views in ([frame('v1', 1)], [frame('v12')], [frame('v0'), frame('v0')],
                      [dict(frame('v2'), capture_node='old')], [frame('obs1_v0')]):
            with self.assertRaises(ValueError):
                self.rep.observe(snapshot(), [], views)
        self.assertFalse(self.rep.evidence)

    def planner(self, preset):
        def init(p, benchmark, output):
            p.output, p.instructions, p.seq = output, 'Base prompt', 0
        with patch.object(Planner, '__init__', init):
            return FeaturePlanner('r2r', self.root, load_config(PRESETS / preset))

    def test_legacy_preset(self):
        planner = self.planner('structured_skill_movement.json')
        self.assertEqual(planner.skill_manifest['version'], '2.0')
        planner.task_representation.observe(snapshot(), [])
        self.assertFalse(planner.task_representation.commit(proposal('v3'), 0))

    def test_choose_commits_current_evidence_in_one_decision(self):
        planner = self.planner('skill21_movement.json')
        self.assertEqual(planner.skill_manifest['version'], '2.1')
        path = self.root/'pano.jpg'
        path.write_bytes(b'fixture')
        record = dict(kind='visited', panorama=str(path), views=[frame('v3')])
        memory = SimpleNamespace(root=self.root, history=[], records={'0':record})
        planner.decide = Mock(return_value=dict(action='move', node_id='g1', task_state=proposal('v3')))

        choose(planner, memory, snapshot(), path, 0)
        planner.decide.assert_called_once()
        self.assertEqual(planner.task_representation.state['c0']['evidence_refs'], ['obs:0:v3'])

    def test_inspection_is_bounded_and_returns_visual_evidence(self):
        planner = self.planner('skill21_only.json')
        path = self.root/'pano.jpg'
        path.write_bytes(b'fixture')
        record = dict(kind='visited', panorama=str(path), views=[frame('v3')])
        memory = SimpleNamespace(root=self.root, history=[], records={'0':record},
                                 inspect=Mock(return_value=({'node_id':'g2'}, [str(path)])))
        inspect = dict(action='inspect', node_id='g2', task_state=proposal('obs:0:v3'))
        move = dict(action='move', node_id='g1', task_state=proposal('inspect:0:g2'))
        planner.decide = Mock(side_effect=[inspect, inspect, inspect, move])
        snap = dict(snapshot(), legal_inspect_ids=['g2'])
        self.assertEqual(choose(planner, memory, snap, path, 0), move)
        self.assertEqual(memory.inspect.call_count, 2)
        self.assertEqual(planner.task_representation.state['c0']['evidence_refs'], ['inspect:0:g2'])
        self.assertEqual(len((self.root/'decisions.jsonl').read_text().splitlines()), 3)

    def test_illegal_move_never_commits_progress(self):
        from planner import OperationalError
        planner = self.planner('skill21_movement.json')
        path = self.root/'pano.jpg'
        path.write_bytes(b'fixture')
        record = dict(kind='visited', panorama=str(path), views=[frame('v3')])
        memory = SimpleNamespace(root=self.root, history=[], records={'0':record})
        planner.decide = Mock(return_value=dict(action='move', node_id='missing', task_state=proposal('v3')))
        with patch.object(planner.task_representation, 'commit') as commit:
            with self.assertRaises(OperationalError):
                choose(planner, memory, snapshot(), path, 0)
            commit.assert_not_called()
        self.assertEqual(planner.decide.call_count, 2)
