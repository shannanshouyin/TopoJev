"""Portable checks for the report presets and public artifacts."""
import csv
import json
from pathlib import Path
import re
import unittest
from scripts.evaluate import command, PRESETS, ROOT, SUBSETS


class Release(unittest.TestCase):
    def test_preflight_is_default(self):
        for name, (dataset, config, mv) in PRESETS.items():
            args = command([name])
            self.assertIn('--check-only', args)
            self.assertNotIn('--check-only', command([name, '--run']))
            self.assertEqual(args[args.index('--subset')+1], SUBSETS[dataset])
            if config:
                path = ROOT / args[args.index('--harness-config')+1]
                self.assertEqual(json.loads(path.read_text())['movement_validation'], bool(mv))

    def test_full_split(self):
        for name in ['base', 'panorama-v20', 'rxr-tryout']:
            args = command([name, '--full'])
            self.assertNotIn('--subset', args)
            self.assertEqual('en-US' in args, name == 'rxr-tryout')
            self.assertEqual('vln_harness.rxr_tryout' in args, name == 'rxr-tryout')

    def test_camera(self):
        args = command(['single'])
        for key, value in [('--skill-version', '2.1'), ('--mv-version', '2.0'),
                           ('--wp-version', '2.0'), ('--max-turns', '3')]:
            self.assertEqual(args[args.index(key)+1], value)

    def test_subsets(self):
        for path in SUBSETS.values():
            ids = json.loads((ROOT/path).read_text())
            self.assertEqual(len(ids), 100)
            self.assertEqual(len(set(map(str, ids))), 100)

    def test_scores(self):
        with (ROOT/'docs/results.csv').open() as f:
            rows = list(csv.DictReader(f))
        self.assertTrue(rows)
        for r in rows:
            self.assertAlmostEqual(100*int(r['successes'])/int(r['episodes']),
                                   float(r['SR_pct']), delta=.005)
            self.assertLessEqual(int(r['ne_count']), int(r['episodes']))

    def test_links(self):
        for path in [ROOT/'README.md', *list((ROOT/'docs').glob('*.md')),
                     ROOT/'single_rgbd/README.md', ROOT/'vln_harness/rxr_tryout/README.md']:
            for link in re.findall(r'\]\(([^)]+)\)', path.read_text(encoding='utf8')):
                if link.startswith(('#', 'http:', 'https:')):
                    continue
                self.assertTrue((path.parent/link.split('#')[0]).exists(), (path, link))


if __name__ == '__main__':
    unittest.main()
