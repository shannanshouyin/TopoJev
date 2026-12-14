"""Explicit full-skill prompt compilation; no retrieval, API or evaluation GT."""
import hashlib
import re
from pathlib import Path

FILES = ('transitions.md', 'selection.md', 'progress.md', 'endpoint-checks.md')

def bundle(root):
    root = Path(root)
    contents = {name: (root/'references'/name).read_text() for name in FILES}
    ids = [key for text in contents.values() for key in re.findall(r'Rule ID: `([^`]+)`', text)]
    if len(ids) != 18 or len(set(ids)) != 18:
        raise ValueError('Skill must contain all 18 distinct rules')
    header = """

NAVIGATION SKILL: vln-instruction-guidance (full-context evaluation).
All four rule sections are supplied below; no file-reading or recall action is needed.
Select guidance by the active instruction clause, observations and measured execution.
Apply a rule only when its condition holds and its required evidence is available;
otherwise apply none. Physical failure alone does not establish a semantic match.
Never infer a new landmark, route, direction or task completion from a rule.
A rule alone never authorizes STOP. Preserve the host action JSON schema, legal node
constraints and budgets. Do not output rule IDs or add a skill action.
"""
    prompt = header + '\n\n'.join(contents[name] for name in FILES)
    hashes = {('references/'+name): hashlib.sha256(contents[name].encode()).hexdigest() for name in FILES}
    hashes['SKILL.md'] = hashlib.sha256((root/'SKILL.md').read_bytes()).hexdigest()
    return prompt, {'name':'vln-instruction-guidance','mode':'full','rule_count':len(ids),
                    'rule_ids':ids,'files':hashes,'prompt_sha256':hashlib.sha256(prompt.encode()).hexdigest(),
                    'characters':len(prompt),'extra_API_requests':0,
                    'interpretation':'Prompt availability is recorded; it does not prove a rule caused an action.'}
