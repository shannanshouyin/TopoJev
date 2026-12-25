"""CPU regressions: physical receipts and resume isolation."""
import json
import math
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
import numpy as np
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from movement import move_checked, execute_checked, FailedMoves
from graph import BoundGraphMap, ValidatedGraphMap
from harness_config import load_config, freeze_protocol
from run_benchmark import run_case


class Sim:
    def __init__(self, blocked=False, budget=100):
        self.pos = np.zeros(3); self.angle = 0.; self.steps = 0; self.distance = 0.
        self.blocked = blocked; self.budget = budget; self.done = False; self.stops = 0
        self.stage = 0; self.actions = []
    def position(self): return self.pos.copy()
    def orientation(self): return np.array([0, math.sin(self.angle/2), 0, math.cos(self.angle/2)])
    def primitive(self, action):
        if self.steps >= self.budget or self.done: return False
        self.steps += 1; self.actions.append(action)
        if action == 'turn_left': self.angle += math.pi/6
        elif action == 'turn_right': self.angle -= math.pi/6
        elif not self.blocked:
            self.pos += np.array([-math.sin(self.angle)*.25, 0, -math.cos(self.angle)*.25]); self.distance += .25
        return True
    def stop_stage(self):
        if self.steps >= self.budget: return False
        self.steps += 1; self.stops += 1; self.stage += 1; self.done = True; return True


def add(graph, prev, name, point, targets=()):
    graph.update_graph(prev, 1, name, np.array(point, dtype=float), np.zeros(1),
                       ['candidate']*len(targets), [np.array(t, dtype=float) for t in targets],
                       [np.zeros(1)]*len(targets), None)


