"""API compatibility checks with recorded/synthetic responses; no network."""
import copy
import json
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
from planner import Planner, OperationalError, ResponseFormatError, parse_response_json

ACTION={'action':'move','node_id':'g1'}
def message(value=ACTION,phase=None):
 return {'type':'message','role':'assistant','phase':phase,'content':[{'type':'output_text','text':json.dumps(value)}]}
def response(output=None):
 return {'model':'gpt-6.2-sol','status':'completed','output':output if output is not None else [message()], 'usage':{'input_tokens':10,'output_tokens':2,'total_tokens':12}}

class ClientTests(unittest.TestCase):
 def setUp(self):
  self.tmp=tempfile.TemporaryDirectory();self.root=Path(self.tmp.name);self.calls=[]
  self.p=object.__new__(Planner);self.p.output=self.root;self.p.key='dummy';self.p.base='https://unused.invalid';self.p.instructions='unchanged';self.p.seq=0
  self.p.usage={k:0 for k in ['requests','input_tokens','output_tokens','total_tokens','cached_input_tokens','reasoning_tokens','failed_requests','requests_without_usage','api_seconds']}
 def tearDown(self):self.tmp.cleanup()
 def run_replies(self,replies,kind='navigation',validator=None):
  def post(url,**kwargs):
   self.calls.append(copy.deepcopy(kwargs['json']));code,data=replies.pop(0)
   def read():
    if isinstance(data,Exception):raise data
    return data
   return SimpleNamespace(ok=code<400,status_code=code,json=read)
  self.p.session=SimpleNamespace(post=post)
  with patch('planner.time.sleep'):
   return self.p._request_json(0,{'unchanged':'payload'},validator or self.p.validate_decision,kind)
 def test_single_and_within_message_fragments(self):
  m=message();text=m['content'][0]['text'];m['content']=[{'type':'output_text','text':text[:9]},{'type':'output_text','text':text[9:]}]
  self.assertEqual(self.run_replies([(200,response([m]))]),ACTION)
 def test_recorded_duplicate_commentary_final_requires_one_request(self):
  d=json.loads((Path(__file__).parent/'fixtures/duplicate_final_response.json').read_text())
  def validate(v):self.p.validate_decision({k:v[k] for k in ['action','node_id']})
  result=self.run_replies([(200,d)],validator=validate)
  self.assertEqual(result['node_id'],'g24');self.assertEqual(len(self.calls),1)
 def test_final_wins_over_commentary(self):
  other={'action':'stop','node_id':'old'}
  self.assertEqual(self.run_replies([(200,response([message(other,'commentary'),message(ACTION,'final_answer')]))]),ACTION)
 def test_unphased_identical_duplicates(self):
  self.assertEqual(self.run_replies([(200,response([message(),message()]))]),ACTION)
 def test_conflicting_finals_retry_without_guessing(self):
  d=response([message(ACTION,'final_answer'),message({'action':'stop','node_id':'old'},'final_answer')])
  self.assertEqual(self.run_replies([(200,d),(200,response())]),ACTION);self.assertEqual(len(self.calls),2)
 def test_commentary_alone_not_executed(self):
  self.assertEqual(self.run_replies([(200,response([message(ACTION,'commentary')])),(200,response())]),ACTION)
 def test_malformed_final_never_falls_back_to_commentary(self):
  m=message(phase='final_answer');m['content'][0]['text']='broken'
  self.assertEqual(self.run_replies([(200,response([message(ACTION,'commentary'),m])),(200,response())]),ACTION)
  self.assertEqual(self.p.usage['failed_requests'],1)
 def test_three_attempt_cap_and_full_usage(self):
  m=message();m['content'][0]['text']='{}{}';d=response([m])
  with self.assertRaises(OperationalError):self.run_replies([(200,d)]*3)
  self.assertEqual(len(self.calls),3);self.assertEqual(self.p.usage['total_tokens'],36)
  self.assertEqual(self.p.usage_by_kind['navigation']['failed_requests'],3)
  self.assertTrue(all(c==self.calls[0] for c in self.calls))
 def test_malformed_http_body_retries(self):
  self.assertEqual(self.run_replies([(200,ValueError('bad JSON')),(200,response())]),ACTION)
  self.assertEqual(self.p.usage['requests_without_usage'],1)
 def test_schema_failure_retries_and_accounts_review_kind(self):
  self.assertEqual(self.run_replies([(200,response([message({'action':'bad'})])),(200,response())],kind='completion_review'),ACTION)
  self.assertEqual(self.p.usage_by_kind['completion_review']['total_tokens'],24)
 def test_incomplete_response_retries(self):
  d=response();d['status']='incomplete'
  self.assertEqual(self.run_replies([(200,d),(200,response())]),ACTION)
 def test_model_mismatch_never_retries(self):
  d=response();d['model']='wrong'
  with self.assertRaisesRegex(OperationalError,'routing'):self.run_replies([(200,d)])
  self.assertEqual(len(self.calls),1)
 def test_http403_never_retries(self):
  with self.assertRaisesRegex(OperationalError,'403'):self.run_replies([(403,{'error':{'message':'denied'}})])
  self.assertEqual(len(self.calls),1)
 def test_transient_http_retry_preserved(self):
  self.assertEqual(self.run_replies([(502,{}),(200,response())]),ACTION)
  self.assertTrue((self.root/'network_wait.json').exists())

if __name__=='__main__':unittest.main()
