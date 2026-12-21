"""학습 중 즉석 합성(src/online_synth.py) 테스트 — 실제 사진 없이 가짜 배추 사진과 가짜 반점 · 이물로 확인한다."""
from pathlib import Path
import random
import sys
import unittest

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from src.online_synth import OnlineSynth  # noqa: E402


def fake_synth(prob=1.0, objects=True):
    s = OnlineSynth.__new__(OnlineSynth)
    spot = np.full((40, 40, 3), 200, np.uint8)
    spot[12:28, 12:28] = (90, 60, 30)                      # 둘레보다 어두운 갈색 반점
    mask = np.zeros((30, 30), np.uint8)
    mask[5:25, 5:25] = 1
    obj = (np.full((30, 30, 3), 40, np.uint8), mask)
    s.srcs, s.objs = [spot], ({"0": [obj], "1": [obj], "2": [], "3": []} if objects else {})
    s.others = ["1"] if objects else []
    s.skip, s.prob, s.spots, s.size_px = frozenset({"g17_photo"}), prob, 3, (18, 45)
    return s


def label(name="photo", cls=(0,), boxes=((0.2, 0.2, 0.05, 0.05),)):
    img = np.zeros((600, 1000, 3), np.uint8)
    img[:] = (40, 200, 120)                                # 채도가 높은 초록 = 배추
    return {"im_file": f"/data/yolo_v6/images/train/{name}.jpg", "img": img, "ori_shape": (1200, 2000),
            "cls": np.array(cls, np.float32).reshape(-1, 1), "bboxes": np.array(boxes, np.float32).reshape(-1, 4)}


class OnlineSynthTests(unittest.TestCase):
    def test_adds_browning_and_objects_inside_image(self):
        lb = fake_synth()(label(), random.Random(0))
        cls = lb["cls"].ravel()
        self.assertEqual(len(cls), len(lb["bboxes"]))
        self.assertEqual(int((cls == 5).sum()), 3)
        self.assertEqual(int((cls == 0).sum()), 2)            # 원래 잎/종이 1 + 붙인 1
        self.assertEqual(int((cls == 1).sum()), 1)
        b = lb["bboxes"]
        self.assertTrue(((b[:, :2] - b[:, 2:] / 2) >= 0).all() and ((b[:, :2] + b[:, 2:] / 2) <= 1).all())

    def test_original_image_array_is_not_changed(self):
        # mosaic 버퍼가 같은 배열을 다시 쓰므로 원본 배열에 붙이면 안 된다
        lb = label()
        before, copy = lb["img"], lb["img"].copy()
        out = fake_synth()(lb, random.Random(0))
        self.assertTrue(np.array_equal(before, copy))
        self.assertFalse(np.array_equal(out["img"], copy))

    def test_skips_normal_g17_and_browning_photos(self):
        s = fake_synth()
        for lb in (label("x_normal0") | {"im_file": "/data/yolo_v6_normal/images/train/x_normal0.jpg"},
                   label("g17_photo"), label(cls=(5,))):
            n = len(lb["cls"])
            self.assertEqual(len(s(lb, random.Random(0))["cls"]), n)

    def test_probability_zero_keeps_photo(self):
        lb = label()
        self.assertEqual(len(fake_synth(prob=0.0)(lb, random.Random(0))["cls"]), 1)


if __name__ == "__main__":
    unittest.main()
