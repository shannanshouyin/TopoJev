"""Active visual sensing for the TopoJev structured instruction planner."""
import copy
import json
import math
import numpy as np
import torch
import torch.nn.functional as F
from gpt_vln.memory import Memory
from gpt_vln.backend import append_json, write_json, serializable
from vendor.graph_utils import heading_from_quaternion
from experience import FeaturePlanner
from planner import OperationalError, image_content
from .camera import HFOV, SCAN_STEP, TURN_ANGLES, check_frame, save_pair, restrict_predictor, wrap


def waypoint_inputs(frames, device):
    if len(frames) not in (1, 12):
        raise ValueError('Expected a single view or the one-time 12-frame sweep')
    inputs = {}
    for index, frame in enumerate(frames):
        check_frame(frame)
        suffix = '_%d' % (index * SCAN_STEP) if index else ''
        for key, size, method in [('rgb', 224, 'bilinear'), ('depth', 256, 'nearest')]:
            image = torch.as_tensor(frame[key], device=device).permute(2, 0, 1)[None].float()
            resized = F.interpolate(image, size=(size, size), mode=method,
                                    align_corners=False if method=='bilinear' else None)
            inputs[key + suffix] = resized.permute(0, 2, 3, 1).contiguous()
    return inputs


def observe(trainer, graph, memory, frames, predecessor, event):
    batch = waypoint_inputs(frames, trainer.device)
    predictor = trainer.waypoint_predictor
    positions, orientations = trainer.get_pos_ori()
    pos, ori = positions[0], orientations[0]
    heading = heading_from_quaternion(ori)
    metadata = None
    if getattr(trainer, 'view_cache', None) is not None:
        from .waypoints import adapt
        policy = getattr(trainer.policy.net, 'module', trainer.policy.net)
        predictor, metadata = adapt(batch, trainer.view_cache, frames, pos, heading, event,
                                    predictor, policy.depth_encoder)
    elif len(frames) == 1:
        predictor = restrict_predictor(predictor)
    wp = trainer.policy.net(mode='waypoint', waypoint_predictor=predictor,
                            observations=batch, in_train=False)
    angles, distances = wp['cand_angles'][0], wp['cand_distances'][0]
    indices = wp['cand_img_idxes'][0] if len(frames) == 12 else [0] * len(angles)
    if len(frames) == 1 and any(abs(wrap(math.degrees(a))) > HFOV / 2 for a in angles):
        raise RuntimeError('Waypoint outside current field of view')
    if metadata is not None:
        slots = metadata['observed_slots_ccw']
        if not slots or (len(frames) == 1 and not any(j in slots for j in (0,1,11))):
            angles, distances, indices = [], [], []
        metadata.update(candidate_angles_rad=angles, candidate_distances_m=distances)
        append_json(memory.root/'waypoint_observations.jsonl', metadata)
    node, candidates, points = graph.identify_node(pos, ori, angles, distances)
    # The graph only stores these features. Bind each candidate to a real capture.
    embeddings = wp['pano_rgb'][0][:len(frames)]
    graph.update_graph(predecessor, event+1, node, pos, embeddings.mean(0), candidates,
                       points, embeddings[list(indices)], None)
    if len(graph.bindings) != len(angles):
        raise RuntimeError('Waypoint association mismatch')
    directory = memory.root/'images'/('obs_%03d' % event)
    directory.mkdir(parents=True, exist_ok=True)
    far = trainer.config.TASK_CONFIG.SIMULATOR.DEPTH_SENSOR.MAX_DEPTH
    views = []
    for i, frame in enumerate(frames):
        bearing = wrap(i * SCAN_STEP)
        pair = save_pair(frame, directory, 'v%d' % i, far)
        views.append(dict(pair, view_id='obs%d_v%d' % (event, i), capture_node=node,
                          capture_position=pos, capture_step=event, relative_bearing_deg=bearing,
                          capture_heading_rad=(heading + math.radians(bearing)) % (2*math.pi),
                          horizontal_fov=HFOV))
    visited = memory.records.setdefault(node, {'node_id':node, 'evidence':[]})
    visited.update(kind='visited', position=pos, active_for_move=False)
    visited.setdefault('views', []).extend(views)
    for k, target in enumerate(graph.bindings):
        record = memory.records.setdefault(target, {'node_id':target, 'kind':'frontier',
                                                    'evidence':[], 'created_step':event})
        record['evidence'].append(dict(views[int(indices[k])], candidate_angle_rad=angles[k],
                                       candidate_distance_m=distances[k]))
    for key, record in memory.records.items():
        record['active_for_move'] = key in graph.ghost_pos
        if key in graph.ghost_mean_pos:
            record['position'] = graph.ghost_mean_pos[key]
    write_json(memory.root/'memory.json', memory.records)
    return node, pos, ori, views


