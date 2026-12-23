import math
import unittest
import numpy as np
import torch
from single_rgbd.waypoints import ViewCache, projected_depths, render_depth, mask_predictor, adapt


def frame(depth=.2):
    return dict(rgb=np.zeros((480,640,3),np.uint8), depth=np.full((480,640,1),depth,np.float32))


class Waypoints(unittest.TestCase):
    def test_projection(self):
        rel={0:('source',frame()['depth'])}
        maps, visible=projected_depths(rel)
        self.assertEqual(visible,[0,1,11])
        self.assertAlmostEqual(float(maps[0,128,128,0]),.2,places=5)
        self.assertEqual(maps[0,0,128,0],0.)
        self.assertEqual(maps[0,128,0,0],0.)
        self.assertFalse(maps[2:11].any())
        self.assertAlmostEqual(float(maps[1,128,128,0]),.2/math.cos(math.pi/6),delta=.001)
        self.assertEqual(maps[1,128,0,0],0.)
        self.assertEqual(maps[11,128,-1,0],0.)

    def test_relative_turns_and_reset(self):
        c=ViewCache()
        c.add([frame()],[0,0,0],math.radians(330),0)
        rel=c.add([frame(.4)],[0,0,0],math.radians(30),1)
        self.assertEqual(rel[-60][0],'obs0_v0')
        self.assertEqual(rel[0][0],'obs1_v0')
        self.assertAlmostEqual(float(render_depth(rel,-60)[128,128,0]),.2)
        self.assertAlmostEqual(float(render_depth(rel,0)[128,128,0]),.4)
        self.assertEqual(len(c.add([frame()],[.25,0,0],math.radians(30),2)),1)
        c.clear()
        self.assertEqual(len(c.add([frame()],[.25,0,0],math.radians(120),3)),1)

    def test_sweep(self):
        rel=ViewCache().add([frame() for _ in range(12)],[0,0,0],.1,0)
        self.assertEqual(rel[-30][0], 'obs0_v11')
        maps, observed=projected_depths(rel)
        self.assertEqual(observed,list(range(12)))
        self.assertTrue(np.allclose(maps[:,128,128],.2))

    def test_mask_orientation(self):
        def net(rgb, depth, observed_slots):
            self.assertEqual(observed_slots.nonzero()[:,1].tolist(),[0,1,2,3,11])
            return torch.ones(1,120,12)
        fn=mask_predictor(net,[0,1,9,10,11],False)
        logits=fn(torch.zeros(12,1),torch.zeros(12,1))
        self.assertEqual(torch.isfinite(logits[0,:,0]).nonzero().flatten().tolist(),
                         list(range(14))+list(range(107,120)))

    def test_all_missing(self):
        batch=dict(rgb=torch.zeros(1,224,224,3),depth=torch.zeros(1,256,256,1))
        _, meta=adapt(batch,ViewCache(),[frame(0.)],[0,0,0],.5,1,None,None)
        self.assertFalse(meta['observed_slots_ccw'])
        self.assertEqual([k for k in batch if k.startswith('depth')],
                         ['depth']+['depth_%d'%(30*i) for i in range(1,12)])

    def test_learned_peaks_only(self):
        from single_rgbd.waypoints import combine_logits
        base=torch.full((1,120,12), -15.)
        revised=base.clone()
        base[0,6,10]=1.
        revised[0,0,2]=9.
        revised[:,14:107,:]=-float('inf')
        base[0,30,10]=12.  # Even a high response outside the sensor must be ignored.
        merged=combine_logits(base,revised)
        self.assertEqual(merged.reshape(-1).argmax().item(),6*12+10)
        self.assertTrue(torch.isneginf(merged[:,14:107]).all())

    def test_turn_context_does_not_expand_action_fov(self):
        cache=ViewCache()
        cache.add([frame()],[0,0,0],math.radians(60),1)
        batch=dict(rgb=torch.zeros(1,224,224,3),depth=torch.zeros(1,256,256,1))
        def net(rgb,depth,observed_slots=None):
            return torch.ones(1,120,12)
        fn,meta=adapt(batch,cache,[frame()],[0,0,0],0.,2,net,lambda o: torch.ones(1,1))
        self.assertEqual(meta['observed_slots_ccw'],[0,1,2,3,11])
        scores=fn(torch.zeros(12,1),torch.zeros(12,1))
        self.assertEqual(int(torch.isfinite(scores[0,:,0]).sum()),27)
