"""Build a curated abstraction of existing TRAIN rules, without API or test input.
Run this file directly; Python 3.7+, standard library only.
"""
import argparse
import collections
import hashlib
import json
from pathlib import Path


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def write(path, data):
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + '\n')


def build(source, output, specs_path=None):
    specs_path = specs_path or Path(__file__).with_name('rule_specs.json')
    specs = json.loads(specs_path.read_text())
    manifest = json.loads((source / 'manifest.json').read_text())
    corpus_path = source / 'experiences.jsonl'
    assert manifest['source_split'] == 'train' and manifest['language'] == 'English'
    assert manifest['status'] == 'frozen'
    assert digest(corpus_path) == manifest['experiences_sha256'], 'Source hash mismatch'
    corpus = [json.loads(line) for line in corpus_path.read_text().splitlines()]
    by_id = {r['id']: r for r in corpus}
    assert len(by_id) == len(corpus) == manifest['unique_rules']
    assert len({r['id'] for r in specs}) == len(specs)
    assert len({r['problem_type'] for r in specs}) == len(specs)
    output.mkdir(parents=True, exist_ok=False)
    rules, provenance = [], []
    used = set()
    for spec in specs:
        anchors = [by_id[key] for key in spec['source_rule_ids']]
        assert anchors and all(a['evidence'] for a in anchors)
        used.update(a['id'] for a in anchors)
        rule = {k: v for k, v in spec.items() if k != 'source_rule_ids'}
        rule.update(schema_version=2, knowledge_type='instruction_interpretation_prior',
                    scope=['r2r', 'rxr'], authorizes_stop=False,
                    excluded_triggers=['physical_failure_only'],
                    required_conditions=['active_clause_confirmed', 'rule_condition_matches_current_clause'])
        rules.append(rule)
        provenance.append({'rule_id': rule['id'], 'derivation': 'Assistant-curated semantic abstraction of inspected TRAIN rules; not an observed recovery policy.',
                           'source_rule_ids': spec['source_rule_ids'], 'source_rules': anchors,
                           'candidate_frequency_is_not_validation': True})
    write(output / 'experiences.json', {'schema_version': 2, 'language': 'English', 'rules': rules})
    (output / 'experiences.jsonl').write_text(''.join(json.dumps(r, ensure_ascii=False) + '\n' for r in rules))
    write(output / 'provenance.json', provenance)
    covered_sources = {e['source_id'] for key in used for e in by_id[key]['evidence']}
    audit = {'source_rules_scanned': len(corpus), 'source_theme_counts': dict(collections.Counter(r['theme'] for r in corpus)),
             'curated_rules': len(rules), 'inspected_anchor_rules_used': len(used), 'anchor_source_instructions': len(covered_sources),
             'source_rules_not_used_as_anchors': len(corpus) - len(used),
             'coverage_note': 'All source records were structurally scanned; semantic abstraction uses the listed inspected anchors. This is a selective rule library, not a claim of complete semantic compression of every source rule.',
             'excluded_content': ['scene-specific objects/colors/routes', 'unconditional left/right instructions', 'unconditional STOP', 'GT success labels for retrieval', 'invented collision recovery'],
             'semantic_review': 'The agent inspected representative source text and authored general abstractions; regex/keyword matches were not accepted as proof of support.',
             'no_api_requests': True, 'no_navigation_runs': True, 'no_eval_inputs_in_build': True}
    write(output / 'distillation_audit.json', audit)
    frozen = {'schema_version': 2, 'status': 'frozen_curated', 'language': 'English', 'source_split': 'train',
              'source_experiences_sha256': digest(corpus_path), 'source_manifest_sha256': digest(source / 'manifest.json'),
              'specs_sha256': digest(specs_path), 'build_script_sha256': digest(Path(__file__)),
              'rule_count': len(rules), 'source_rule_count': len(corpus),
              'method': 'Selective assistant-curated abstraction + deterministic provenance export; no external GPT API batch.',
              'files': {p.name: digest(p) for p in sorted(output.iterdir()) if p.is_file()},
              'limits': ['Not a claim of navigation improvement.', 'No exhaustive semantic review of all 54271 source rules.',
                         'Applicability evidence must come from the current instruction, observation and execution history.',
                         'Separate schema; do not load with the legacy Library or inject all rules into prompts.',
                         'Not validated for ObjectNav; no ObjectNav stop rules.']}
    write(output / 'manifest.json', frozen)
    return audit


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--source', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    print(json.dumps(build(args.source, args.output), ensure_ascii=False))
