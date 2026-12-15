"""Offline integration checks: actual choose/HTTP payload path, no paid calls."""
import copy
import json
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from completion_review import MAX_IMAGES
from decision import choose
from experience import FeaturePlanner
from harness_config import load_config, freeze_protocol
from planner import Planner, OperationalError
from task_representation import PROMPT, TASK_SCHEMA
from vln_harness.protocol import aggregate_results


def state(active='c0', updates=None, goal='unconfirmed', goal_refs=None):
    return {'active_clause_id':active, 'clause_updates':updates or [],
            'goal_status':goal, 'goal_evidence_refs':goal_refs or []}


def completed(key='c0', ref='obs:0'):
    return {'clause_id':key, 'status':'satisfied', 'evidence_refs':[ref]}


def action(update=None, kind='move', node='g1'):
    return {'action':kind, 'node_id':node, 'task_state':update or state()}


class ReviewTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.episode = self.root/'episodes'/'1';self.episode.mkdir(parents=True)
        self.panorama = self.root/'p0.jpg';self.panorama.write_bytes(b'offline-image-fixture')
        self.memory = SimpleNamespace(root=self.episode, history=[], records={})
        self.snapshot = {'instruction':'Exit the room. Turn left. Stop by the sofa.',
            'decision_step':0, 'current_node_id':'0', 'current_position':[0.,0.,0.],
            'current_heading_rad':0., 'legal_move_ids':['g1','g2'],
            'legal_stop_ids':['0','old'], 'legal_inspect_ids':[],
            'scoring_only_secret':'NEVER_SEND_THIS_TO_REVIEW'}
        self.calls = []

    def tearDown(self):
        self.tmp.cleanup()

    def planner(self, replies, enabled=True, benchmark='r2r', movement=False):
        def init(p, benchmark, output):
            p.instructions='Base prompt';p.output=Path(output);p.seq=0;p.base='https://unused.invalid';p.key='dummy'
            p.usage={k:0 for k in ('requests','input_tokens','output_tokens','total_tokens',
                'cached_input_tokens','reasoning_tokens','failed_requests','requests_without_usage','api_seconds')}
        cfg = dict(load_config(), skill_mode='structured', experience_mode='off',
                   movement_validation=movement, completion_review=enabled)
        with patch.object(Planner,'__init__',init):
            p=FeaturePlanner(benchmark,self.episode,cfg)
        calls=self.calls
        class Session:
            def post(self,url,**kwargs):
                payload=copy.deepcopy(kwargs['json']);calls.append(payload)
                reply=replies.pop(0)
                if callable(reply):reply=reply(payload)
                data={'model':'gpt-6.2-sol','status':'completed',
                    'usage':{'input_tokens':10,'output_tokens':2,'total_tokens':12},
                    'output':[{'content':[{'type':'output_text','text':json.dumps(reply)}]}]}
                return SimpleNamespace(ok=True,status_code=200,json=lambda:data)
        p.session=Session()
        return p

    def verdict(self, value='accept', ref=None):
        def reply(payload):
            self.assertEqual(payload['text']['format']['name'],'completion_review')
            ctx=json.loads(payload['input'][0]['content'][0]['text'])
            self.assertNotIn('NEVER_SEND_THIS_TO_REVIEW',json.dumps(ctx))
            self.assertNotIn('ground_truth',json.dumps(ctx))
            return {'assessments':[{'claim_id':c['claim_id'],'verdict':value,
                'evidence_refs':[ref or ctx['visual_evidence_ids'][0]],
                'feedback':'The current view does not establish crossing.' if value!='accept' else 'The views support the requested transition.'}
                for c in ctx['claims']]}
        return reply

    def run_choose(self,p):
        return choose(p,self.memory,self.snapshot,self.panorama,self.snapshot['decision_step'])

    def test_disabled_preserves_prompt_schema_and_single_request(self):
        p=self.planner([action(state('c1',[completed()]))],False)
        result=self.run_choose(p)
        self.assertEqual(result['action'],'move')
        self.assertEqual(len(self.calls),1)
        self.assertEqual(self.calls[0]['instructions'],'Base prompt'+PROMPT)
        self.assertEqual(self.calls[0]['text']['format']['schema'],TASK_SCHEMA)
        self.assertIsNone(p.completion_review)
        self.assertEqual(p.task_representation.active,'c1')
        self.assertFalse((self.episode/'completion_reviews.jsonl').exists())

    def test_reject_retains_state_and_replans_before_dispatch_then_accepts(self):
        p=self.planner([action(state('c1',[completed()]),node='g2'),self.verdict('reject'),action(node='g1')])
        result=self.run_choose(p)
        self.assertEqual(result['node_id'],'g1')
        self.assertEqual(p.task_representation.active,'c0')
        self.assertEqual(p.task_representation.state,{})
        self.assertEqual([c['text']['format']['name'] for c in self.calls],
                         ['navigation_action','completion_review','navigation_action'])
        ctx=json.loads(self.calls[2]['input'][0]['content'][2]['text'])['task_representation']
        self.assertFalse(ctx['completion_review_feedback']['accepted'])
        dispatched=[json.loads(l)['decision']['node_id'] for l in (self.episode/'decisions.jsonl').read_text().splitlines()]
        self.assertEqual(dispatched,['g1'])
        self.assertEqual(p.usage['requests'],3)
        self.assertEqual(p.usage_by_kind['completion_review']['total_tokens'],12)
        self.assertEqual(p.usage_by_kind['navigation']['total_tokens'],24)

    def test_accept_reads_start_and_current_and_repeated_status_is_free(self):
        replies=[action(),action(state('c1',[completed(ref='obs:1')])),self.verdict(),
                 action(state('c1',[completed(ref='obs:2')]))]
        p=self.planner(replies,benchmark='rxr',movement=True)
        self.run_choose(p)
        self.snapshot['decision_step']=1
        self.memory.history=[{'action':'move','execution_status':'reached','distance_to_goal':999,'success':1}]
        self.panorama=self.root/'p1.jpg';self.panorama.write_bytes(b'new-observation')
        self.run_choose(p)
        ctx=json.loads(self.calls[2]['input'][0]['content'][0]['text'])
        self.assertEqual(set(ctx['visual_evidence_ids']),{'obs:0','obs:1'})
        self.assertNotIn('success',ctx['execution_receipts'][0])
        self.assertNotIn('distance_to_goal',ctx['execution_receipts'][0])
        self.assertEqual(p.task_representation.active,'c1')
        self.assertEqual(p.completion_review.starts['c1'],'obs:1')
        self.snapshot['decision_step']=2
        self.run_choose(p)
        self.assertEqual(len(self.calls),4)
        self.assertEqual(p.completion_review.stats['reviews'],1)

    def test_forward_pointer_jump_cannot_bypass_gate(self):
        p=self.planner([action(state('c2')),self.verdict('uncertain'),action()])
        self.run_choose(p)
        ctx=json.loads(self.calls[1]['input'][0]['content'][0]['text'])
        self.assertEqual(ctx['claims'][0]['claim_id'],'advance')
        self.assertEqual([c['id'] for c in ctx['claims'][0]['crossed_clauses']],['c0','c1'])
        self.assertEqual(p.task_representation.active,'c0')

    def test_remote_stop_uses_actual_target_view_and_denial_never_stops(self):
        old=self.root/'old.jpg';old.write_bytes(b'old-visited-view')
        self.memory.records['old']={'kind':'visited','panorama':str(old),'created_step':0,'position':[2.,0.,0.]}
        p=self.planner([action(kind='stop',node='old'),self.verdict('reject'),action()])
        result=self.run_choose(p)
        self.assertEqual(result['action'],'move')
        ctx=json.loads(self.calls[1]['input'][0]['content'][0]['text'])
        self.assertEqual(ctx['claims'][0]['kind'],'stop_target')
        self.assertTrue(any('intended_stop_location' in i['roles'] for i in ctx['images']))

    def test_fabricated_review_evidence_is_rejected_and_counted(self):
        p=self.planner([action(state('c1',[completed()]))]+[self.verdict(ref='obs:999') for _ in range(3)])
        with self.assertRaises(OperationalError):self.run_choose(p)
        self.assertEqual(p.task_representation.active,'c0')
        self.assertEqual(p.task_representation.state,{})
        self.assertEqual(p.usage_by_kind['completion_review']['failed_requests'],3)
        self.assertFalse((self.episode/'decisions.jsonl').exists())

    def test_review_budget_keeps_progress_and_allows_legal_move(self):
        proposal=action(state('c1',[completed()]))
        p=self.planner([proposal,self.verdict('uncertain'),proposal,self.verdict('uncertain'),proposal])
        result=self.run_choose(p)
        self.assertEqual(result['action'],'move')
        self.assertEqual(result['task_state'],state())
        self.assertEqual(p.completion_review.stats['budget_recovery_actions'],1)
        self.assertEqual(len(self.calls),5)
        self.assertEqual(p.completion_review.stats['reviews'],2)
        self.assertEqual(p.completion_review.stats['budget_exhausted'],1)
        self.assertEqual(p.task_representation.active,'c0')
        self.assertTrue((self.episode/'decisions.jsonl').exists())
        self.assertEqual(p.task_representation.state,{})

    def test_budget_stop_terminates_current_without_accepting_remote_goal(self):
        proposal=action(state('c2',goal='supported',goal_refs=['obs:0']),kind='stop',node='old')
        p=self.planner([proposal,self.verdict('uncertain'),proposal,self.verdict('reject'),proposal])
        result=self.run_choose(p)
        self.assertEqual((result['action'],result['node_id']),('stop','0'))
        self.assertEqual(result['termination_reason'],'completion_review_budget')
        self.assertEqual(p.task_representation.active,'c0')
        self.assertEqual(p.task_representation.goal['status'],'unconfirmed')
        self.assertEqual(p.completion_review.stats['budget_terminations'],1)
        self.assertEqual(len(self.calls),5)

    def test_invalid_progress_budget_recovers_without_review_api(self):
        bad=action(state('c1',[completed(ref='missing')]))
        p=self.planner([bad,bad,bad])
        result=self.run_choose(p)
        self.assertEqual(result['action'],'move')
        self.assertEqual(result['task_state'],state())
        self.assertEqual(p.completion_review.stats['reviews'],0)
        self.assertEqual(len(self.calls),3)

    def test_budget_resets_on_next_observation(self):
        proposal=action(state('c1',[completed()]))
        p=self.planner([proposal,self.verdict('uncertain'),proposal,self.verdict('uncertain'),proposal,
            action(state('c1',[completed(ref='obs:1')])),self.verdict()])
        self.run_choose(p)
        self.snapshot['decision_step']=1
        self.run_choose(p)
        self.assertEqual(p.task_representation.active,'c1')
        self.assertEqual(p.completion_review.stats['reviews'],3)

    def test_budget_inspect_retains_state_then_returns_legal_move(self):
        proposal=action(state('c1',[completed()]))
        self.snapshot['legal_inspect_ids']=['g1']
        self.memory.inspect=lambda node: ({'kind':'visited','created_step':0},[])
        p=self.planner([proposal,self.verdict('uncertain'),proposal,self.verdict('uncertain'),
                       action(state('c1',[completed()]),kind='inspect'),proposal])
        result=self.run_choose(p)
        self.assertEqual(result['action'],'move')
        self.assertEqual(p.task_representation.active,'c0')
        self.assertEqual(p.completion_review.stats['reviews'],2)
        self.assertEqual(len(self.calls),6)
        self.assertEqual(p.completion_review.stats['budget_recovery_actions'],2)

    def test_budget_preserves_previously_accepted_state_exactly(self):
        proposal=action(state('c1',[completed()]))
        p=self.planner([proposal,self.verdict(),action(state('c2',[completed('c1','obs:1')])),
            self.verdict('reject'),action(state('c2')),self.verdict('uncertain'),action(state('c2'))])
        self.run_choose(p)
        old=copy.deepcopy((p.task_representation.state,p.task_representation.goal))
        self.snapshot['decision_step']=1
        self.run_choose(p)
        self.assertEqual(p.task_representation.active,'c1')
        self.assertEqual((p.task_representation.state,p.task_representation.goal),old)

    def test_bad_progress_does_not_spend_review_calls(self):
        bad=action(state('c1',[completed(ref='missing')]))
        p=self.planner([bad,action()])
        self.run_choose(p)
        self.assertEqual(p.completion_review.stats['reviews'],0)
        self.assertEqual(p.completion_review.stats['invalid_proposals'],1)
        self.assertEqual(len(self.calls),2)

    def test_illegal_action_is_corrected_before_any_review(self):
        p=self.planner([action(state('c1',[completed()]),node='not-a-node'),action()])
        self.run_choose(p)
        self.assertEqual(p.completion_review.stats['reviews'],0)
        self.assertEqual(p.task_representation.active,'c0')
        self.assertEqual(len(self.calls),2)

    def test_inspection_carries_capture_pose_and_review_images_are_bounded(self):
        inspected=self.root/'source.jpg';inspected.write_bytes(b'frontier-source-view')
        self.snapshot['legal_inspect_ids']=['g1']
        record={'kind':'frontier','position':[99.,0.,99.], 'evidence':[{
            'path':str(inspected),'capture_step':0,'capture_node':'0','capture_position':[0.,0.,0.]}]}
        self.memory.inspect=lambda node:(record,[str(inspected)])
        p=self.planner([action(kind='inspect'),action(state('c1',[completed(ref='inspect:0:g1')])),self.verdict()])
        self.run_choose(p)
        ctx=json.loads(self.calls[2]['input'][0]['content'][0]['text'])
        source=next(i for i in ctx['images'] if 'inspect:0:g1' in i['evidence_ids'])
        self.assertEqual(source['capture_position'],[0.,0.,0.])
        self.assertEqual(source['capture_node'],'0')
        self.assertEqual(source['source'],'inspected_frontier')
        self.assertLessEqual(len(ctx['images']),MAX_IMAGES)
        # A single inspection may contain many images: actual payload stays bounded.
        review=p.completion_review
        extra=[]
        for i in range(12):
            path=self.root/('extra%d.jpg'%i);path.write_bytes(b'image');extra.append(str(path))
        review.inspected('g2',0,{'kind':'frontier'},extra)
        p.task_representation.inspected('g2',0)
        decision=action(state('c2',[completed('c2','inspect:0:g2')]))
        ctx,images=review.build_context(decision,review.claims(decision),self.memory)
        self.assertEqual(len(images),MAX_IMAGES)
        self.assertIn('obs:0',ctx['visual_evidence_ids'])

    def test_config_and_resume_isolation(self):
        cfg_path=self.root/'config.json'
        for movement in (False,True):
            cfg_path.write_text(json.dumps({'skill_mode':'structured','movement_validation':movement}))
            cfg=load_config(cfg_path,completion_review=True)
            self.assertEqual(cfg['movement_validation'],movement)
            self.assertTrue(cfg['completion_review'])
            self.assertFalse(load_config(cfg_path,completion_review=False)['completion_review'])
        cfg_path.write_text(json.dumps({'skill_mode':'full','completion_review':True}))
        with self.assertRaises(ValueError):load_config(cfg_path)
        with self.assertRaises(ValueError):load_config(completion_review='on')
        selection=self.root/'subset.json';selection.write_text('["1"]')
        out=self.root/'protocol'
        cfg=dict(load_config(),skill_mode='structured',completion_review=True)
        freeze_protocol(out,'r2r',cfg,selection)
        with self.assertRaises(ValueError):freeze_protocol(out,'r2r',dict(cfg,completion_review=False),selection)

    def test_summary_includes_archived_review_cost_once(self):
        p=self.planner([action(state('c1',[completed()])),self.verdict()])
        self.run_choose(p)
        (self.episode/'result.json').write_text(json.dumps({'episode_id':'1','metrics':{'success':1},'episode_wall_seconds':2}))
        archived=self.root/'incomplete_attempts'/'old';archived.mkdir(parents=True)
        (archived/'usage.json').write_text(json.dumps({'total_tokens':7}))
        (archived/'usage_by_kind.json').write_text(json.dumps({'completion_review':{'total_tokens':7}}))
        result=aggregate_results(self.root,['1'])
        self.assertEqual(result['actual_usage']['total_tokens'],31)
        self.assertEqual(result['usage_by_kind']['completion_review']['total_tokens'],19)
        self.assertEqual(result['completion_review_stats']['accepted'],1)


if __name__=='__main__':unittest.main()
