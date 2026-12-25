"""R2R-CE evaluation with one active RGB-D camera and V0 + structured skill + MV."""
import argparse
import fcntl
import json
import os
import random
import time
from pathlib import Path

import numpy as np
import torch
from habitat_baselines.common.tensorboard_utils import TensorboardWriter
from vln_harness import runner as native
from vln_harness import protocol
from gpt_vln.backend import write_json, append_json
from gpt_vln.memory import Memory
from common import PROJECT, sha, MODEL_ID
from graph import ValidatedGraphMap
from movement import recovery_for, filter_moves
from harness_config import load_config, freeze_protocol
from .environment import SingleRGBDEnv  # register with Habitat
from .camera import WIDTH, HEIGHT, HFOV, TURN_ANGLES, capture, wrap
from .navigation import ActivePlanner, observe, choose


def configure(args, root):
    cfg, checkpoint = protocol.build_config(args, root)
    cfg.defrost()
    cfg.ENV_NAME = 'SingleRGBDEnv'
    task = cfg.TASK_CONFIG
    sim = task.SIMULATOR
    sim.AGENT_0.SENSORS = ['RGB_SENSOR','DEPTH_SENSOR']
    cfg.SENSORS = list(sim.AGENT_0.SENSORS)
    for sensor in (sim.RGB_SENSOR, sim.DEPTH_SENSOR):
        sensor.WIDTH, sensor.HEIGHT, sensor.HFOV = WIDTH, HEIGHT, HFOV
        sensor.ORIENTATION = [0.,0.,0.]
    sim.DEPTH_SENSOR.POSITION = list(sim.RGB_SENSOR.POSITION)
    sim.DEPTH_SENSOR.NORMALIZE_DEPTH = True
    sim.DEPTH_SENSOR.MIN_DEPTH = 0.
    sim.DEPTH_SENSOR.MAX_DEPTH = 10.
    task.TASK.MEASUREMENTS = ['POSITION', 'STEPS_TAKEN', 'COLLISIONS']
    actions = task.TASK.POSSIBLE_ACTIONS
    if 'HIGHTOLOW' in actions:
        actions[actions.index('HIGHTOLOW')] = 'HIGHTOLOWEVAL'
    task.TASK.NDTW.SPLIT = task.TASK.SDTW.SPLIT = cfg.EVAL.SPLIT
    task.ENVIRONMENT.ITERATOR_OPTIONS.MAX_SCENE_REPEAT_STEPS = -1
    cfg.use_pbar = False
    cfg.freeze()
    return cfg, checkpoint


def route(graph, node, decision, tryout):
    target = decision['node_id']
    if decision['action'] == 'stop':
        front = target
        action = dict(act=0, stop_vp=target, stop_pos=graph.node_pos[target])
    else:
        _, front = graph.front_to_ghost_dist(target)
        action = dict(act=4, front_vp=front, front_pos=graph.node_pos[front],
                      ghost_vp=target, ghost_pos=graph.ghost_aug_pos[target].copy())
    path = graph.shortest_path[node][front][1:]
    return dict(action, cur_vp=node, back_path=[(vp,graph.node_pos[vp]) for vp in path], tryout=tryout)


