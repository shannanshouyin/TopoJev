"""Skill 2.1 extends the 2.0 instruction state with capture-scoped visual evidence."""
import copy
import hashlib
import re
from pathlib import Path

import task_representation as base


PROMPT = base.PROMPT + """
VISUAL EVIDENCE IDS:
Copy IDs from task_representation.evidence_catalog. obs:S means the entire
observation at decision_step S. obs:S:vN means view N captured in that
observation. Use the exact IDs in its view_refs list. For example, frame
obs0_v3 or tile v3 from observation 0 has ID obs:0:v3.
A turn creates a new observation even at the same node. Use the
original capture step for historical views. exec:I identifies a past movement
receipt. Use inspect:S:node only after that inspection has returned images and
the ID appears in the catalog. An inspection request is not itself evidence.
"""


def manifest():
    result = base.manifest()
    result.update(display_name='skill2.1', version='2.1',
                  prompt_sha256=hashlib.sha256(PROMPT.encode()).hexdigest(),
                  evidence_sha256=hashlib.sha256(Path(__file__).read_bytes()).hexdigest())
    return result


class TaskRepresentation(base.TaskRepresentation):
    def __init__(self, output):
        super().__init__(output)
        self.view_aliases = {}
        self.current_labels = {}

    def observe(self, snapshot, history, views=()):
        step, node = snapshot['decision_step'], snapshot['current_node_id']
        labels, aliases, entries = {}, {}, {}
        for view in views:
            # Only the captured frames passed by the observation adapter are eligible.
            label = view['view_id']
            match = re.fullmatch(r'v([0-9]|1[01])', label)
            if match:
                short = label
                labels[short] = 'obs:%d:%s' % (step, short)
            else:
                match = re.fullmatch(r'obs%d_(v(?:[0-9]|1[01]))' % step, label)
                if not match:
                    raise ValueError('Invalid capture label: ' + label)
                short = match.group(1)
                aliases[label] = 'obs:%d:%s' % (step, short)
            ref = 'obs:%d:%s' % (step, short)
            if view['capture_step'] != step or view['capture_node'] != node or ref in entries:
                raise ValueError('Mismatched or duplicate view: ' + ref)
            entries[ref] = dict(source='observation', step=step, node_id=node, view_id=short)
        super().observe(snapshot, history)
        self.current_labels = labels
        self.view_aliases.update(aliases)
        self.evidence.update(entries)

    def context(self):
        # List view IDs once under their capture instead of repeating pose metadata.
        context = super().context()
        catalog = {}
        for ref, item in self.evidence.items():
            if 'view_id' in item:
                parent = catalog['obs:%d' % item['step']]
                parent.setdefault('view_refs', []).append(ref)
            else:
                catalog[ref] = dict(item)
        context['evidence_catalog'] = catalog
        return context

    def inspected(self, node, step):
        # An unqualified panorama tile becomes ambiguous after inspecting another image.
        self.current_labels.clear()
        super().inspected(node, step)

    def canonical_update(self, update):
        """Map only actual view labels. Leave all other checks to the 2.0 validator."""
        if not isinstance(update, dict):
            return update
        normalized = copy.deepcopy(update)
        def convert(obj, key):
            if isinstance(obj, dict) and isinstance(obj.get(key), list):
                obj[key] = [self.current_labels.get(ref, self.view_aliases.get(ref, ref))
                            if isinstance(ref, str) else ref for ref in obj[key]]
        convert(normalized, 'goal_evidence_refs')
        if isinstance(normalized.get('clause_updates'), list):
            for item in normalized['clause_updates']:
                convert(item, 'evidence_refs')
        return normalized

    def commit(self, update, step):
        return super().commit(self.canonical_update(update), step)
