"""Create a standalone website directory for local viewing or static hosting."""
import argparse
import csv
import json
import shutil
from pathlib import Path

SITE = Path(__file__).resolve().parent
ROOT = SITE.parent
FIGURES = ('overview', 'architecture', 'nonlocal', 'routeskills', 'hallway', 'movement', 'blocked', 'elevation')
EPISODES = ('655', '516', '568', '232')


def export(dest):
    """Copy only public material. Keep source paths usable without a build."""
    dest = dest.resolve()
    if dest.exists() and (not dest.is_dir() or any(dest.iterdir())):
        raise ValueError('Choose an empty output directory')
    csv_file = ROOT / 'docs/results.csv'
    with csv_file.open(encoding='utf8', newline='') as f:
        rows = list(csv.reader(f))[1:]
    js = (SITE / 'app.js').read_text(encoding='utf8')
    snapshot = js.split('const results = ', 1)[1].split(';', 1)[0]
    if json.loads(snapshot) != rows:
        raise ValueError('Update the results snapshot and verify the split labels before export')
    dest.mkdir(parents=True, exist_ok=True)
    paths = ['style.css', 'mark.svg', 'routes.js', 'fonts/manrope.woff2', 'fonts/OFL.txt',
             'media/hero.webp']
    for episode in EPISODES:
        paths.extend('media/' + episode + suffix for suffix in ('.mp4', '.jpg', '-map.webp'))
    for rel in paths:
        target = dest / rel
        target.parent.mkdir(exist_ok=True)
        shutil.copyfile(SITE / rel, target)
    (dest / 'assets').mkdir()
    for name in FIGURES:
        filename = name + '.png'
        shutil.copyfile(ROOT / 'assets' / filename, dest / 'assets' / filename)
    shutil.copyfile(csv_file, dest / 'results.csv')
    for filename in ('index.html', 'app.js'):
        text = (SITE / filename).read_text(encoding='utf8')
        text = text.replace('../assets/', 'assets/').replace('../docs/results.csv', 'results.csv')
        (dest / filename).write_text(text, encoding='utf8')
    (dest / '.nojekyll').touch()
    print(dest / 'index.html')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('destination', type=Path)
    export(parser.parse_args().destination)
