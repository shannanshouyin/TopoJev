"""Training priors and episode execution facts have separate, read-only query scopes."""
import copy
import json
import math
import re
import sys
from pathlib import Path
from common import PROJECT, append, write
from planner import Planner, SCHEMA, OperationalError

GUIDANCE = ('Training priors are fallible, not observations or goal evidence. Use a rule only if its '
            'condition matches the current instruction AND visual/execution evidence. Do not infer '
            'stairs, routes, or a stop location from a training example. A retrieved rule never authorizes STOP.')
RECALL_SCHEMA = copy.deepcopy(SCHEMA)
RECALL_SCHEMA['properties']['action']['enum'].append('recall')
RECALL_SCHEMA['properties']['memory_request'] = {'anyOf': [{'type': 'null'}, {
    'type': 'object', 'additionalProperties': False,
    'properties': {'scope': {'type': 'string', 'enum': ['training_prior', 'episode_memory']},
                   'query': {'type': 'string'}, 'limit': {'type': 'integer'}},
    'required': ['scope', 'query', 'limit']}]}
RECALL_SCHEMA['required'].append('memory_request')


def valid_recall(decision):
    request = decision.get('memory_request')
    return (decision.get('node_id') == '' and isinstance(request, dict)
            and set(request) == {'scope', 'query', 'limit'}
            and request['scope'] in ('training_prior', 'episode_memory')
            and isinstance(request['query'], str) and 1 <= len(request['query'].strip()) <= 500
            and type(request['limit']) is int and 1 <= request['limit'] <= 3)


class ExperienceStore:
    def __init__(self, root, library=None):
        self.root, self.library = Path(root), library
        self.receipts, self.cache = [], {}
        self.stats = {'queries': 0, 'training_queries': 0, 'episode_queries': 0,
                      'cache_hits': 0, 'returned_characters': 0, 'database_searches': 0,
                      'automatic_triggers': 0, 'injected_contexts': 0, 'injected_rules': 0,
                      'injected_rule_characters': 0}

    def record(self, feedback, step):
        # Allowlist prevents accidental scoring GT entering episode memory.
        keys = ('action', 'target_node_id', 'target_position_snapshot', 'position_before', 'position_after',
                'target_residual_m', 'low_level_steps', 'traveled_distance_m', 'subtask_stop_declared',
                'graph_predecessor', 'execution_status', 'execution_reason')
        record = {key: feedback[key] for key in keys if key in feedback}
        record.update(id='execution_%03d' % step, step=step,
                      evidence_type='measured_execution', task_success='unknown')
        self.receipts.append(record)
        append(self.root / 'episode_execution_memory.jsonl', record)

    def query(self, request, step, max_chars=4200):
        scope, query, limit = request['scope'], request['query'].strip(), request['limit']
        key = (scope, query.lower(), limit, max_chars, len(self.receipts) if scope == 'episode_memory' else 0)
        hit = key in self.cache
        if not hit:
            if scope == 'training_prior':
                records = self.library.search(query, k=limit, max_chars=max_chars)
                self.stats['database_searches'] += 1
            else:
                words = set(re.findall(r'[a-z0-9_]+', query.lower()))
                scored = [(len(words & set(re.findall(r'[a-z0-9_]+', json.dumps(r).lower()))), i, r)
                          for i, r in enumerate(self.receipts)]
                records = [r for score, i, r in sorted(scored, key=lambda row: (row[0], row[1]), reverse=True) if score > 0][:limit]
            bounded, size = [], 0
            for record in records:
                cost = len(json.dumps(record))
                if size + cost <= max_chars:
                    bounded.append(record); size += cost
            self.cache[key] = bounded
        result = {'scope': scope, 'query': query, 'records': copy.deepcopy(self.cache[key]),
                  'guidance': GUIDANCE if scope == 'training_prior' else
                  'Measured execution facts from THIS episode only; no task success labels. A declared STOP is not proof of success.'}
        self.stats['queries'] += 1
        self.stats['training_queries' if scope == 'training_prior' else 'episode_queries'] += 1
        self.stats['cache_hits'] += int(hit)
        self.stats['returned_characters'] += len(json.dumps(result))
        append(self.root / 'experience_queries.jsonl', {'step': step, 'cache_hit': hit, 'result': result})
        write(self.root / 'experience_usage.json', self.stats)
        return result


