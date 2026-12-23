"""Optional visual completion gate inspired by Three-Step Nav's Look Backward.

Independent implementation for the existing skill2.0 state/action contract.
No simulator, scorer, GT data, LangChain or new learned model dependencies.
"""
import hashlib
import json
from pathlib import Path

from common import append, write, encode
from planner import OperationalError, image_content

MAX_IMAGES = 8
MAX_REVIEWS_PER_DECISION = 2
MAX_REPLANS_PER_DECISION = 2
UPSTREAM = 'https://github.com/ZoeyZheng0/ThreeStepNav'
UPSTREAM_COMMIT = '9fde5e1b049382765a3a59c558100bf6c4e1799d'

NAVIGATION_PROMPT = '''\nSUBTASK COMPLETION REVIEW IS ENABLED:
New satisfied clauses, forward progress, supported endpoint claims and STOP
requests are proposals. The host reviews visual history before accepting them.
If review rejects a proposal, its action is NOT executed and the prior task state
is retained. Use the returned missing-evidence feedback to continue navigation or
inspect relevant evidence. Do not repeat an unsupported completion unchanged.
Only explicit accepted state is progress; physical arrival alone is insufficient.
'''

REVIEW_PROMPT = '''You review proposed instruction progress for a VLN navigator.
Assess every supplied claim using the original instruction, retained task state,
the labeled images actually supplied, and measured execution receipts. Images may
be historical; read their capture step, position and role. A frontier source view
is NOT a view from the frontier. Instruction fragments are textual spans, not
guaranteed atomic actions. Judge the meaning in the full instruction.
For each claim return accept, reject, or uncertain, a short observable-evidence
summary or missing-evidence description in feedback, and supporting evidence_refs.
Accept only when the supplied visual evidence supports the claimed completion or
transition; seeing a landmark or issuing/reaching a waypoint alone is insufficient.
Forward advances must not silently skip unsatisfied obligations. Earlier completed
states are fallible assessments, not truth. Do not invent an intermediate goal.
An endpoint claim concerns the CURRENT pose. A stop_target claim instead concerns
the named visited stop node: the native controller will TRY to return there before
STOP. Review that intended location using its labeled historical view; do not claim
return execution already succeeded. Budget-forced termination is outside this gate.
You have no GT path, success label or goal distance. Do not estimate benchmark
success. Return exactly one assessment per claim_id. Acceptance requires at least
one supplied image evidence ID; references must come from provided_evidence_ids.
If the views do not establish the required relation or ordering, use uncertain.
Do not output navigation actions, private reasoning, or an alternative route.
'''

REVIEW_SCHEMA = {
    'type': 'object', 'additionalProperties': False,
    'properties': {'assessments': {'type': 'array', 'items': {
        'type': 'object', 'additionalProperties': False,
        'properties': {
            'claim_id': {'type': 'string'},
            'verdict': {'type': 'string', 'enum': ['accept', 'reject', 'uncertain']},
            'evidence_refs': {'type': 'array', 'items': {'type': 'string'}},
            'feedback': {'type': 'string'}},
        'required': ['claim_id', 'verdict', 'evidence_refs', 'feedback']}}},
    'required': ['assessments']}


def manifest(base_skill='skill2.0'):
    return {'name': 'three-step-subtask-completion-review', 'revision': 2,
            'base_skill': base_skill, 'upstream': UPSTREAM, 'upstream_commit': UPSTREAM_COMMIT,
            'adaptation': 'Independent Look Backward completion gate; not the full upstream planner',
            'source_sha256': hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
            'prompt_sha256': hashlib.sha256(REVIEW_PROMPT.encode()).hexdigest(),
            'max_images': MAX_IMAGES, 'max_reviews_per_decision': MAX_REVIEWS_PER_DECISION,
            'max_replans_per_decision': MAX_REPLANS_PER_DECISION,
            'budget_policy': 'retain_state_allow_legal_move_inspect_else_terminate_current',
            'evidence_semantics': 'VLM assessment of supplied images, not ground-truth verification'}