def image_parts(views):
    parts = []
    for view in views:
        label = {k:view[k] for k in ('view_id','capture_node','capture_step',
                                    'relative_bearing_deg','capture_heading_rad')}
        parts.append({'type':'input_text', 'text':json.dumps(label, default=serializable)})
        parts.extend([image_content(view['path']), image_content(view['depth_image'])])
    return parts


class ActivePlanner(FeaturePlanner):
    def __init__(self, root, features):
        super().__init__('r2r', root, features)
        self.schema = copy.deepcopy(self.schema)
        self.schema['properties']['action']['enum'].append('turn')
        self.schema['properties']['turn_degrees'] = {'type':'integer', 'enum':[0, *TURN_ANGLES]}
        self.schema['required'].append('turn_degrees')
        self.instructions = self.instructions.replace('inspect, move, or stop', 'inspect, turn, move, or stop')
        self.instructions += """
ACTIVE RGB-D CAMERA: Each labeled view is a 640x480, 79 degree HFOV pair:
first RGB, then registered depth (brighter is nearer, dark gray is 10 m, black invalid).
Only the initial scan, when supplied, covers 360 degrees. Other observations are
one forward view. An unseen area may contain exits. Old frontiers may be behind you.
At intersections, in open spaces, when a turn or landmark is ambiguous, or when
no useful frontier is visible, use turn to look around before committing to a route.
For turn, use the current node_id and a nonzero angle from legal_turn_degrees.
Positive turns face left, negative right. This physically changes heading in place.
The new view adds frontier evidence. You can turn again within the supplied budget.
Check already seen headings to avoid redundant views. Looking is not forward motion.
For every other action set turn_degrees to 0. Inspect only retrieves recorded views.
View bearing is relative to the facing direction at that observation, capture_heading_rad
is the actual camera heading. Navigation depth and obstacle cues are approximate."""
        (root/'camera_prompt.txt').write_text(self.instructions)

    def validate_decision(self, decision):
        if not isinstance(decision,dict) or 'turn_degrees' not in decision:
            raise OperationalError('Missing turn_degrees')
        angle = decision['turn_degrees']
        turn = decision.get('action') == 'turn'
        if type(angle) is not int or angle not in (TURN_ANGLES if turn else (0,)):
            raise OperationalError('Invalid turn angle')
        base = dict(decision)
        del base['turn_degrees']
        if turn:
            if set(base) != {'action', 'node_id', 'task_state'} or not isinstance(base['node_id'], str):
                raise OperationalError('Invalid turn tool arguments')
            return
        super().validate_decision(base)


def choose(planner, memory, snapshot, views):
    step = snapshot['decision_step']
    state = planner.task_representation
    if hasattr(state, 'canonical_update'):
        state.observe(snapshot, memory.history, views)
    else:
        state.observe(snapshot, memory.history)
    legal = {key:snapshot['legal_'+key+'_ids'] for key in ('move','stop','inspect')}
    legal['turn'] = [snapshot['current_node_id']] if snapshot['legal_turn_degrees'] else []
    first = [{'type':'input_text','text':json.dumps(snapshot, default=serializable)},
             {'type':'input_text','text':''}] + image_parts(views)
    messages = [{'role':'user','content':first}]
    inspections = corrections = 0
    while True:
        context = state.context()
        first[1]['text'] = json.dumps({'task_representation':context})
        write_json(memory.root/('context_%03d_%d_%d.json' % (step, inspections, corrections)),
                   dict(snapshot=snapshot, task_representation=context, views=views))
        decision = planner.decide(step, messages)
        action, target = decision['action'], decision['node_id']
        messages.append({'role':'assistant','content':[{'type':'output_text','text':json.dumps(decision)}]})
        if target not in legal[action] or (action=='turn' and decision['turn_degrees'] not in snapshot['legal_turn_degrees']):
            if corrections:
                raise OperationalError('Repeated illegal action')
            corrections += 1
            messages.append({'role':'user','content':[{'type':'input_text','text':'Invalid. Legal targets: '+json.dumps(legal)}]})
            continue
        state.commit(decision['task_state'], step)
        append_json(memory.root/'decisions.jsonl', {'step':step, 'decision':decision})
        if action != 'inspect':
            return decision
        inspections += 1
        if inspections == 2:
            legal['inspect'] = []
        record = memory.records[target]
        stored = record['views'] if record['kind']=='visited' else record['evidence']
        historical = list({v['view_id']:v for v in stored}.values())[-4:]
        if historical:
            state.inspected(target, step)
        text = json.dumps({'inspected_node':target,'remaining_inspections':2-inspections})
        messages.append({'role':'user','content':[{'type':'input_text','text':text}]+image_parts(historical)})
