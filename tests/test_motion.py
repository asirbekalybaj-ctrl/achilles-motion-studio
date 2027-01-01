import io
import tempfile
import unittest
from pathlib import Path
import numpy as np
from studio.__main__ import convert
from studio.capture import clock,repair,smooth,foot_contacts
from studio.metrics import measure
from studio.server import copy_part


class MotionTest(unittest.TestCase):
    def test_irregular_source_timestamps(self):
        time,frames = clock([0,.021,.077,.11,.162],.2,25)
        np.testing.assert_array_equal(frames,[0,1,2,3,4])
        np.testing.assert_allclose(time,np.arange(5)/25)

    def test_rate_conversion(self):
        _,frames = clock(np.arange(60)/30,2,24)
        self.assertEqual(len(frames),48)
        self.assertEqual(frames[24],30)

    def test_invalid_clock(self):
        with self.assertRaises(ValueError):
            clock([0,.03,.03],.06,30)
        with self.assertRaises(ValueError):
            clock([0,.03],.06,0)

    def test_short_gap(self):
        x = np.arange(60,dtype=float).reshape(10,2,3)
        ok = np.ones(10,bool)
        ok[3:5] = False
        corrupted = x.copy()
        corrupted[~ok] = np.nan
        np.testing.assert_allclose(repair(corrupted,ok,24),x)

    def test_long_loss_is_not_invented(self):
        ok = np.ones(100,bool)
        ok[40:55] = False
        with self.assertRaisesRegex(ValueError,'Lost dancer'):
            repair(np.zeros((100,2)),ok,30)

    def test_filter(self):
        x = np.zeros(41)
        x[20] = .05
        y = smooth(x,30,.05)
        self.assertEqual(y.argmax(),20)
        self.assertLess(y[20],x[20])
        np.testing.assert_allclose(y,y[::-1])
        np.testing.assert_array_equal(smooth(x,30,0),x)
        with self.assertRaises(ValueError):
            smooth(x,30,.3)

    def test_contact_and_lift(self):
        screen = np.zeros((60,33,2))
        screen[15:36,[29,31],1] = -.21
        flags = foot_contacts(screen,30)
        self.assertTrue(flags[:,1].all())
        self.assertFalse(flags[22,0])
        self.assertTrue(flags[50,0])

    def test_lag_and_stance(self):
        rng = np.random.default_rng(42)
        track = rng.normal(size=(90,33,3))
        track[:,27:29] = 0.
        result = measure(track,np.roll(track,2,axis=0),np.ones((90,2),bool),30)
        self.assertEqual(result['wrists']['best_lag_frames'],2)
        self.assertEqual(result['stance'][0]['target_drift_units'],0.)

    def test_never_overwrite(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            video,rig = root/'v.mp4',root/'a.glb'
            for f in (video,rig):
                f.write_bytes(b'original')
            with self.assertRaises(FileExistsError):
                convert(video,rig,root)
            self.assertEqual(rig.read_bytes(),b'original')

    def test_upload_boundaries(self):
        with tempfile.TemporaryDirectory() as d:
            src = io.BytesIO(b'videoMODEL')
            out = Path(d)/'video.mp4'
            copy_part(src,out,5)
            self.assertEqual(out.read_bytes(),b'video')
            self.assertEqual(src.tell(),5)
            with self.assertRaises(ValueError):
                copy_part(src,Path(d)/'rig.glb',6)


if __name__=='__main__':
    unittest.main()
