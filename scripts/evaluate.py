"""Launch a TopoJev evaluation. Without --run, only validate local resources."""
import argparse
import os
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
# dataset, harness preset, MV version. None means disabled.
PRESETS = {
    'base': ('r2r', 'off', None),
    'routeskills': ('r2r', 'structured_skill_only', None),
    'mv': ('r2r', 'movement_only', '1.0'),
    'panorama': ('r2r', 'skill21_movement', '1.0'),
    'panorama-v20': ('r2r', 'structured_skill_movement', '1.0'),
    'single': ('r2r', None, '2.0'),
    'rxr-base': ('rxr', 'off', None),
    'rxr-tryout': ('rxr', 'skill21_movement', '1.0'),
}
SUBSETS = {
    'r2r': 'configs/subsets/harnessvln_r2r_rand100_ids.json',
    'rxr': 'configs/subsets/rxr_en_us_100_ids.json',
}


def command(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('preset', choices=PRESETS)
    parser.add_argument('--gpu', type=int, default=0)
    selection = parser.add_mutually_exclusive_group()
    selection.add_argument('--full', action='store_true', help='all validation episodes in the selected split')
    selection.add_argument('--subset', type=Path, help='JSON list of native episode IDs')
    parser.add_argument('--output', type=Path, help='fresh directory or an identical run to resume')
    parser.add_argument('--run', action='store_true', help='start evaluation with paid model calls')
    args = parser.parse_args(argv)
    dataset, config, mv = PRESETS[args.preset]
    if args.gpu < 0:
        parser.error('GPU index must be nonnegative')
    if args.full and args.preset == 'single':
        parser.error('For single view pass an explicit --subset file with the desired IDs.')
    tag = 'full' if args.full else 'custom' if args.subset else '100'
    out = args.output.resolve() if args.output else ROOT/'work'/(args.preset + '-' + tag)
    if args.preset == 'single':
        cmd = [sys.executable, '-m', 'single_rgbd.run', '--skill-version', '2.1',
               '--wp-version', '2.0', '--mv-version', mv, '--max-turns', '3']
    else:
        module = 'vln_harness.rxr_tryout' if args.preset == 'rxr-tryout' else 'vln_harness.runner'
        cmd = [sys.executable, '-m', module, '--benchmark', dataset,
               '--harness-config', 'configs/harness_ablation/' + config + '.json',
               '--experience-mode', 'off', '--completion-review', 'off',
               '--movement-validation', 'on' if mv else 'off']
        if mv:
            cmd.extend(['--mv-version', mv])
        if dataset == 'rxr':
            cmd.extend(['--languages', 'en-US'])
    if not args.full:
        cmd.extend(['--subset', str(args.subset.resolve()) if args.subset else SUBSETS[dataset]])
    cmd.extend(['--output', str(out), '--gpu', str(args.gpu)])
    if not args.run:
        cmd.append('--check-only')
    return cmd


if __name__ == '__main__':
    cmd = command()
    os.chdir(str(ROOT))
    os.umask(0o077)
    os.environ['TOPOJEV_PROJECT_ROOT'] = str(ROOT)
    os.environ.setdefault('OMP_NUM_THREADS', '2')
    os.environ.setdefault('OPENBLAS_NUM_THREADS', '2')
    print(' '.join(cmd), flush=True)
    os.execv(cmd[0], cmd)
