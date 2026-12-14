import copy
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from planner import Planner
from experience import FeaturePlanner
from decision import choose
from task_representation import TaskRepresentation, clauses


def update(active='c0', status='uncertain', refs=None):
    return {'active_clause_id':active,'clause_updates':[{'clause_id':active,'status':status,'evidence_refs':refs or []}],
            'goal_status':'unconfirmed','goal_evidence_refs':[]}

class RepresentationTests(unittest.TestCase):
    def test_progress_and_reference_checks(self):
        with tempfile.TemporaryDirectory() as d:
            m=TaskRepresentation(d)
            snap={'instruction':'Exit the room, then turn left. Stop by the door.','decision_step':0,'current_node_id':'0'}
            m.observe(snap,[])
            self.assertEqual(m.active,'c0')
            ctx=m.context();self.assertLessEqual(len(ctx['bound_constraints']),2)
            self.assertIn('cross_before_turn',[x['id'] for x in ctx['bound_constraints']])
            self.assertEqual(ctx['endpoint_clause']['text'],'Stop by the door.')
            self.assertFalse(m.commit(update(status='satisfied',refs=['obs:99']),0))
            self.assertEqual(m.state,{})
            # Completing an issued move does not advance instruction state by itself.
            snap['decision_step']=1;m.observe(snap,[{'action':'move','execution_status':'reached'}])
            self.assertEqual(m.active,'c0')
            self.assertFalse(m.commit(update(status='satisfied',refs=['exec:0']),1))
            self.assertTrue(m.commit(update('c1','satisfied',['obs:1','exec:0']),1))
            self.assertTrue(m.commit(update('c0','uncertain',['obs:1']),1))
            self.assertEqual(m.active,'c0')
            bad=update('c1','satisfied',['obs:1']);bad['goal_status']='supported';bad['goal_evidence_refs']=['missing']
            self.assertFalse(m.commit(bad,1));self.assertEqual(m.active,'c0')
            m.inspected('g2',1)
            self.assertIn('inspect:1:g2',m.evidence)
            # A decimal measurement must remain one literal clause.
            self.assertEqual(len(clauses('Walk 1.5 meters. Stop.')),2)

    def test_real_choose_keeps_one_call_and_carries_state(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d)
            def init(p,benchmark,output):
                p.instructions='Base prompt';p.output=Path(output);p.seq=0;p.base='https://unused.invalid';p.key='dummy'
                p.usage={k:0 for k in ['requests','input_tokens','output_tokens','total_tokens','cached_input_tokens','reasoning_tokens','failed_requests','requests_without_usage','api_seconds']}
            with patch.object(Planner,'__init__',init):
                p=FeaturePlanner('r2r',root,{'skill_mode':'structured','experience_mode':'off','movement_validation':False,'arrival_tolerance_m':.35})
            captures=[];reply={'action':'move','node_id':'g1','task_state':update('c1','uncertain',['obs:0'])}
            class Response:
                ok=True;status_code=200
                def json(self):return {'model':'gpt-6.2-sol','status':'completed','usage':{'input_tokens':3,'output_tokens':2,'total_tokens':5},'output':[{'content':[{'type':'output_text','text':json.dumps(reply)}]}]}
            class Session:
                def post(self,url,**kw):captures.append(copy.deepcopy(kw['json']));return Response()
            p.session=Session()
            class Memory:
                def __init__(self):self.root=root;self.history=[]
            memory=Memory()
            snap={'instruction':'Exit the room. Turn left. Stop by the door.','decision_step':0,'current_node_id':'0',
                  'legal_move_ids':['g1'],'legal_stop_ids':['0'],'legal_inspect_ids':[]}
            with patch('decision.image_content',lambda path:{'type':'input_image','image_url':'fixture'}):
                result=choose(p,memory,snap,'fixture',0)
                self.assertEqual(result['action'],'move');self.assertEqual(len(captures),1)
                self.assertEqual(p.task_representation.active,'c1')
                snap['decision_step']=1;memory.history=[{'action':'move','execution_status':'partial'}]
                reply['task_state']=update('c1','uncertain',['obs:1','exec:0'])
                choose(p,memory,snap,'fixture',1)
            self.assertEqual(len(captures),2)
            ctx=json.loads(captures[1]['input'][0]['content'][2]['text'])['task_representation']
            self.assertEqual(ctx['active_clause_id'],'c1')
            self.assertLessEqual(len(ctx['bound_constraints']),2)
            self.assertIsNone(p.experience.library)
            self.assertNotIn('Rule ID:',captures[0]['instructions'])
            record=json.loads((root/'api/00002.json').read_text())
            self.assertLessEqual(len(record['skill_active_rule_ids']),2)
            self.assertTrue((root/'task_state_updates.jsonl').exists())

if __name__=='__main__':unittest.main()
