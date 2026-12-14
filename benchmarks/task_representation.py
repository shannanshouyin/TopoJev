"""Instruction-bound skill constraints and persistent, evidence-linked task state.
No API, simulator, training routes or evaluation labels are read here.
"""
import copy
import hashlib
import json
import re
from pathlib import Path
from common import append, write
from planner import SCHEMA

PROMPT = '''\nTASK REPRESENTATION:
Use task_representation to track the current instruction, not a generic rule list.
Clause IDs preserve the instruction order; segmentation is a textual aid, not a
claim that each clause is one action. Update active_clause_id to the current
unfinished clause using the current observation. Earlier state entries are your
previous assessments, not verified facts. Correct them when new evidence disagrees.
Return task_state alongside action and node_id in this SAME response. Use at most
4 clause_updates. Mark a clause satisfied only with observation evidence for its
semantic condition; a requested move or reached waypoint alone is insufficient.
Use only listed evidence IDs. goal_status assesses the instruction endpoint, not
benchmark success. No constraint alone authorizes STOP. Bound constraints apply
only when their conditions hold; never introduce landmarks from other routes.
Do not advance just because a move was commanded; partial motion can still satisfy
a semantic event, so check the actual observation. Preserve legal actions/budgets.
'''

STATE_SCHEMA = {'type':'object','additionalProperties':False,'properties':{
    'active_clause_id':{'type':'string'},
    'clause_updates':{'type':'array','items':{'type':'object','additionalProperties':False,
        'properties':{'clause_id':{'type':'string'},'status':{'type':'string','enum':['pending','satisfied','uncertain']},
                      'evidence_refs':{'type':'array','items':{'type':'string'}}},
        'required':['clause_id','status','evidence_refs']}},
    'goal_status':{'type':'string','enum':['unconfirmed','supported','contradicted']},
    'goal_evidence_refs':{'type':'array','items':{'type':'string'}}},
    'required':['active_clause_id','clause_updates','goal_status','goal_evidence_refs']}
TASK_SCHEMA=copy.deepcopy(SCHEMA)
TASK_SCHEMA['properties']['task_state']=STATE_SCHEMA
TASK_SCHEMA['required'].append('task_state')

