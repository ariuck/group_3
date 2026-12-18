"""모델 합치기(src/fusion.py) 테스트 — 사진 · 실제 Weight 없이 작은 가짜 모델로 확인한다."""
from pathlib import Path
import sys
import tempfile
import unittest

import numpy as np
import torch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from src.fusion import FLIPS, average_weights, flip_images, unflip_boxes, weighted_box_fusion  # noqa: E402


def pred(*rows):
    a = np.array(rows, float).reshape(-1, 6)
    return a[:, :4], a[:, 4], a[:, 5]


class AverageWeightsTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.dir = Path(tmp.name)

    def ckpt(self, name, value, start, size=2):
        m = torch.nn.Sequential(torch.nn.Linear(size, 1), torch.nn.BatchNorm1d(1))
        for p in m.parameters():
            p.data.fill_(value)
        path = self.dir / f"{name}.pt"
        torch.save({"model": m.half(), "ema": None, "train_args": {"model": start}, "best_fitness": 0.9}, path)
        return path

    def test_average_is_mean_and_keeps_sources(self):
        # 같은 시작 Weight 라도 PC 마다 폴더가 다르다
        out = average_weights([self.ckpt("a", 1, "/home/x/exp075.pt"), self.ckpt("b", 3, r"C:\y\exp075.pt")], self.dir / "o.pt")
        c = torch.load(out, weights_only=False)
        self.assertTrue(all(torch.all(p == 2) for p in c["model"].parameters()))
        self.assertEqual(next(c["model"].parameters()).dtype, torch.float16)
        self.assertEqual(c["averaged_from"], ["a", "b"])
        self.assertIsNone(c["best_fitness"])

    def test_rejects_different_start(self):
        with self.assertRaises(ValueError):
            average_weights([self.ckpt("a", 1, "exp075.pt"), self.ckpt("b", 3, "exp076.pt")], self.dir / "o.pt")
        self.assertFalse((self.dir / "o.pt").exists())

    def test_rejects_models_started_from_coco(self):
        with self.assertRaises(ValueError):
            average_weights([self.ckpt("a", 1, "yolo11s.pt"), self.ckpt("b", 3, "yolo11s.pt")], self.dir / "o.pt")

    def test_rejects_different_shape_single_and_overwrite(self):
        a, b = self.ckpt("a", 1, "exp075.pt"), self.ckpt("b", 1, "exp075.pt", size=3)
        for paths in ([a, b], [a], [a, a]):
            with self.assertRaises(ValueError):
                average_weights(paths, self.dir / "o.pt")
        with self.assertRaises(FileExistsError):
            average_weights([a, b], a)


class WeightedBoxFusionTests(unittest.TestCase):
    def test_overlap_is_weighted_mean(self):
        b, c, cl = weighted_box_fusion([pred([0, 0, 100, 100, .9, 5]), pred([10, 0, 110, 100, .3, 5])], iou=.5)
        self.assertEqual(len(b), 1)
        np.testing.assert_allclose(b[0], [2.5, 0, 102.5, 100], atol=1e-4)
        self.assertAlmostEqual(float(c[0]), .6, places=5)
        self.assertEqual(int(cl[0]), 5)

    def test_found_by_one_model_gets_lower_conf(self):
        _, c, _ = weighted_box_fusion([pred([0, 0, 10, 10, .9, 1]), pred(), pred()])
        self.assertAlmostEqual(float(c[0]), .3, places=5)

    def test_same_model_twice_does_not_raise_conf(self):
        b, c, _ = weighted_box_fusion([pred([0, 0, 100, 100, .9, 1], [1, 0, 101, 100, .8, 1]), pred()])
        self.assertEqual(len(b), 1)
        self.assertAlmostEqual(float(c[0]), .45, places=5)

    def test_other_class_and_far_boxes_stay(self):
        b, c, _ = weighted_box_fusion([pred([0, 0, 10, 10, .9, 1], [50, 50, 60, 60, .5, 1]), pred([0, 0, 10, 10, .8, 2])])
        self.assertEqual(len(b), 3)
        self.assertTrue(np.all(np.diff(c) <= 0))

    def test_empty_and_max_det(self):
        self.assertEqual(weighted_box_fusion([pred(), pred()])[0].shape, (0, 4))
        self.assertEqual(len(weighted_box_fusion([pred(*[[i * 20, 0, i * 20 + 10, 10, .5, 0] for i in range(5)])], max_det=3)[0]), 3)


class FlipTests(unittest.TestCase):
    def test_box_returns_to_original_place(self):
        # 사진 안 네모를 뒤집은 뒤, 뒤집힌 사진에서 찾은 좌표를 되돌리면 원래 자리여야 한다
        img = torch.zeros(1, 3, 40, 60)
        img[:, :, 5:12, 20:50] = 1
        for f in FLIPS:
            ys, xs = torch.nonzero(flip_images(img, f)[0, 0], as_tuple=True)
            found = torch.tensor([[xs.min(), ys.min(), xs.max() + 1, ys.max() + 1]]).float()
            self.assertEqual(unflip_boxes(found, f, 40, 60).tolist(), [[20, 5, 50, 12]], f)
            self.assertEqual(unflip_boxes(found.numpy(), f, 40, 60).tolist(), [[20, 5, 50, 12]], f)

    def test_input_is_not_changed(self):
        b = np.array([[1.0, 2, 3, 4]])
        unflip_boxes(b, "hv", 10, 10)
        self.assertEqual(b.tolist(), [[1, 2, 3, 4]])


if __name__ == "__main__":
    unittest.main()
