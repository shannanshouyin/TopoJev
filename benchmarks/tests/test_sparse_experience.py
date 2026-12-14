"""Sparse injection triggers and request composition; no live API or simulator."""
import copy,json,sys,tempfile,unittest
from pathlib import Path
from types import SimpleNamespace as NS
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from experience import FeaturePlanner
from planner import Planner,SCHEMA
from harness_config import load_config
from decision import choose

class Library:
 def __init__(self):self.calls=[]
 def search(self,query,**options):
  self.calls.append((query,options))
  return [{'id':'training_rule','condition':'Visible doorway','action':'Check direction against the instruction','caveat':'Not goal evidence','theme':'route'}]

class SparseTests(unittest.TestCase):
 def setUp(self):
  self.temp=tempfile.TemporaryDirectory();self.root=Path(self.temp.name);self.library=Library()
 def tearDown(self):self.temp.cleanup()
 def planner(self,mode='sparse'):
  def initialize(planner,benchmark,output):planner.output=output;planner.instructions='original'
  with patch.object(Planner,'__init__',initialize):
   return FeaturePlanner('r2r',self.root,load_config(experience_mode=mode),self.library)
 def snapshot(self,feedback=None):
  return {'instruction':'Go through the doorway and turn left.','last_feedback':feedback,
          'legal_move_ids':['g0'],'legal_stop_ids':['0'],'legal_inspect_ids':['0']}
 def failure(self,status='blocked'):return {'action':'move','execution_status':status,'target_residual_m':1.}

 def test_first_and_each_failure_have_no_cap_and_cache_does_not_suppress_injection(self):
  planner=self.planner()
  self.assertEqual(planner.training_context(self.snapshot(),0)['trigger'],'first_navigation_decision')
  for step,status in enumerate(['blocked','partial','blocked','blocked'],1):
   result=planner.training_context(self.snapshot(self.failure(status)),step)
   self.assertEqual(result['trigger'],'movement_failure')
   self.assertEqual(result['records'][0]['id'],'training_rule')
   planner.training_context(self.snapshot(self.failure(status)),step) # Same decision is idempotent.
  self.assertIsNone(planner.training_context(self.snapshot({'action':'move','execution_status':'reached'}),5))
  self.assertEqual(planner.experience.stats['automatic_triggers'],5)
  self.assertEqual(planner.experience.stats['injected_contexts'],5)
  self.assertEqual(planner.experience.stats['cache_hits'],4)
  self.assertEqual(len(self.library.calls),1)
  logs=[json.loads(line) for line in (self.root/'experience_injections.jsonl').read_text().splitlines()]
  self.assertEqual([row['step'] for row in logs],[0,1,2,3,4])
  self.assertEqual(self.library.calls[0][1],{'k':2,'max_chars':1200})

 def test_unchecked_controller_and_failed_stop_return_are_supported_without_GT(self):
  planner=self.planner();planner.training_context(self.snapshot(),0)
  result=planner.training_context(self.snapshot({'action':'move','target_residual_m':.6,'success':True,'distance_to_goal':0}),1)
  self.assertEqual(result['failure_basis'],'unchecked_controller_target_residual')
  self.assertIsNone(planner.training_context(self.snapshot({'action':'move','target_residual_m':.1}),2))
  self.assertIsNone(planner.training_context(self.snapshot({'action':'move','target_residual_m':float('nan')}),3))
  result=planner.training_context(self.snapshot({'action':'stop','legs':[{'status':'partial'}]}),4)
  self.assertEqual(result['failure_basis'],'failed_return_to_stop_node')
  self.assertIsNone(planner.training_context(self.snapshot({'action':'stop','execution_status':'partial','legs':[{'status':'reached'}]}),5))
  for mode in ['off','legacy','on_demand']:
   other=self.planner(mode)
   self.assertIsNone(other.training_context(self.snapshot(),0))
   self.assertIsNone(other.training_context(self.snapshot(self.failure()),1))
   self.assertEqual(other.experience.stats['automatic_triggers'],0)

 def test_empty_results_are_logged_without_inventing_rules(self):
  self.library.search=lambda *a,**kw:[]
  planner=self.planner()
  self.assertEqual(planner.training_context(self.snapshot(),0)['records'],[])
  self.assertEqual(planner.experience.stats['automatic_triggers'],1)
  self.assertEqual(planner.experience.stats['injected_contexts'],0)
  self.assertEqual(planner.training_context(self.snapshot(self.failure()),1)['records'],[])
  self.assertEqual(planner.experience.stats['automatic_triggers'],2)

 def test_real_decision_loop_no_extra_api_round_trip_or_duplicate_inspection_injection(self):
  import planner as transport
  (self.root/'api.txt').write_text('base_url="https://example.invalid/v1"\n'+'sk-'+'unit_test_only')
  responses=iter([('move','g0'),('move','g0'),('inspect','0'),('move','g0'),('move','g0'),('move','g0'),('stop','0')])
  captured=[]
  class Session:
   def close(self):pass
   def post(self,url,**kwargs):
    captured.append(copy.deepcopy(kwargs['json']))
    action,node=next(responses)
    data={'model':'gpt-6.2-sol','status':'completed','usage':{'input_tokens':100,'output_tokens':10,'total_tokens':110},
          'output':[{'content':[{'type':'output_text','text':json.dumps({'action':action,'node_id':node})}]}]}
    return NS(ok=True,status_code=200,json=lambda:data)
  with patch.object(transport,'PROJECT',self.root),patch.object(transport.requests,'Session',Session):
   planner=FeaturePlanner('r2r',self.root,load_config(experience_mode='sparse'),self.library)
  picture=self.root/'image.jpg';picture.write_bytes(b'test')
  memory=NS(root=self.root,inspect=lambda node:({'node_id':node},[str(picture)]))
  feedback=[None,{'action':'move','execution_status':'reached'},self.failure(),self.failure('partial'),self.failure(),{'action':'move','execution_status':'reached'}]
  for step,item in enumerate(feedback):choose(planner,memory,self.snapshot(item),str(picture),step)
  self.assertEqual(len(captured),7) # Six navigation decisions plus one requested image inspection.
  self.assertEqual(planner.usage['requests'],7)
  self.assertEqual(planner.experience.stats['automatic_triggers'],4)
  def rules(payload):return sum('training_experience' in part.get('text','') for part in payload['input'][0]['content'])
  self.assertEqual([rules(payload) for payload in captured],[1,0,1,1,1,1,0])
  self.assertTrue(all(payload['text']['format']['schema']==SCHEMA for payload in captured))
  self.assertNotIn('recall',SCHEMA['properties']['action']['enum'])
  context=json.loads((self.root/'context_002_1_0_0.json').read_text())
  self.assertEqual(context['training_experience']['trigger'],'movement_failure')
  self.assertEqual(len(self.library.calls),1)
  planner.close()

if __name__=='__main__':unittest.main()
