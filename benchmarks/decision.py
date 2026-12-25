"""Shared navigation decision loop with bounded visual inspection."""
import json

import numpy as np

from common import append, write
from planner import OperationalError, image_content


def _text(value):
    return {'type': 'input_text', 'text': json.dumps(value, default=lambda v: np.asarray(v).tolist())}


def choose(planner, memory, snapshot, panorama, step):
    paths = [str(panorama)]
    content = [_text(snapshot), image_content(panorama)]
    messages = [{'role': 'user', 'content': content}]
    inspections = corrections = 0
    representation = getattr(planner, 'task_representation', None)
    if representation is not None:
        if hasattr(representation, 'canonical_update'):
            record = memory.records[snapshot['current_node_id']]
            if str(record['panorama']) != str(panorama):
                raise ValueError('Panorama does not match current capture')
            representation.observe(snapshot, memory.history, record['views'])
        else:
            representation.observe(snapshot, memory.history)
        content.append({})

    while True:
        task_context = None
        if representation is not None:
            task_context = representation.context()
            content[-1] = _text({'task_representation': task_context})
        name = 'context_%03d_%d_%d.json' % (step, inspections, corrections)
        write(memory.root / name, {'snapshot': snapshot, 'image_paths': paths,
                                   'inspect_count': inspections, 'task_representation': task_context})
        decision = planner.decide(step, messages)
        action, target = decision['action'], decision['node_id']
        legal = {'move': snapshot['legal_move_ids'], 'stop': snapshot['legal_stop_ids'],
                 'inspect': snapshot['legal_inspect_ids'] if inspections < 2 else []}
        messages.append({'role': 'assistant', 'content': [{'type': 'output_text', 'text': json.dumps(decision)}]})
        if target not in legal.get(action, []):
            if corrections >= 1:
                raise OperationalError('Repeated illegal action target')
            corrections += 1
            messages.append({'role': 'user', 'content': [
                {'type': 'input_text', 'text': 'Invalid action. Choose a legal target: ' + json.dumps(legal)}]})
            continue

        if representation is not None:
            representation.commit(decision.get('task_state'), step)
        append(memory.root / 'decisions.jsonl', {'step': step, 'decision': decision})
        if action != 'inspect':
            return decision

        inspections += 1
        record, images = memory.inspect(target)
        paths.extend(images)
        if representation is not None and images:
            representation.inspected(target, step)
        result = _text({'inspected_node': record, 'remaining_inspections': 2 - inspections})
        messages.append({'role': 'user', 'content': [result] + [image_content(p) for p in images]})
