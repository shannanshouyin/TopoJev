"""Reproduce TopoJev's single-camera and panoramic R2R-CE runs on the same 100 IDs."""
import argparse
import os
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
SUBSET = 'configs/subsets/harnessvln_r2r_rand100_ids.json'
# Skill, movement validation, single-camera waypoint adapter
SINGLE = {
    'H': ('2.0', '1.0', '1.0'),
    'A': ('2.1', '1.0', '1.0'),
    'B': ('2.1', '2.0', '1.0'),
    'C': ('2.1', '1.0', '2.0'),
    'D': ('2.1', '2.0', '2.0'),
}
PANORAMA = {
    '2.0': 'configs/harness_ablation/structured_skill_movement.json',
    '2.1': 'configs/harness_ablation/skill21_movement.json',
}


def command(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--gpu', type=int, default=0)
    parser.add_argument('--output', type=Path, help='default: work/r2r100_<mode>_<preset>')
    parser.add_argument('--run', action='store_true', help='start paid evaluation (default: preflight only)')
    modes = parser.add_subparsers(dest='mode', required=True)
    single = modes.add_parser('single', help='one RGB-D camera, opening scan and active turns')
    single.add_argument('group', choices=SINGLE)
    pano = modes.add_parser('panorama', help='native panorama waypoint predictor')
    pano.add_argument('--skill', choices=PANORAMA, required=True)
    pano.add_argument('--mv', choices=['1.0', '2.0'], required=True)
    args = parser.parse_args(argv)

    if args.mode == 'single':
        skill, mv, wp = SINGLE[args.group]
        tag = 'single_' + args.group.lower()
        cmd = ['bash', 'scripts/run_single_rgbd.sh', '--skill-version', skill,
               '--mv-version', mv, '--wp-version', wp, '--max-turns', '3']
    else:
        tag = 'panorama_skill{}_mv{}'.format(args.skill, args.mv)
        cmd = ['bash', 'scripts/run_vln_features.sh', '--benchmark', 'r2r',
               '--harness-config', PANORAMA[args.skill], '--mv-version', args.mv,
               '--movement-validation', 'on', '--experience-mode', 'off', '--completion-review', 'off']
    output = args.output.resolve() if args.output else ROOT / 'work' / ('r2r100_' + tag)
    cmd.extend(['--gpu', str(args.gpu), '--subset', SUBSET, '--output', str(output)])
    if not args.run:
        cmd.append('--check-only')
    return cmd


if __name__ == '__main__':
    cmd = command()
    os.umask(0o077)
    os.chdir(str(ROOT))
    os.environ['TOPOCOMPASS_PROJECT_ROOT'] = str(ROOT)
    os.environ['VLN_PYTHON'] = sys.executable
    print(' '.join(cmd), flush=True)
    os.execvp(cmd[0], cmd)