class Features(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(); self.root = Path(self.temp.name)
        self.config = dict(load_config(), movement_validation=True)
    def tearDown(self): self.temp.cleanup()

    def test_reached_and_blocked(self):
        sim = Sim(); r = move_checked(sim, [0,0,-1], self.config)
        self.assertEqual(r['status'], 'reached'); self.assertLessEqual(r['target_residual_m'], .35)
        sim = Sim(blocked=True); r = move_checked(sim, [0,0,-3], self.config)
        self.assertEqual(r['status'], 'blocked'); self.assertEqual(sim.steps, 3)
        self.assertEqual(r['traveled_distance_m'], 0)

    def test_budget_and_bad_telemetry(self):
        r = move_checked(Sim(budget=1), [0,0,-2], self.config)
        self.assertEqual(r['status'], 'partial'); self.assertEqual(r['reason'], 'primitive_budget_exhausted')
        with self.assertRaises(ValueError): move_checked(Sim(), [float('nan'),0,0], self.config)
        sim = Sim(); sim.pos[0] = float('nan')
        with self.assertRaises(ValueError): move_checked(sim, [0,0,-1], self.config)

    def test_route_abort_does_not_remove_frontier_or_stop(self):
        g = BoundGraphMap(False,.5,True,0)
        add(g,None,'a',[0,0,0]); add(g,'a','b',[0,0,-2], [[0,0,-3]])
        sim = Sim(blocked=True)
        r = execute_checked(sim,g,'a',{'action':'move','node_id':'g0'},self.config)
        self.assertEqual(len(r['legs']),1); self.assertEqual(r['graph_predecessor'],'a')
        self.assertIn('g0',g.ghost_pos); self.assertEqual(sim.steps,3)
        sim = Sim(blocked=True)
        r = execute_checked(sim,g,'a',{'action':'stop','node_id':'b'},self.config)
        self.assertFalse(r['subtask_stop_declared']); self.assertEqual(sim.stops,0)
        self.assertEqual(r['graph_predecessor'],'a')

    def test_success_deletes_ghost_and_stop_requires_budget(self):
        g = BoundGraphMap(False,.5,True,0); add(g,None,'a',[0,0,0],[[0,0,-1]])
        r=execute_checked(Sim(),g,'a',{'action':'move','node_id':'g0'},self.config)
        self.assertEqual(r['execution_status'],'reached'); self.assertNotIn('g0',g.ghost_pos)
        r=execute_checked(Sim(budget=0),g,'a',{'action':'stop','node_id':'a'},self.config)
        self.assertFalse(r['subtask_stop_declared']); self.assertEqual(r['execution_status'],'partial')

    def test_revisit_dedup_and_failure_quarantine(self):
        g=ValidatedGraphMap(False,.5,True,0); add(g,None,'0',[0,0,0],[[0,0,-1]])
        node,_,_=g.identify_node(np.zeros(3),np.array([0,0,0,1]),[],[])
        self.assertEqual(node,'0'); add(g,'0',node,[0,0,0]); self.assertEqual(len(g.node_pos),1)
        self.assertFalse(g.graph_nx.has_edge('0','0'))
        failures=FailedMoves(); r=execute_checked(Sim(blocked=True),g,'0',{'action':'move','node_id':'g0'},self.config)
        failures.record(r,0); g.ghost_aug_pos={'regenerated':np.array([0,0,-1.1])}
        self.assertEqual(failures.suppressed(g,np.zeros(3),1),['regenerated'])
        self.assertEqual(failures.suppressed(g,np.zeros(3),4),[])
        failures.record(r,4)
        self.assertEqual(failures.suppressed(g,np.zeros(3),99),['regenerated'])
        self.assertEqual(failures.suppressed(g,np.array([2,0,0]),99),[])

    def test_manifest_rejects_mixed_resume_and_historical_results(self):
        subset=self.root/'subset.json'; subset.write_text('{"cases":[]}')
        root=self.root/'run'; root.mkdir()
        freeze_protocol(root,'ovon',self.config,subset)
        freeze_protocol(root,'ovon',self.config,subset)
        with self.assertRaises(ValueError): freeze_protocol(root,'ovon',dict(self.config,arrival_tolerance_m=.2),subset)
        subset.write_text('{"cases":[1]}')
        with self.assertRaises(ValueError): freeze_protocol(root,'ovon',self.config,subset)
        old=self.root/'old'; (old/'episodes'/'one').mkdir(parents=True)
        (old/'episodes/one/result.json').write_text('{}')
        with self.assertRaises(ValueError): freeze_protocol(old,'ovon',self.config,subset)

    def test_runner_records_failed_move_then_stops_at_reused_node(self):
        import run_benchmark as runner
        class FakeSim(Sim):
            instruction = 'Find a chair.'
            def __init__(self,*args): super().__init__(blocked=True)
            def observe(self): return np.zeros((12,224,224,3),dtype=np.uint8), np.zeros((12,256,256,1))
            def results(self): return {'success':0.0}
            def close(self): pass
        class FakePlanner:
            def __init__(self,b,root,config):
                self.usage={'requests':0}; self.index=0
            def decide(self,step,messages):
                self.usage['requests']+=1
                self.index+=1
                return {'action':'move' if self.index==1 else 'stop','node_id':'g0' if self.index==1 else '0'}
            def close(self): pass
        class Backend:
            def predict(self,rgb,depth): return {'elapsed_seconds':0.,'angles':[0.],'distances':[1.],'view_indices':[0]}
        config=dict(self.config)
        root=self.root/'run/episodes/case'
        with patch.object(runner,'BenchmarkSimulator',FakeSim), patch.object(runner,'FeaturePlanner',FakePlanner), patch.object(runner,'BASE',self.root):
            result=run_case('ovon',{'case_id':'case'},root,Backend(),config)
        self.assertEqual(result['high_level_decisions'],2)
        receipts=[json.loads(line) for line in (root/'movement_receipts.jsonl').read_text().splitlines()]
        self.assertEqual(receipts[0]['execution_status'],'blocked')
        self.assertTrue(receipts[1]['subtask_stop_declared'])
        context=json.loads((root/'context_001_0_0.json').read_text())['snapshot']
        self.assertEqual(len(context['visited_nodes']),1)
        self.assertEqual(context['legal_move_ids'],[])


if __name__=='__main__': unittest.main()
