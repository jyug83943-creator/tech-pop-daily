import unittest

import numpy as np

from src import reference_teardown as rt


def solid(n, value):
    return np.full((n, rt.SH, rt.SW, 3), value, dtype=np.uint8)


class CutDetectionTests(unittest.TestCase):
    def test_finds_hard_cuts_at_their_times(self):
        frames = np.concatenate([solid(30, 40), solid(45, 200), solid(30, 90)])
        cuts, _ = rt.detect_cuts(frames)
        self.assertEqual(cuts, [2.0, 5.0])

    def test_ignores_smooth_camera_move(self):
        ramp = np.stack([np.full((rt.SH, rt.SW, 3), 60 + i, dtype=np.uint8) for i in range(60)])
        self.assertEqual(rt.detect_cuts(ramp)[0], [])

    def test_band_profile_locates_text_band(self):
        frames = solid(5, 20)
        frames[:, 150:170, ::4] = 255  # vertical stripes in the lower third
        profile = rt.band_profile(frames)
        self.assertEqual(len(profile), rt.BANDS)
        self.assertEqual(int(np.argmax(profile)), 6)
        self.assertAlmostEqual(sum(profile), 1.0, places=1)


if __name__ == "__main__":
    unittest.main()
