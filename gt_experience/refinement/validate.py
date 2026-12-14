"""Offline provenance, applicability and negative-control checks; no API/simulator."""
import copy
import hashlib
import json
from pathlib import Path
from retrieval import DecisionLibrary

ROOT = Path(__file__).parent
EXAMPLES = {
'cross_before_turn': 'Exit the room, then turn left.',
'ordinal_reference': 'Take the first door after the landing.',
'intermediate_landmark': 'Walk past the cabinet, then enter the hall.',
'endpoint_relation': 'Stop between the two chairs.',
'heading_after_reorientation': 'Turn around, then take the door on the right.',
'stair_landing_transition': 'At the bottom of the stairs, turn left.',
'stair_flight_count': 'Descend the first flight.',
'stairs_as_landmark': 'Walk past the stairs.',
'relative_side_not_turn': 'Use the hallway to the right of the table.',
'conjunctive_landmarks': 'Enter the room with a table and two windows.',
'between_passage': 'Walk between the two chairs.',
'approach_not_traverse': 'Go towards the doorway.',
'distance_scope': 'After the doorway walk a little way.',
'onward_not_return': 'Continue through the next doorway.',
'entry_not_visibility': 'Enter the room.',
'endpoint_orientation': 'Stop at the doorway facing the window.',
'separate_turn_events': 'Turn left, then walk ahead before the second left.',
'pass_before_turn': 'Walk past the table, then turn right.'}


def validate():
    lib = DecisionLibrary(ROOT / 'library')
    checks = []
    def check(name, condition):
        assert condition, name
        checks.append(name)
    for kind, rule in lib.rules.items():
        clause = EXAMPLES[kind]
        refs, catalog = {}, {}
        for requirement in rule['required_evidence']:
            key = 'fixture_' + requirement['fact']
            refs[requirement['fact']] = key
            catalog[key] = {'source': requirement['source'],
                            'text': clause if requirement['source'] == 'instruction' else 'Synthetic evidence fixture; not a real observation.'}
        request = {'benchmark': 'r2r', 'trigger': 'semantic_uncertainty', 'problem_type': kind,
                   'stage': rule['stage'], 'instruction': clause, 'current_clause': clause,
                   'clause_start': 0, 'condition_quote': clause, 'active_clause_confirmed': True,
                   'condition_confirmed': True, 'evidence_refs': refs}
        result = lib.retrieve(request, catalog)
        check(kind + ':supported_contract', len(result['records']) == 1)
        visible = result['records'][0]
        check(kind + ':no_provenance_or_stop_permission', not visible['authorizes_stop'] and 'source_rules' not in visible)
        for label, changes in [('physical_only', {'trigger': 'physical_failure_only'}),
                               ('wrong_stage', {'stage': 'unknown'}),
                               ('unconfirmed', {'condition_confirmed': False}),
                               ('fabricated_clause', {'current_clause': 'This phrase was invented.'}),
                               ('wrong_offset', {'clause_start': -1}),
                               ('ungrounded_condition', {'condition_quote': 'zebra painting'}),
                               ('missing_evidence', {'evidence_refs': {}}),
                               ('objectnav', {'benchmark': 'ovon'})]:
            bad = dict(request, **changes)
            check(kind + ':' + label, not lib.retrieve(bad, catalog)['records'])
        bad_catalog = copy.deepcopy(catalog)
        for entry in bad_catalog.values():entry['source'] = 'scoring_GT'
        check(kind + ':no_scoring_evidence', not lib.retrieve(request, bad_catalog)['records'])
        check(kind + ':bounded_payload', not lib.retrieve(request, catalog, max_chars=1)['records'])
    check('unknown_problem_empty', not lib.retrieve({'benchmark': 'r2r', 'trigger': 'semantic_uncertainty', 'problem_type': 'collision_recovery'}, {})['records'])
    # Scene-specific details seen in old retrievals must never enter visible rules.
    texts = json.dumps([{k:r[k] for k in ('condition','action','caveat')} for r in lib.rules.values()]).lower()
    for name in ['zebra', 'green-glass', 'french doors', 'shower', 'sofa', 'sink', 'mirror', 'parking', 'wine fridge']:
        check('removed_specific_detail:' + name, name not in texts)
    manifest=json.loads((ROOT/'library/manifest.json').read_text())
    for name, expected in manifest['files'].items():
        check('hash:'+name, hashlib.sha256((ROOT/'library'/name).read_bytes()).hexdigest()==expected)
    result={'passed_assertions':len(checks), 'checks':checks,'API_requests':0,'navigation_runs':0,
            'limits':'Tests verify gates and packaging, not semantic truth of caller evidence or navigation improvement. Positive examples use synthetic evidence.'}
    (ROOT/'validation.json').write_text(json.dumps(result,indent=2)+'\n')
    print(json.dumps({k:v for k,v in result.items() if k!='checks'}))

if __name__=='__main__':validate()