# Conditional contracts replace narrative routes. All landmark/direction bindings
# come from the exact CURRENT clause. Patterns are applicability candidates only.
CONTRACTS = [
 ('cross_before_turn',[r'\b(exit|through|cross\w*)\b',r'\b(left|right|turn)\b'],
  'turn follows a threshold crossing','crossing observed before later turn','do not turn on the near side'),
 ('ordinal_reference',[r'\b(first|second|third|next|last)\b',r'\bdoor\w*\b'],
  'opening order is relative to an instructed origin','origin and eligible opening order identified','do not count before the origin'),
 ('intermediate_landmark',[r'\b(past|pass\w*|through)\b'],
  'this clause is followed by a further route event','intermediate event observed; later instruction remains','do not treat an intermediate reference as the endpoint'),
 ('endpoint_relation',[r'\b(stop|wait|finish)\b',r'\b(at|by|beside|between|inside|near|front|on)\b'],
  'this is the final location clause','current position satisfies the stated spatial relation','visibility alone does not establish the relation'),
 ('heading_after_reorientation',[r'\b(turn around|turn back|reverse)\b'],
  'a directional choice follows reorientation','reorientation completed before interpreting the next relative direction','do not use the old heading'),
 ('stair_landing_transition',[r'\b(stair\w*|flight\w*)\b',r'\b(top|bottom|foot|landing)\b'],
  'a later action is tied to the specified stair endpoint','specified landing reached before that action','a visible landing is not arrival'),
 ('stair_flight_count',[r'\bflight\w*\b',r'\b(first|second|one|two|three)\b'],
  'instruction specifies a flight count','requested flights completed before next transition','do not add another flight'),
 ('stairs_as_landmark',[r'\bstair\w*\b',r'\b(past|by|toward\w*)\b'],
  'stairs are a pass-by or approach reference only','requested relation to stairs satisfied','do not infer ascent or descent'),
 ('relative_side_not_turn',[r'\b(left|right) (of|side of|side)\b'],
  'side word identifies a passage relative to a reference','passage matches the stated reference relation','do not convert the side descriptor into an immediate turn'),
 ('conjunctive_landmarks',[r'\bwith\b',r'\band\b'],
  'multiple features jointly identify a candidate','the named features agree on the same candidate','one shared feature does not resolve ambiguity'),
 ('between_passage',[r'\bbetween\b',r'\b(walk|go|move|pass|through)\b'],
  'route goes between references','traversed the intervening passage','passing both on one side is insufficient'),
 ('approach_not_traverse',[r'\b(toward\w*|approach|go to)\b'],
  'only an approach is requested','approach relation established using current evidence','do not invent entry, interaction or a later destination'),
 ('distance_scope',[r'\b(metres?|meters?|paces|few steps|little way|short distance)\b'],
  'distance modifies a specific segment','advance measured from the instructed segment origin','do not apply distance to another segment'),
 ('onward_not_return',[r'\b(next|another)\b',r'\bdoor\w*\b'],
  'next opening differs from the recently crossed opening','candidate is the instructed onward opening','return is valid if explicitly requested'),
 ('entry_not_visibility',[r'\b(enter|into|inside)\b'],
  'clause requires entering the specified region','threshold crossing supported by current view and execution','seeing interior features does not prove entry'),
 ('endpoint_orientation',[r'\b(stop|wait|finish)\b',r'\bfac(e|ing)\b'],
  'final clause explicitly requires a facing direction','both location and facing relation are satisfied','facing from the wrong location is insufficient'),
 ('separate_turn_events',[r'\b(turn|left|right)\b',r'\b(second|another|before|after)\b'],
  'successive turns belong to separate route events','intervening event completed before the next turn','do not merge turns at one location'),
 ('pass_before_turn',[r'\b(past|pass\w*)\b',r'\b(turn|left|right)\b'],
  'turn follows passing a reference','reference passed before taking later turn','seeing or approaching the reference is insufficient')]


def manifest():
    return {'name':'vln-instruction-guidance','display_name':'skill2.0','version':'2.0','mode':'structured','rule_count':len(CONTRACTS),
            'prompt_sha256':hashlib.sha256(PROMPT.encode()).hexdigest(),
            'representation_sha256':hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
            'extra_API_requests':0,'max_bound_constraints':2,
            'state_semantics':'Model-reported, reference-checked; not visually verified by code.'}


def clauses(instruction):
    # Do not split arbitrary "and" or decimal numbers. Keep exact source spans.
    chunks=[];start=0
    for match in re.finditer(r'[.!?;](?=\s|$)|[。！？；]|\b(?:and\s+)?then\b', instruction, re.I):
        end=match.end() if match.group()[0] in '.!?;。！？；' else match.start()
        if instruction[start:end].strip():chunks.append((start,end))
        start=match.end()
    if instruction[start:].strip():chunks.append((start,len(instruction)))
    if not chunks:chunks=[(0,len(instruction))]
    return [{'id':'c%d'%i,'text':instruction[a:b].strip(),'source_span':[a,b]} for i,(a,b) in enumerate(chunks)]