def validate_proposal(rep, update):
    """Preflight the existing skill2.0 contract without committing or writing state."""
    if not isinstance(update, dict) or set(update) != {
            'active_clause_id', 'clause_updates', 'goal_status', 'goal_evidence_refs'}:
        raise ValueError('invalid_state_fields')
    ids = {c['id'] for c in rep.clauses}
    if update['active_clause_id'] not in ids:
        raise ValueError('unknown_active_clause')
    updates = update['clause_updates']
    if not isinstance(updates, list) or len(updates) > 4:
        raise ValueError('too_many_updates')

    def check_refs(values, visual):
        if not isinstance(values, list) or any(not isinstance(v, str) or v not in rep.evidence for v in values):
            raise ValueError('unknown_evidence')
        if visual and not any(rep.evidence[v]['source'] == 'observation' for v in values):
            raise ValueError('missing_observation_evidence')

    seen = set()
    for item in updates:
        if not isinstance(item, dict) or set(item) != {'clause_id', 'status', 'evidence_refs'}:
            raise ValueError('invalid_clause_update')
        key, status = item['clause_id'], item['status']
        if key not in ids or key in seen:
            raise ValueError('unknown_or_duplicate_clause')
        seen.add(key)
        if status not in ('pending', 'satisfied', 'uncertain'):
            raise ValueError('invalid_status')
        check_refs(item['evidence_refs'], status == 'satisfied')
    if update['goal_status'] not in ('unconfirmed', 'supported', 'contradicted'):
        raise ValueError('invalid_goal_status')
    check_refs(update['goal_evidence_refs'], update['goal_status'] != 'unconfirmed')


