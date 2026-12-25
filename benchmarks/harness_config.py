"""Opt-in feature configuration; prevent mixed-protocol resume before GPU/API work."""
import json
import math
from pathlib import Path
from common import PROJECT, sha, write, MODEL_ID
from evaluation import CONFIG as EVALUATION_CONFIG

DEFAULTS = {'movement_validation': False,
            'arrival_tolerance_m': .35, 'minimum_progress_m': .03, 'stall_steps': 3, 'skill_mode': 'off'}


def load_config(path=None, movement_validation=None, mv_version=None):
    supplied = json.loads(Path(path).read_text()) if path else {}
    if not isinstance(supplied, dict) or set(supplied) - set(DEFAULTS) - {'skill_version','mv_version'}:
        raise ValueError('Unknown harness configuration keys')
    config = dict(DEFAULTS, **supplied)
    if movement_validation is not None:config['movement_validation']=movement_validation
    if mv_version is not None:
        config['mv_version'] = mv_version
    if 'mv_version' in config:
        if not config['movement_validation'] or config['mv_version'] not in ('1.0','2.0'):
            raise ValueError('mv_version requires movement validation and version 1.0 or 2.0')
    if 'skill_version' in config:
        if config['skill_mode'] != 'structured' or config['skill_version'] not in ('2.0', '2.1'):
            raise ValueError('skill_version requires structured mode and version 2.0 or 2.1')
    if type(config['movement_validation']) is not bool:
        raise ValueError('movement_validation must be a boolean')
    if config['skill_mode'] not in ('off', 'full', 'structured'):
        raise ValueError('Invalid skill mode')
    for key in ('arrival_tolerance_m', 'minimum_progress_m'):
        if type(config[key]) not in (float, int) or not math.isfinite(config[key]) or not 0 < config[key] <= 1:
            raise ValueError('Invalid movement threshold: ' + key)
    if type(config['stall_steps']) is not int or not 1 <= config['stall_steps'] <= 20:
        raise ValueError('Invalid stall_steps')
    return config


def freeze_protocol(root, benchmark, config, subset_path, extra=None):
    if config.get('mv_version') == '2.0' and benchmark not in ('r2r', 'rxr'):
        raise ValueError('MV2 requires the VLN primitive adapter')
    source = Path(__file__).resolve().parent
    sources = {str(path.relative_to(source)): sha(path) for path in sorted(source.rglob('*.py'))}
    sources['project/gpt_vln/planner.py'] = sha(PROJECT / 'gpt_vln/planner.py')
    protocol = {'model': MODEL_ID, 'revision': 'topojev-navigation-v2', 'benchmark': benchmark,
                'config': config, 'subset_sha256': sha(subset_path), 'sources': sources,
                'evaluation': EVALUATION_CONFIG}
    if config.get('skill_mode', 'off') != 'off':
        if benchmark not in ('r2r', 'rxr'):
            raise ValueError('Instruction skill supports R2R/RxR only')
        if config['skill_mode'] == 'structured':
            if config.get('skill_version') == '2.1':
                from skill21 import manifest
            else:
                from task_representation import manifest
            protocol['skill'] = manifest()
        else:
            from skill_guidance import bundle
            _, protocol['skill'] = bundle(source.parent/'skills/vln-instruction-guidance')
    if extra is not None:
        protocol['task_protocol'] = extra
    path = Path(root) / 'harness_protocol.json'
    if path.exists():
        if json.loads(path.read_text()) != protocol:
            raise ValueError('Harness protocol changed; choose a fresh BENCHMARK_RUN_ROOT')
    else:
        if any(Path(root).glob('episodes/*/*')) or (Path(root) / 'summary.json').exists():
            raise ValueError('Historical run has no matching harness manifest; use a fresh BENCHMARK_RUN_ROOT')
        write(path, protocol)
    return protocol