class TaskRepresentation:
    def __init__(self, output):
        self.output=Path(output);self.instruction=None;self.clauses=[];self.state={}
        self.evidence={};self.active=None;self.goal={'status':'unconfirmed','evidence_refs':[]}
        self.last_context=None

    def observe(self, snapshot, history):
        instruction=snapshot['instruction']
        if self.instruction is None:
            self.instruction=instruction;self.clauses=clauses(instruction);self.active=self.clauses[0]['id']
        elif instruction!=self.instruction:raise ValueError('Instruction changed inside an episode')
        step=snapshot['decision_step']
        self.evidence['obs:%d'%step]={'source':'observation','step':step,'node_id':snapshot['current_node_id']}
        for i,receipt in enumerate(history):
            self.evidence['exec:%d'%i]={'source':'execution','step':i,'action':receipt.get('action'),
              'status':receipt.get('execution_status','unchecked'),'target_residual_m':receipt.get('target_residual_m')}

    def inspected(self, node, step):
        # Called only after host memory.inspect actually returns images.
        self.evidence['inspect:%d:%s'%(step,node)]={'source':'observation','step':step,'node_id':node}

    def context(self):
        clause=next(c for c in self.clauses if c['id']==self.active)
        last=self.clauses[-1]['id'];constraints=[]
        index=self.clauses.index(clause)
        adjacent=self.clauses[max(0,index-1):min(len(self.clauses),index+2)]
        relational={'cross_before_turn','heading_after_reorientation','stair_landing_transition','separate_turn_events','pass_before_turn'}
        for key,patterns,condition,completion,avoid in CONTRACTS:
            scope=adjacent if key in relational else [clause]
            text=' '.join(item['text'] for item in scope)
            if not all(re.search(p,text,re.I) for p in patterns):continue
            if key.startswith('endpoint_') and self.active!=last:continue
            if key=='intermediate_landmark' and self.active==last:continue
            constraints.append({'id':key,'bound_clause_id':self.active,'condition':condition,
              'related_clause_ids':[item['id'] for item in scope],
              'completion_evidence':completion,'avoid':avoid})
        # Most specific lexical match first; deterministic tie-break, never reward/GT.
        counts={x[0]:len(x[1]) for x in CONTRACTS}
        constraints.sort(key=lambda x:(-counts[x['id']],x['id']))
        self.last_context={'instruction_clauses':self.clauses,'active_clause_id':self.active,
          'progress_assessments':self.state,'goal_assessment':self.goal,
          'endpoint_clause':self.clauses[-1],
          'preceding_clause_id':self.clauses[index-1]['id'] if index else None,
          'bound_constraints':constraints[:2],
          'evidence_catalog':self.evidence,
          'note':'Progress/goal entries are prior model assessments. Recheck against current observation. Constraint matches are candidates, not assertions that their conditions hold.'}
        return self.last_context

    def commit(self, update, step):
        """Atomically accept only valid IDs/references. No extra API correction loop."""
        try:
            keys={'active_clause_id','clause_updates','goal_status','goal_evidence_refs'}
            if not isinstance(update,dict) or set(update)!=keys:raise ValueError('invalid_state_fields')
            ids={c['id'] for c in self.clauses}
            if update['active_clause_id'] not in ids:raise ValueError('unknown_active_clause')
            updates=update['clause_updates']
            if not isinstance(updates,list) or len(updates)>4:raise ValueError('too_many_updates')
            seen=set()
            def refs(values, require_visual):
                if not isinstance(values,list) or any(not isinstance(k,str) or k not in self.evidence for k in values):raise ValueError('unknown_evidence')
                if require_visual and not any(self.evidence[k]['source']=='observation' for k in values):raise ValueError('missing_observation_evidence')
            new_state=copy.deepcopy(self.state)
            for item in updates:
                if not isinstance(item,dict) or set(item)!={'clause_id','status','evidence_refs'}:raise ValueError('invalid_clause_update')
                key=item['clause_id'];status=item['status']
                if key not in ids or key in seen:raise ValueError('unknown_or_duplicate_clause')
                if status not in ('pending','satisfied','uncertain'):raise ValueError('invalid_status')
                refs(item['evidence_refs'],status=='satisfied');seen.add(key)
                new_state[key]={'status':status,'evidence_refs':item['evidence_refs'],'reported_step':step,'source':'model_assessment'}
            if update['goal_status'] not in ('unconfirmed','supported','contradicted'):raise ValueError('invalid_goal_status')
            refs(update['goal_evidence_refs'],update['goal_status']!='unconfirmed')
            self.active=update['active_clause_id'];self.state=new_state
            self.goal={'status':update['goal_status'],'evidence_refs':update['goal_evidence_refs'],'reported_step':step,'source':'model_assessment'}
            accepted=True;error=None
        except (ValueError,TypeError,KeyError) as exc:
            accepted=False;error=str(exc)
        append(self.output/'task_state_updates.jsonl',{'step':step,'accepted':accepted,'error':error,'update':update})
        write(self.output/'task_state.json',{'active_clause_id':self.active,'clauses':self.clauses,'progress_assessments':self.state,'goal_assessment':self.goal})
        return accepted
