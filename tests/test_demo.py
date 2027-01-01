"""Run against the result of python -m demo.run runs/demo --all-inputs."""
import json
import os
from pathlib import Path
import subprocess as sp
import unittest


@unittest.skipUnless(os.environ.get('AMS_DEMO'),'Set AMS_DEMO to an all-inputs demo folder')
class Exports(unittest.TestCase):
    def test_animation(self):
        for ext in ['glb','blend','fbx']:
            with self.subTest(ext=ext):
                root = Path(os.environ['AMS_DEMO'])/ext
                report = json.loads((root/'verified.json').read_text())
                for fmt in ['blend','glb']:
                    self.assertGreater((root/f'dance.{fmt}').stat().st_size,10000)
                    self.assertEqual(report[fmt]['frames'],144)
                    self.assertEqual(report[fmt]['bones'],22)
                    self.assertEqual(report[fmt]['skinned_meshes'],1)
                    self.assertLess(report[fmt]['max_joint_error_units'],.0003)
                metrics = json.loads((root/'metrics.json').read_text())
                self.assertLess(metrics['arms_deg']['median'],6.)
                self.assertLess(metrics['legs_deg']['median'],10.)
                for key in ('wrists','ankles'):
                    self.assertLessEqual(abs(metrics[key]['best_lag_frames']),1)
                    self.assertGreater(metrics[key]['height_corr'],.8)
                for foot in metrics['stance']:
                    self.assertGreater(foot['landed_frames'],30)
                    self.assertLess(foot['target_drift_units'],.001)

    def test_silent_video(self):
        movie = Path(os.environ['AMS_DEMO'])/'glb'/'comparison.mp4'
        streams = json.loads(sp.check_output(['ffprobe','-v','error','-of','json',
            '-show_streams',str(movie)]))['streams']
        self.assertEqual([s['codec_type'] for s in streams],['video'])
        self.assertEqual(int(streams[0]['nb_frames']),144)
        self.assertAlmostEqual(float(streams[0]['duration']),6.,places=3)
