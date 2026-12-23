"""CPU tests for camera limits. Run with python -m unittest discover -s single_rgbd/tests."""
import tempfile
import unittest
from pathlib import Path
import numpy as np
import torch
from PIL import Image
from single_rgbd.camera import check_frame, save_pair, rotate, restrict_predictor


def frame():
    return {'rgb':np.zeros((480,640,3), np.uint8),'depth':np.full((480,640,1),.25,np.float32)}


class Adapter:
    turn_angle, budget, steps, done = 15, 100, 0, False

    def __init__(self):
        self.bearing = 0
        self.captures = []

    def position(self):
        return np.zeros(3)

    def primitive(self, name):
        self.bearing += 15 if name=='turn_left' else -15
        self.steps += 1
        return True

    def read_camera(self):
        self.captures.append(self.bearing)
        return frame()


class CameraTests(unittest.TestCase):
    def test_sweep_then_turn(self):
        sim = Adapter()
        views, steps = rotate(sim,360,scan=True)
        self.assertEqual((len(views),steps,sim.bearing%360),(12,24,0))
        self.assertEqual(sim.captures, list(range(0,360,30)))
        views, steps = rotate(sim,-90)
        self.assertEqual((len(views),steps,sim.bearing%360),(1,6,270))

    def test_reject_disallowed_views(self):
        with self.assertRaises(ValueError):
            check_frame(dict(frame(),rgb_30=None))
        for angle in [0,45,360]:
            with self.assertRaises(ValueError):
                rotate(Adapter(),angle)
        sim=Adapter()
        sim.budget=6
        with self.assertRaises(RuntimeError):
            rotate(sim,90)
        self.assertEqual(sim.steps,0)

    def test_metric_depth(self):
        with tempfile.TemporaryDirectory() as folder:
            paths=save_pair(frame(),Path(folder),'sample',10)
            with Image.open(paths['depth_mm']) as img:
                self.assertEqual(img.getpixel((15,15)),2500)
                self.assertEqual(img.size,(640,480))

    def test_no_hidden_features_or_targets(self):
        def predictor(rgb,depth):
            self.assertEqual(float(rgb[1:].sum()+depth[1:].sum()),0)
            self.assertTrue(bool((depth[0]==1).all()))
            return torch.zeros(1,120,12)
        scores=restrict_predictor(predictor)(torch.ones(12,2),torch.ones(12,2))
        valid=torch.isfinite(scores[0,:,0]).nonzero().flatten().tolist()
        self.assertEqual(valid,list(range(14))+list(range(107,120)))


if __name__=='__main__':
    unittest.main()