class SingleViewTrainer(native.NavigationTrainer):
    def eval(self):
        # Base eval() would register 22 extra sensors. Enter native evaluation after that stage.
        self.world_size, self.local_rank = 1, 0
        self.traj = self.collect_val_traj()
        checkpoint = self.config.EVAL.CKPT_PATH_DIR
        with TensorboardWriter(self.config.TENSORBOARD_DIR, flush_secs=self.flush_secs) as writer:
            self._eval_checkpoint(checkpoint, writer, checkpoint_index=self.get_ckpt_id(checkpoint))

    def turn(self, degrees, initial=False):
        return self.envs.call_at(0, 'turn_camera', {'degrees':degrees, 'initial':initial})

    @torch.no_grad()
    def gpt_rollout(self):
        self.envs.resume_all()
        raw = self.envs.reset()[0]
        episode = self.envs.current_episodes()[0]
        episode_id = str(episode.episode_id)
        memory = Memory(self.output/'episodes'/episode_id)
        self.planner = ActivePlanner(memory.root, self.args.features)
        graph = ValidatedGraphMap(False, self.config.IL.loc_noise, self.config.MODEL.merge_ghost, 0)
        self.gmaps = [graph]
        failed = recovery_for(self.args.features)
        sim = self.config.TASK_CONFIG.SIMULATOR
        remaining = self.config.TASK_CONFIG.ENVIRONMENT.MAX_EPISODE_STEPS
        tryout = self.config.IL.tryout and not sim.HABITAT_SIM_V0.ALLOW_SLIDING
        event = step = 0
        predecessor = feedback = None
        frames = [capture(raw)]
        turns = []
        scanned = self.args.initial_scan
        if scanned:
            frames, receipt = self.turn(360, True)
            remaining = receipt['remaining_primitives']
        self.view_cache = None
        if self.args.wp_version == '2.0':
            from .waypoints import ViewCache
            self.view_cache = ViewCache()
        while step < self.max_len:
            node, pos, ori, views = observe(self, graph, memory, frames, predecessor, event)
            snapshot = memory.snapshot(graph, node, event, pos, ori,
                                       episode.instruction.instruction_text, feedback)
            filter_moves(failed, graph, np.asarray(pos), step, snapshot)
            headings = [0]
            for receipt in turns:
                headings.append(wrap(headings[-1]+receipt['degrees']))
            legal = [a for a in TURN_ANGLES if wrap(headings[-1]+a) not in headings
                     and abs(a)//sim.TURN_ANGLE < remaining]
            if len(turns) >= self.args.max_turns or scanned:
                legal = []
            snapshot.update(navigation_step=step, initial_scan=scanned, legal_turn_degrees=legal,
                            turns_at_this_stop=turns, turns_left=self.args.max_turns-len(turns) if legal else 0,
                            sensor={'width':WIDTH,'height':HEIGHT,'hfov':HFOV,'depth_max_m':10},
                            current_view_ids=[v['view_id'] for v in views])
            reason = 'gpt'
            if step == self.max_len - 1 or remaining <= 1:
                decision = dict(action='stop', node_id=node, turn_degrees=0)
                reason = 'navigation_budget'
            elif not graph.ghost_pos and not legal:
                decision = dict(action='stop', node_id=node, turn_degrees=0)
                reason = 'no_frontier'
            else:
                decision = choose(self.planner, memory, snapshot, views)
            event += 1
            if decision['action'] == 'turn':
                frames, receipt = self.turn(decision['turn_degrees'])
                remaining = receipt['remaining_primitives']
                turns.append(receipt)
                predecessor = None
                continue
            action = route(graph, node, decision, tryout)
            write_json(memory.root/('step_%02d.json'%step),
                       dict(snapshot=snapshot, decision=decision, reason=reason, action=action))
            raw, _, done, info = self.envs.step([{'action':action,'vis_info':None}])[0]
            feedback = self.envs.call_at(0,'get_feedback')
            remaining -= feedback['low_level_steps']
            predecessor = feedback['graph_predecessor']
            failed.record(feedback,step)
            target = decision['node_id']
            if (decision['action']=='move' and feedback['execution_status']=='reached'
                    and self.config.MODEL.consume_ghost):
                graph.delete_ghost(target)
                memory.records[target]['active_for_move'] = False
            feedback['termination_reason'] = reason if done else None
            memory.history.append(feedback)
            write_json(memory.root/'execution_history.json', memory.history)
            write_json(memory.root/'memory.json', memory.records)
            if done:
                self.score(episode_id, info, step, graph.ghost_cnt)
                write_json(memory.root/'status.json', dict(status='completed', termination_reason=reason,
                           high_level_actions=step+1, observation_events=event, turn_calls=event-step-1))
                self.envs.pause_at(0)
                return
            if self.view_cache is not None:
                self.view_cache.clear()
            frames, turns, scanned = [capture(raw)], [], False
            step += 1
        raise RuntimeError('Episode did not terminate within the native action budget')

    def score(self, episode_id, info, step, ghosts):
        # Same metrics as vln_harness.runner. Reference paths are accessed only after done.
        gt = np.asarray(self.gt_data[episode_id]['locations'], dtype=float)
        path = np.asarray(info['position']['position'])
        distances = np.asarray(info['position']['distance'])
        length = float(np.linalg.norm(path[1:]-path[:-1],axis=1).sum())
        success = float(distances[-1] <= 3)
        ndtw = float(np.exp(-native.fastdtw(path,gt,dist=native.NDTW.euclidean_distance)[0]/(len(gt)*3)))
        self.stat_eps[episode_id] = dict(steps_taken=info['steps_taken'],
            distance_to_goal=float(distances[-1]), success=success,
            oracle_success=float((distances<=3).any()), path_length=length,
            collisions=info['collisions']['count']/len(path),
            spl=success*float(distances[0])/max(float(distances[0]),length,1e-9),
            ndtw=ndtw, sdtw=ndtw*success, ghost_cnt=ghosts, high_level_step=step)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--gpu',type=int,default=0)
    parser.add_argument('--subset', default='configs/subsets/harnessvln_r2r_rand100_ids.json')
    parser.add_argument('--output', required=True)
    parser.add_argument('--no-initial-scan',dest='initial_scan',action='store_false')
    parser.add_argument('--skill-version', choices=['2.0', '2.1'], default='2.1')
    parser.add_argument('--mv-version', choices=['1.0','2.0'], default='1.0')
    parser.add_argument('--wp-version', choices=['1.0','2.0'], default='1.0')
    parser.add_argument('--max-turns',type=int,default=3, help='Turn tools per navigation decision')
    parser.add_argument('--check-only',action='store_true')
    args = parser.parse_args(argv)
    if args.max_turns < 0:
        parser.error('--max-turns must be nonnegative')
    args.benchmark, args.languages = 'r2r', None
    root = Path(args.output).resolve()
    root.mkdir(parents=True, exist_ok=True)
    args.subset = str(Path(args.subset).resolve())
    os.chdir(str(PROJECT))
    lock = (root/'worker.lock').open('a')
    fcntl.flock(lock, fcntl.LOCK_EX|fcntl.LOCK_NB)
    preset = 'skill21_movement.json' if args.skill_version == '2.1' else 'structured_skill_movement.json'
    args.features = load_config(PROJECT/'configs/harness_ablation'/preset,
                                movement_validation=True, mv_version=args.mv_version)
    cfg, checkpoint = configure(args, root)
    selected, selection = protocol.select_episodes(cfg, 'r2r', None)
    ids = protocol.validate_subset(args.subset,selected)
    subset = root/'requested_subset.json'
    requested = dict(benchmark='r2r', episodes=[dict(episode_id=i) for i in ids], selection=selection)
    if subset.exists() and json.loads(subset.read_text()) != requested:
        raise ValueError('Different subset in output directory')
    write_json(subset, requested)
    sources = {str(p.relative_to(PROJECT)):sha(p) for folder in ('single_rgbd','vln_harness','gpt_vln')
               for p in (PROJECT/folder).glob('*.py')}
    sources['vlnce_baselines/waypoint_pred/TRM_net.py'] = sha(PROJECT/'vlnce_baselines/waypoint_pred/TRM_net.py')
    extra = dict(mode='single_rgbd', wp_version=args.wp_version, model=MODEL_ID, initial_scan=args.initial_scan,
                 max_turns=args.max_turns, sources=sources, native_config=protocol.config_signature(cfg),
                 checkpoint=checkpoint, assets=protocol.artifact_hashes(cfg, checkpoint),
                 task_assets=protocol.validate_task_assets(cfg, selected, ids))
    freeze_protocol(root,'r2r',args.features,subset,extra)
    (root/'config.yaml').write_text(cfg.dump())
    print('PREFLIGHT_OK single_rgbd',len(ids),extra['model'],flush=True)
    if args.check_only:
        return
    done = {p.parent.name for p in root.glob('episodes/*/result.json')}
    pending = [i for i in ids if i not in done]
    if not pending:
        protocol.aggregate_results(root,ids)
        return
    if (root/'PAUSE').exists():
        raise RuntimeError('Run paused')
    for i in pending:
        folder = root/'episodes'/i
        if folder.exists() and any(folder.iterdir()):
            dst = root/'incomplete_attempts'/str(time.time_ns())/i
            dst.parent.mkdir(parents=True,exist_ok=True)
            folder.rename(dst)
    cfg.defrost()
    cfg.EVAL.EPISODE_ID, cfg.EVAL.EPISODE_COUNT = pending, len(pending)
    cfg.freeze()
    seed = cfg.TASK_CONFIG.SEED
    random.seed(seed)
    np.random.seed(seed)
    torch.manual_seed(seed)
    torch.set_num_threads(1)
    torch.cuda.set_device(args.gpu)
    native.prepare_clip(checkpoint)
    trainer = SingleViewTrainer(cfg,args)
    started = time.monotonic()
    try:
        trainer.eval()
    finally:
        if hasattr(trainer,'envs'):
            trainer.envs.close()
        summary = protocol.aggregate_results(root,ids)
        append_json(root/'sessions.jsonl',dict(wall_seconds=time.monotonic()-started,
                                               completed=summary['completed'],gpu=args.gpu))
    if not summary['complete']:
        raise RuntimeError('Incomplete evaluation')
    print('RUN_COMPLETE',summary['metrics'])


if __name__ == '__main__':
    main()
