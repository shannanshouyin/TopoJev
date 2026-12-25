import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from planner import FeaturePlanner, Planner, SCHEMA
from skill_guidance import bundle
from harness_config import load_config

ROOT = Path(__file__).resolve().parents[2]

class SkillTests(unittest.TestCase):
    def test_full_prompt_and_actual_payload(self):
        with tempfile.TemporaryDirectory() as tmp:
            def init(p, benchmark, output):
                p.instructions='Original navigation prompt.';p.key='dummy';p.base='https://unused.invalid'
                p.output=Path(output);p.seq=0
                p.usage={'requests':0,'input_tokens':0,'output_tokens':0,'total_tokens':0,'cached_input_tokens':0,'reasoning_tokens':0,'failed_requests':0,'requests_without_usage':0,'api_seconds':0.}
            with patch.object(Planner,'__init__',init):
                planner=FeaturePlanner('r2r',tmp,{'movement_validation':False,'arrival_tolerance_m':.35,'skill_mode':'full'})
            captured=[]
            class Response:
                ok=True;status_code=200
                def json(self):return {'model':'gpt-6.2-sol','status':'completed','usage':{'input_tokens':5,'output_tokens':2,'total_tokens':7},'output':[{'content':[{'type':'output_text','text':'{"action":"move","node_id":"g1"}'}]}]}
            class Session:
                def post(self,url,**kwargs):captured.append(kwargs['json']);return Response()
            planner.session=Session()
            self.assertEqual(planner.decide(0,[]),{'action':'move','node_id':'g1'})
            payload=captured[0]
            self.assertEqual(payload['text']['format']['schema'],SCHEMA)
            self.assertEqual(planner.skill_manifest['rule_count'],18)
            for key in planner.skill_manifest['rule_ids']:self.assertIn(key,payload['instructions'])
            self.assertNotIn('source_rules',payload['instructions'])
            self.assertEqual(len(captured),1)
            record=json.loads((Path(tmp)/'api/00001.json').read_text())
            self.assertEqual(record['skill_prompt_sha256'],planner.skill_manifest['prompt_sha256'])
            self.assertEqual(record['skill_rule_count'],18)
            self.assertTrue((Path(tmp)/'skill_prompt.txt').exists())
            with patch.object(Planner,'__init__',init):
                off=FeaturePlanner('r2r',tmp,{'movement_validation':False,'arrival_tolerance_m':.35,'skill_mode':'off'})
            self.assertEqual(off.instructions,'Original navigation prompt.')
            self.assertIsNone(off.skill_manifest)
    def test_public_presets_load(self):
        presets = ROOT/'configs/harness_ablation'
        for path in [ROOT/'configs/harness_features.json', *sorted(presets.glob('*.json'))]:
            with self.subTest(preset=path.name):
                config = load_config(path)
                self.assertIn(config['skill_mode'], ('off', 'full', 'structured'))
                self.assertIsInstance(config['movement_validation'], bool)

    def test_config_and_bundle_invariants(self):
        with tempfile.TemporaryDirectory() as tmp:
            p=Path(tmp)/'config.json';p.write_text(json.dumps({'skill_mode':'full','unknown_feature':True}))
            with self.assertRaises(ValueError):load_config(p)
            p.write_text(json.dumps({'skill_mode':'full','movement_validation':True}))
            config=load_config(p)
            self.assertTrue(config['movement_validation']);self.assertEqual(config['skill_mode'],'full')
        prompt,manifest=bundle(ROOT/'skills/vln-instruction-guidance')
        self.assertEqual(len(set(manifest['rule_ids'])),18)
        self.assertEqual(len(manifest['files']),5)
        self.assertIn('never authorizes STOP',prompt)

if __name__=='__main__':unittest.main()
