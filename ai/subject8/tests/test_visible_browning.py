"""눈에 띄는 갈변 채점: 작은 갈변을 무시하는 규칙 확인 (GPU · 데이터 없이 실행)"""
import importlib.util
import unittest
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("visible", ROOT / "scripts" / "37_visible_browning_eval.py")
m = importlib.util.module_from_spec(spec)
spec.loader.exec_module(m)


def picture(size, dark):
    img = np.full((300, 300, 3), 200, np.uint8)
    img[100:100 + size, 100:100 + size] = 200 - round(dark * 2.55)
    return img, np.array([100, 100, 100 + size, 100 + size], float)


class VisibleBrowning(unittest.TestCase):
    def test_rule(self):
        for size, dark, want in ((14, 50, False), (17, 15, False), (17, 25, True), (25, 5, False), (25, 15, True), (120, 1, True)):
            self.assertEqual(m.is_visible(*picture(size, dark)), want, (size, dark))

    def test_ignored_is_neither_right_nor_wrong(self):
        gt = np.array([[0, 0, 30, 30], [100, 100, 110, 110]], np.float32)
        vis = np.array([True, False])
        pred = np.array([[0, 0, 30, 30], [100, 100, 110, 110], [200, 200, 230, 230]], np.float32)
        hit, ign = m.match_visible(pred, gt, vis)
        self.assertEqual(hit[:, 0].tolist(), [True, False, False])
        self.assertEqual(ign[:, 0].tolist(), [False, True, False])
        # 작은 갈변을 더 높은 확신도로 찾아도 점수가 깎이지 않는다. 엉뚱한 곳은 깎인다
        ok = m.visible_ap([(hit[:2], ign[:2], np.array([0.5, 0.9]), 1)])[1]
        bad = m.visible_ap([(hit[[0, 2]], ign[[0, 2]], np.array([0.5, 0.9]), 1)])[1]
        self.assertGreater(ok, 0.99)
        self.assertLess(bad, 0.6)

    def test_no_prediction(self):
        hit, ign = m.match_visible(np.zeros((0, 4), np.float32), np.array([[0, 0, 9, 9]], np.float32), np.array([False]))
        self.assertEqual((len(hit), len(ign)), (0, 0))


if __name__ == "__main__":
    unittest.main()
