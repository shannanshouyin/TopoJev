"""Explicit problem/evidence-gated retrieval for the curated v2 library.
No inference of navigation progress from instruction words. No API calls.
The caller must ground its assertions; this checks their structure/references,
not whether a visual assertion is true. Do not synthesize evidence to force a hit.
"""
import hashlib
import json
import re
from pathlib import Path

VISIBLE = ('id', 'problem_type', 'condition', 'action', 'caveat', 'authorizes_stop')


class DecisionLibrary:
    def __init__(self, root):
        root = Path(root)
        manifest = json.loads((root / 'manifest.json').read_text())
        if (manifest.get('schema_version'), manifest.get('status'), manifest.get('source_split')) != (2, 'frozen_curated', 'train'):
            raise ValueError('Expected frozen curated TRAIN library v2')
        path = root / 'experiences.json'
        if hashlib.sha256(path.read_bytes()).hexdigest() != manifest['files']['experiences.json']:
            raise ValueError('Library content changed')
        rules = json.loads(path.read_text())['rules']
        self.rules = {r['problem_type']: r for r in rules}
        if len(self.rules) != len(rules):
            raise ValueError('Ambiguous problem types')

    def retrieve(self, request, evidence_catalog, max_chars=1400):
        """Return 0 or 1 rule, plus an explicit rejection reason.

        request: benchmark, trigger, problem_type, stage, instruction,
          current_clause (exact substring), clause_start (character offset),
          condition_quote (exact substring of current_clause), condition_confirmed,
          active_clause_confirmed, evidence_refs {required_fact: catalog_key}.
        evidence_catalog supplied by the caller, NOT the model request:
          key -> {source: instruction|observation|execution_history, text: ...}.
        Text for source=instruction must be an exact substring of instruction.
        The caller must validate semantic claims and select the actual active clause.
        """
        def reject(reason):
            return {'records': [], 'reason': reason}
        if request.get('benchmark') not in ('r2r', 'rxr'):
            return reject('unsupported_benchmark')
        if request.get('trigger') != 'semantic_uncertainty':
            return reject('not_semantic_uncertainty')
        rule = self.rules.get(request.get('problem_type'))
        if rule is None:
            return reject('unsupported_problem')
        if request.get('stage') != rule['stage']:
            return reject('stage_mismatch')
        if request.get('active_clause_confirmed') is not True or request.get('condition_confirmed') is not True:
            return reject('applicability_unconfirmed')
        instruction = request.get('instruction', '')
        clause = request.get('current_clause', '')
        start = request.get('clause_start')
        if (not isinstance(clause, str) or not clause.strip() or not isinstance(instruction, str)
                or type(start) is not int or start < 0 or instruction[start:start + len(clause)] != clause):
            return reject('clause_not_grounded')
        quote = request.get('condition_quote')
        if not isinstance(quote, str) or not quote.strip() or quote not in clause:
            return reject('condition_not_grounded')
        if not all(re.search(p, clause, re.I) for p in rule['instruction_patterns']):
            return reject('instruction_pattern_mismatch')
        refs = request.get('evidence_refs') or {}
        if not isinstance(refs, dict) or not isinstance(evidence_catalog, dict):
            return reject('invalid_evidence')
        for requirement in rule['required_evidence']:
            key = refs.get(requirement['fact'])
            if not isinstance(key, str):
                return reject('missing_evidence:' + requirement['fact'])
            evidence = evidence_catalog.get(key)
            if not isinstance(evidence, dict) or evidence.get('source') != requirement['source']:
                return reject('invalid_evidence_source:' + requirement['fact'])
            text = evidence.get('text')
            if not isinstance(text, str) or not text.strip():
                return reject('empty_evidence:' + requirement['fact'])
            if requirement['source'] == 'instruction' and text not in instruction:
                return reject('instruction_evidence_not_grounded')
        visible = {k: rule[k] for k in VISIBLE}
        if len(json.dumps(visible)) > max_chars:
            return reject('context_budget')
        return {'records': [visible], 'reason': 'applicable', 'evidence_refs': refs,
                'guidance': 'A fallible instruction-interpretation prior, not current observations. Use only if its condition actually holds. No rule authorizes STOP or a new landmark.'}