class FeaturePlanner(Planner):
    def __init__(self, benchmark, output, config, library=None):
        super().__init__(benchmark, output)
        self.mode = config['experience_mode']
        if self.mode != 'off' and library is None:
            sys.path.insert(0, str(PROJECT))
            from gt_experience.retrieval import Library
            library = Library(Path(config['library_root']))
        self.experience = ExperienceStore(output, library)
        self.legacy_rules = None
        self.arrival_tolerance = config['arrival_tolerance_m']
        self._training_contexts = {}
        self.skill_manifest = None
        self.task_representation = None
        self.completion_review = None
        if config.get('completion_review', False) and config.get('skill_mode') != 'structured':
            raise ValueError('Completion review requires structured skill')
        if config.get('skill_mode', 'off') == 'full':
            if benchmark not in ('r2r', 'rxr') or self.mode != 'off':
                raise ValueError('Skill ablation requires VLN and GT experience off')
            from skill_guidance import bundle
            prompt, self.skill_manifest = bundle(Path(__file__).resolve().parent.parent/'skills/vln-instruction-guidance')
            self.instructions += prompt
            write(self.output/'skill_manifest.json', self.skill_manifest)
            (self.output/'skill_prompt.txt').write_text(prompt)
        if config.get('skill_mode', 'off') == 'structured':
            if benchmark not in ('r2r', 'rxr') or self.mode != 'off':
                raise ValueError('Structured skill requires VLN with GT retrieval off')
            from task_representation import TASK_SCHEMA
            if config.get('skill_version') == '2.1':
                from skill21 import TaskRepresentation, PROMPT, manifest
            else:
                from task_representation import TaskRepresentation, PROMPT, manifest
            self.task_representation = TaskRepresentation(self.output)
            self.schema = TASK_SCHEMA
            self.instructions += PROMPT
            self.skill_manifest = manifest()
            write(self.output/'skill_manifest.json', self.skill_manifest)
            (self.output/'skill_prompt.txt').write_text(PROMPT)
            if config.get('completion_review', False):
                from completion_review import CompletionReview, NAVIGATION_PROMPT, manifest as review_manifest
                self.completion_review = CompletionReview(self.task_representation, self)
                self.instructions += NAVIGATION_PROMPT
                write(self.output/'completion_review_manifest.json', review_manifest(self.skill_manifest['display_name']))
        if config['movement_validation']:
            self.instructions += ('\nMovement receipts report measured execution, not task success. '
                                  'A blocked/partial route was aborted; use the new observation to reconsider. '
                                  'Suppressed move IDs are temporarily illegal from this approach.')
            if config.get('mv_version') == '2.0':
                from movement_v2 import PROMPT as movement_prompt
                self.instructions += movement_prompt
        if self.mode == 'on_demand':
            self.schema = RECALL_SCHEMA
            self.instructions = self.instructions.replace('Return one JSON action: inspect, move, or stop, together with an existing node_id.', 'Return one JSON action. Physical actions require an existing node_id; recall uses an empty node_id.')
            self.instructions += ('\nOptional memory tool: action="recall", node_id="", '
                'memory_request={"scope":"training_prior" or "episode_memory","query":"specific keywords", "limit":1..3}. '
                'For move/stop/inspect, memory_request MUST be null. At most 2 recall calls per decision. '
                'training_prior contains fallible R2R/RxR TRAIN route rules; episode_memory contains only measured '
                'execution receipts from this episode, searchable by node ID, action, status or reason. '
                'No goal labels or semantic observations are stored there. Query only when useful. '
                'Returned rules exist in this decision context only. Never use a training route as an ObjectNav goal. '
                + GUIDANCE)
            if benchmark in ('r2r','rxr'):
                self.instructions += '\nThe training library is English. Formulate training_prior queries in English using relevant route conditions; follow the original full instruction in its own language.'

    def training_context(self, snapshot, step):
        """First decision and EACH failed move. No GPT round trip or episode trigger cap."""
        if self.mode != 'sparse':
            return None
        if step in self._training_contexts:
            return self._training_contexts[step]
        trigger = 'first_navigation_decision' if not self._training_contexts else None
        feedback = snapshot.get('last_feedback') or {}
        failure_basis = None
        if trigger is None:
            if feedback.get('action') == 'move':
                status = feedback.get('execution_status')
                if status in ('blocked', 'partial'):
                    failure_basis = 'validated_execution_' + status
                elif status is None:
                    # Keep experience independent from the movement-controller switch.
                    residual = feedback.get('target_residual_m')
                    if (isinstance(residual, (int, float)) and not isinstance(residual, bool)
                            and math.isfinite(residual) and residual > self.arrival_tolerance):
                        failure_basis = 'unchecked_controller_target_residual'
            elif feedback.get('action') == 'stop' and any(
                    leg.get('status') in ('blocked', 'partial') for leg in feedback.get('legs', [])):
                failure_basis = 'failed_return_to_stop_node'
            if failure_basis is not None:
                trigger = 'movement_failure'
        result = None
        if trigger is not None:
            # Preserve instruction-only lexical retrieval; repeated queries reuse local cache.
            result = self.experience.query({'scope': 'training_prior', 'query': snapshot['instruction'],
                                            'limit': 2}, step, max_chars=1200)
            result.update(trigger=trigger, failure_basis=failure_basis)
            rule_ids = [record['id'] for record in result['records']]
            characters = sum(len(json.dumps(record)) for record in result['records'])
            stats = self.experience.stats
            stats['automatic_triggers'] += 1
            stats['injected_contexts'] += int(bool(rule_ids))
            stats['injected_rules'] += len(rule_ids)
            stats['injected_rule_characters'] += characters
            append(self.output / 'experience_injections.jsonl', {
                'step': step, 'trigger': trigger, 'failure_basis': failure_basis,
                'rule_ids': rule_ids, 'rule_characters': characters,
                'rules_available': bool(rule_ids), 'extra_GPT_requests': 0})
            write(self.output / 'experience_usage.json', stats)
        self._training_contexts[step] = result
        return result

    def validate_decision(self, decision):
        if self.task_representation is not None:
            if not isinstance(decision, dict) or set(decision) != {'action', 'node_id', 'task_state'}:
                raise OperationalError('Invalid task-state action schema')
            return Planner.validate_decision(self, {key: decision[key] for key in ('action', 'node_id')})
        if self.mode != 'on_demand':
            return super().validate_decision(decision)
        if not isinstance(decision, dict) or set(decision) != {'action', 'node_id', 'memory_request'}:
            raise OperationalError('Invalid memory action schema')
        if decision['action'] == 'recall':
            if not valid_recall(decision):
                raise OperationalError('Invalid recall arguments')
        elif decision['memory_request'] is not None:
            raise OperationalError('Physical actions must not contain memory requests')
        else:
            super().validate_decision({key: decision[key] for key in ('action', 'node_id')})

    def decide(self, step, messages):
        if self.mode == 'legacy':
            from gt_experience.retrieval import GUIDANCE as legacy_guidance
            if self.legacy_rules is None:
                snapshot = json.loads(messages[0]['content'][0]['text'])
                self.legacy_rules = self.experience.library.search(snapshot['instruction'], k=3, max_chars=4200)
                write(self.output / 'retrieved_experience.json', self.legacy_rules)
            messages = copy.deepcopy(messages)
            messages[0]['content'].append({'type': 'input_text', 'text': legacy_guidance + '\n' + json.dumps(self.legacy_rules)})
        return super().decide(step, messages)

    def close(self):
        if self.experience.library is not None and hasattr(self.experience.library, 'db'):
            self.experience.library.db.close()
        self.session.close()
