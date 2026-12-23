"""Offline integration check using a real R2R scene, but no remote planner or benchmark results."""
import json
import sys
from pathlib import Path
import tempfile
from unittest.mock import patch

from single_rgbd.run import main, ActivePlanner
from PIL import Image
import numpy as np


def scripted(self, step, messages):
    first = messages[0]['content']
    snapshot = json.loads(first[0]['text'])
    assert sum(x['type']=='input_image' for x in first) == (24 if step==0 else 2)
    now = snapshot['current_node_id']
    if step==0:
        assert not snapshot['legal_turn_degrees'] and snapshot['initial_scan']
        target, action, angle = snapshot['legal_move_ids'][0], 'move', 0
    elif step in (1,2):
        angle = 60 if step==1 else -120
        assert angle in snapshot['legal_turn_degrees']
        target, action = now, 'turn'
    else:
        target, action, angle = now,'stop',0
    result = dict(node_id=target,action=action,turn_degrees=angle,task_state=dict(
        active_clause_id=self.task_representation.active,clause_updates=[],goal_status='unconfirmed',goal_evidence_refs=[]))
    self.validate_decision(result)
    print('SCRIPTED',step,action,angle)
    return result


if __name__=='__main__':
    with tempfile.TemporaryDirectory() as temp:
        root = Path(temp)
        subset = root/'ids.json'
        subset.write_text('["244"]')
        with patch.object(ActivePlanner,'decide',scripted):
            main(['--subset',str(subset),'--output',str(root/'run')] + sys.argv[1:])
        ep = root/'run/episodes/244'
        turns = [json.loads(x) for x in (ep/'turns.jsonl').read_text().splitlines()]
        assert [t['low_level_steps'] for t in turns]==[24,4,8]
        assert [t['views'] for t in turns]==[12,1,1]
        assert np.allclose(turns[1]['position'],turns[2]['position'])
        assert json.loads((ep/'status.json').read_text())['turn_calls']==2
        assert len(list((ep/'images').glob('*/*.png')))==15
        for path in (ep/'images').glob('*/*'):
            assert Image.open(path).size==(640,480)
        cfg = json.loads((root/'run/harness_protocol.json').read_text())
        if cfg['config'].get('mv_version') == '2.0':
            hist = json.loads((ep/'execution_history.json').read_text())
            assert len(hist) == 2
            assert all('horizontal_residual_m' in h and h['mv_version']=='2.0' for h in hist)
            assert hist[-1]['subtask_stop_declared']
        if cfg['task_protocol']['wp_version'] == '2.0':
            wp = [json.loads(x) for x in (ep/'waypoint_observations.jsonl').read_text().splitlines()]
            assert [len(x['sources']) for x in wp] == [12,1,2,3]
            assert {s['bearing_deg'] for s in wp[-1]['sources']} == {0,60,120}
            assert all(len(x['candidate_angles_rad']) <= 5 for x in wp)
            assert all(abs((np.degrees(a)+180)%360-180) <= 39.5
                       for x in wp[1:] for a in x['candidate_angles_rad'])
        assert not (ep/'api').exists()
        print('SINGLE_RGBD_SMOKE_OK')