class CompletionReview:
    def __init__(self, representation, planner):
        self.rep, self.planner = representation, planner
        self.root = representation.output
        self.frames, self.starts = {}, {}
        self.feedback = None
        self.stats = {'reviews': 0, 'accepted': 0, 'rejected': 0, 'uncertain': 0,
                      'replans': 0, 'invalid_proposals': 0, 'budget_exhausted': 0, 'errors': 0,
                      'budget_recovery_actions': 0, 'budget_terminations': 0}

    def observe(self, snapshot, panorama, memory):
        self.snapshot = snapshot
        self.reviews = self.replans = 0
        step = snapshot['decision_step']
        self.current_ref = 'obs:%d' % step
        self.frames[self.current_ref] = [dict(path=str(panorama), capture_step=step,
            capture_node=snapshot['current_node_id'],
            capture_position=snapshot.get('current_position'),
            capture_heading_rad=snapshot.get('current_heading_rad'), source='current_panorama')]
        self.starts.setdefault(self.rep.active, self.current_ref)

    def inspected(self, node, step, record, paths):
        views = record.get('views', []) + record.get('evidence', [])
        assets = []
        for path in paths:
            view = next((v for v in views if v.get('path') == str(path)), {})
            # Visited panorama captures are stored at created_step. Frontier images
            # retain their SOURCE pose, never the predicted frontier's position.
            visited = record.get('kind') == 'visited'
            assets.append(dict(path=str(path), source='inspected_' + record.get('kind', 'unknown'),
                capture_step=view.get('capture_step', record.get('created_step') if visited else None),
                capture_node=view.get('capture_node', node if visited else None),
                capture_position=view.get('capture_position', record.get('position') if visited else None)))
        self.frames['inspect:%d:%s' % (step, node)] = assets

    def claims(self, decision):
        update = decision['task_state']
        clauses = {c['id']: c for c in self.rep.clauses}
        claims = []
        for item in update['clause_updates']:
            key = item['clause_id']
            if item['status'] == 'satisfied' and self.rep.state.get(key, {}).get('status') != 'satisfied':
                claims.append({'claim_id': 'complete:' + key, 'kind': 'clause_completion',
                               'clause_id': key, 'text': clauses[key]['text']})
        order = [c['id'] for c in self.rep.clauses]
        old, new = order.index(self.rep.active), order.index(update['active_clause_id'])
        if new > old:
            claims.append({'claim_id': 'advance', 'kind': 'forward_advance',
                'from_clause': self.rep.active, 'to_clause': update['active_clause_id'],
                'crossed_clauses': self.rep.clauses[old:new]})
        if update['goal_status'] == 'supported' and self.rep.goal['status'] != 'supported':
            claims.append({'claim_id': 'endpoint', 'kind': 'current_endpoint',
                           'text': self.rep.clauses[-1]['text']})
        if decision['action'] == 'stop':
            claims.append({'claim_id': 'stop', 'kind': 'stop_target',
                           'node_id': decision['node_id'], 'text': self.rep.clauses[-1]['text']})
        return claims

    def build_context(self, decision, claims, memory):
        rep = self.rep
        refs = [self.current_ref, self.starts[rep.active]]
        if decision['action'] == 'stop':
            node = decision['node_id']
            record = memory.records.get(node, {})
            if node != self.snapshot['current_node_id'] and record.get('kind') == 'visited' and record.get('panorama'):
                key = 'stop_target:%d:%s' % (self.snapshot['decision_step'], node)
                self.frames[key] = [dict(path=record['panorama'], source='visited_stop_target',
                    capture_node=node, capture_step=record.get('created_step'),
                    capture_position=record.get('position'))]
                refs.append(key)
        for claim in claims:
            key = claim.get('clause_id')
            if key in self.starts:refs.append(self.starts[key])
        for item in decision['task_state']['clause_updates']:
            refs.extend(item['evidence_refs'])
        refs.extend(decision['task_state']['goal_evidence_refs'])
        # One recent intermediate view, not an unconditional full-history replay.
        start_step = self.frames[self.starts[rep.active]][0]['capture_step']
        for ref in reversed(list(self.frames)):
            if ref.startswith('obs:') and start_step < self.frames[ref][0]['capture_step'] < self.snapshot['decision_step']:
                refs.append(ref)
                break
        images, by_path = [], {}
        for ref in dict.fromkeys(refs):
            # A view reference points into its original panorama. Share the
            # image with the parent observation under the existing image limit.
            evidence = rep.evidence.get(ref, {})
            capture = 'obs:%d' % evidence['step'] if 'view_id' in evidence else ref
            for asset in self.frames.get(capture, []):
                path = asset['path']
                if not Path(path).is_file():continue
                if path not in by_path:
                    if len(images) >= MAX_IMAGES:continue
                    image = dict(asset, evidence_ids=[], roles=[])
                    images.append(image);by_path[path] = image
                entry = by_path[path]
                if ref not in entry['evidence_ids']:entry['evidence_ids'].append(ref)
                roles = []
                if ref == self.current_ref:roles.append('current_observation')
                roles.extend('subtask_start:' + k for k, v in self.starts.items() if v == ref)
                if ref.startswith('stop_target:'):roles.append('intended_stop_location')
                entry['roles'] = list(dict.fromkeys(entry['roles'] + roles))
        visual_ids = {key for image in images for key in image['evidence_ids']}
        if self.current_ref not in visual_ids:
            raise OperationalError('Completion review has no current panorama; state not advanced')
        receipts = []
        # Read only measured execution fields, never scorer fields in snapshot/info.
        keys = ('action', 'target_node_id', 'position_before', 'position_after',
                'target_residual_m', 'low_level_steps', 'traveled_distance_m',
                'execution_status', 'execution_reason')
        for i in range(max(0, len(memory.history)-8), len(memory.history)):
            receipts.append(dict({k: memory.history[i][k] for k in keys if k in memory.history[i]}, id='exec:%d' % i))
        context = {'instruction': rep.instruction, 'clauses': rep.clauses,
            'retained_state': {'active_clause_id': rep.active, 'progress': rep.state, 'goal': rep.goal},
            'proposed_state': decision['task_state'], 'proposed_action': {k:decision[k] for k in ('action','node_id')},
            'claims': claims, 'execution_receipts': receipts,
            'provided_evidence_ids': sorted(visual_ids | {r['id'] for r in receipts}),
            'visual_evidence_ids': sorted(visual_ids),
            'images': [{k:v for k,v in image.items() if k != 'path'} for image in images]}
        return context, images

    def validate_response(self, response, context):
        if not isinstance(response, dict) or set(response) != {'assessments'} or not isinstance(response['assessments'], list):
            raise OperationalError('Invalid completion review schema')
        expected = {c['claim_id'] for c in context['claims']};seen = set()
        for item in response['assessments']:
            if not isinstance(item, dict) or set(item) != {'claim_id','verdict','evidence_refs','feedback'}:
                raise OperationalError('Invalid completion assessment')
            key, refs = item['claim_id'], item['evidence_refs']
            if not isinstance(key, str) or key not in expected or key in seen:
                raise OperationalError('Unknown or duplicate review claim')
            seen.add(key)
            if item['verdict'] not in ('accept','reject','uncertain'):
                raise OperationalError('Invalid completion verdict')
            if not isinstance(item['feedback'], str) or not item['feedback'].strip() or len(item['feedback']) > 1200:
                raise OperationalError('Invalid completion feedback')
            if not isinstance(refs, list) or any(not isinstance(v, str) or v not in context['provided_evidence_ids'] for v in refs):
                raise OperationalError('Review cites evidence not supplied')
            if item['verdict'] == 'accept' and not set(refs).intersection(context['visual_evidence_ids']):
                raise OperationalError('Review acceptance lacks supplied visual evidence')
        if seen != expected:
            raise OperationalError('Review omitted completion claims')

    def reject(self, step, reason, assessments=None, decision=None):
        self.feedback = {'step': step, 'accepted': False, 'reason': reason,
                         'retained_active_clause_id': self.rep.active, 'assessments': assessments or []}
        append(self.root/'completion_review_feedback.jsonl', self.feedback)
        if self.replans >= MAX_REPLANS_PER_DECISION:return self.exhausted(step, decision)
        self.replans += 1;self.stats['replans'] += 1
        write(self.root/'completion_review_stats.json', self.stats)
        return False

    def exhausted(self, step, decision):
        """Bounded episode-local recovery, without accepting proposed progress."""
        original = json.loads(json.dumps(decision))
        action, target = decision['action'], decision['node_id']
        if target not in self.snapshot.get('legal_' + action + '_ids', []):
            raise OperationalError('Illegal recovery action')
        if action == 'stop':
            current = self.snapshot['current_node_id']
            if current not in self.snapshot['legal_stop_ids']:
                raise OperationalError('No legal current-node budget termination')
            decision['node_id'] = current
            decision['termination_reason'] = 'completion_review_budget'
            self.stats['budget_terminations'] += 1
            resolution = 'terminate_current_without_completion_acceptance'
        elif action in ('move', 'inspect'):
            self.stats['budget_recovery_actions'] += 1
            resolution = 'execute_legal_action_without_progress_update'
        else:
            raise OperationalError('Unsupported recovery action')
        # Freeze all state, including previously accepted goal evidence. Do not
        # call rep.commit: even timestamps/evidence of prior assessments stay intact.
        decision['task_state'] = {
            'active_clause_id': self.rep.active, 'clause_updates': [],
            'goal_status': self.rep.goal['status'],
            'goal_evidence_refs': list(self.rep.goal['evidence_refs'])}
        decision['completion_review_resolution'] = resolution
        self.stats['budget_exhausted'] += 1
        self.feedback = {'step': step, 'accepted': False,
            'reason': 'Review budget exhausted; prior progress retained.',
            'retained_active_clause_id': self.rep.active, 'resolution': resolution,
            'assessments': (self.feedback or {}).get('assessments', [])}
        append(self.root/'completion_review_feedback.jsonl', self.feedback)
        append(self.root/'completion_reviews.jsonl', {
            'step': step, 'accepted': False, 'event': 'review_budget_exhausted',
            'proposal': original, 'dispatched_decision': decision, 'resolution': resolution})
        write(self.root/'completion_review_stats.json', self.stats)
        return True

    def commit(self, decision, step, memory):
        try:
            if hasattr(self.rep, 'canonical_update') and 'task_state' in decision:
                decision['task_state'] = self.rep.canonical_update(decision['task_state'])
            validate_proposal(self.rep, decision.get('task_state'))
        except (ValueError, TypeError, KeyError) as exc:
            self.stats['invalid_proposals'] += 1
            append(self.root/'completion_reviews.jsonl', {'step':step,'accepted':False,'error':str(exc),'proposal':decision})
            return self.reject(step, 'Invalid progress update: ' + str(exc), decision=decision)
        claims = self.claims(decision)
        if claims:
            if self.reviews >= MAX_REVIEWS_PER_DECISION:return self.exhausted(step, decision)
            context, images = self.build_context(decision, claims, memory)
            self.reviews += 1;self.stats['reviews'] += 1
            write(self.root/'completion_review_stats.json', self.stats)
            index = self.stats['reviews']
            write(self.root/'completion_review_contexts'/('%04d.json'%index),
                  {'context':context,'image_paths':[i['path'] for i in images]})
            content = [{'type':'input_text','text':json.dumps(context,default=encode)}]
            for i, asset in enumerate(images):
                content.append({'type':'input_text','text':'Image %d; evidence IDs: %s' % (i, ', '.join(asset['evidence_ids']))})
                content.append(image_content(asset['path']))
            start_request = self.planner.seq + 1
            try:
                verdict = self.planner.review_completion(step, [{'role':'user','content':content}],
                    REVIEW_PROMPT, REVIEW_SCHEMA, lambda value:self.validate_response(value,context))
            except OperationalError as exc:
                self.stats['errors'] += 1
                write(self.root/'completion_review_stats.json', self.stats)
                append(self.root/'completion_reviews.jsonl', {'step':step,'review_index':index,
                    'request_start':start_request,'request_end':self.planner.seq,
                    'accepted':False,'error':str(exc)})
                raise
            accepted = all(a['verdict'] == 'accept' for a in verdict['assessments'])
            result = 'accepted' if accepted else ('rejected' if any(a['verdict']=='reject' for a in verdict['assessments']) else 'uncertain')
            self.stats[result] += 1
            append(self.root/'completion_reviews.jsonl', {'step':step,'review_index':index,
                'request_start':start_request,'request_end':self.planner.seq,'proposal':decision,
                'accepted':accepted,'assessments':verdict['assessments']})
            write(self.root/'completion_review_stats.json', self.stats)
            if not accepted:
                return self.reject(step, 'Completion not established; retain state and choose a recovery action.', verdict['assessments'], decision=decision)
            self.feedback = None
        previous_active = self.rep.active
        if not self.rep.commit(decision['task_state'], step):
            raise OperationalError('Validated progress commit failed')
        # An activation starts at this observed frame, not at the commanded destination.
        if self.rep.active != previous_active:
            self.starts[self.rep.active] = self.current_ref
        return True
