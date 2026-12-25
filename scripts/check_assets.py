"""Verify authorized VLN assets against the evaluation manifest, without Habitat."""
import argparse
import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def digest(path):
    sha = hashlib.sha256()
    with path.open('rb') as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b''):
            sha.update(chunk)
    return sha.hexdigest()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('benchmark', choices=('r2r', 'rxr'), nargs='?', default='r2r')
    parser.add_argument('--verify', action='store_true', help='also check file contents')
    args = parser.parse_args()
    files = json.loads((ROOT / 'configs/assets.json').read_text())[args.benchmark]
    missing = []
    for name, expected in files.items():
        path = ROOT / name
        if not path.is_file():
            status = 'MISSING'
        elif args.verify and digest(path) != expected:
            status = 'HASH MISMATCH'
        else:
            status = 'OK'
        print(status, name)
        if status != 'OK':
            missing.append(name)
    if not (ROOT / 'data/scene_datasets/mp3d').is_dir():
        missing.append('data/scene_datasets/mp3d')
    if missing:
        raise SystemExit('Check these paths before running: ' + ', '.join(missing))
    print('Core assets found. Use scripts/evaluate.py to validate the selected scenes.')


if __name__ == '__main__':
    main()
