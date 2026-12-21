"""갈변 전담 모델 교체(src/ensemble.py) 테스트 — 실제 Weight 없이 가짜 모델로 확인한다."""
from pathlib import Path
import sys
import unittest

import numpy as np
import torch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from src.ensemble import EnsembleDetector, replace_class, tile_windows  # noqa: E402


def red_finder(conf):
    """조각에서 순수 빨강 네모를 찾아 Class 5 로, 같은 자리를 Class 1 로도 내는 가짜 모델 (출력: 1 × (4 + Class 7) × 박스)"""
    def model(x):
        mask = (x[0, 0] > 0.9) & (x[0, 1] < 0.1)
        out = torch.zeros(1, 11, 2)
        if mask.any():
            ys, xs = torch.where(mask)
            x0, x1, y0, y1 = xs.min(), xs.max() + 1, ys.min(), ys.max() + 1
            out[0, :4, :] = torch.tensor([(x0 + x1) / 2, (y0 + y1) / 2, x1 - x0, y1 - y0])[:, None]
            out[0, 4 + 5, 0], out[0, 4 + 1, 1] = conf, 0.8
        return out
    return model


def fake_detector(confs):
    d = EnsembleDetector.__new__(EnsembleDetector)
    d.device, d.specialists = torch.device("cpu"), [red_finder(c) for c in confs]
    d.specialist = {"class_id": 5, "tile": 100, "merge_iou": 0.6, "wbf_iou": 0.7}
    return d


class TileWindowTests(unittest.TestCase):
    def test_same_grid_as_tile_training(self):
        w = tile_windows(4848, 2704, 1408)
        self.assertEqual((len(w), w[0], w[-1]), (8, (0, 0), (4848 - 1408, 2704 - 1408)))

    def test_covers_every_pixel_and_small_images(self):
        seen = np.zeros((170, 250), bool)
        for x, y in tile_windows(250, 170, 100):
            seen[y:y + 100, x:x + 100] = True
        self.assertTrue(seen.all())
        self.assertEqual(tile_windows(60, 40, 100), [(0, 0)])


class SpecialistTests(unittest.TestCase):
    def test_boxes_return_to_original_position(self):
        img = np.zeros((170, 250, 3), np.uint8)
        img[130:150, 200:230] = (0, 0, 255)                       # BGR 빨강. 여러 조각에 겹쳐 보인다
        box, conf, cls = fake_detector([0.9, 0.5])._predict_specialist(img)
        self.assertEqual(cls.tolist(), [5])                       # 조각끼리 · 모델끼리 겹친 것은 하나로, Class 1 은 버림
        np.testing.assert_allclose(box[0], [200, 130, 230, 150], atol=1)
        self.assertAlmostEqual(float(conf[0]), 0.7, places=3)     # WBF 신뢰도 = 두 모델 평균

    def test_nothing_found_and_image_smaller_than_tile(self):
        box, conf, cls = fake_detector([0.9, 0.5])._predict_specialist(np.zeros((40, 60, 3), np.uint8))
        self.assertEqual((box.shape, len(conf), len(cls)), ((0, 4), 0, 0))

    def test_only_the_specialist_class_is_replaced(self):
        base = np.array([[0, 0, 1, 1], [2, 2, 3, 3]], np.float32), np.array([0.9, 0.8]), np.array([0, 5])
        new = np.array([[7, 7, 8, 8]], np.float32), np.array([0.4]), np.array([5])
        box, conf, cls = replace_class(base, new, 5)
        self.assertEqual((cls.tolist(), conf.tolist(), box[1].tolist()), ([0, 5], [0.9, 0.4], [7, 7, 8, 8]))


if __name__ == "__main__":
    unittest.main()
