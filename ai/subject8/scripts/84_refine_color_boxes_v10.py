"""색으로 찾은 Train 갈변의 헐거운 박스를 모델 박스로 다듬는다. 위치와 갈변 여부는 그대로 두고 네 변만 바꾼다. Train 만 읽는다.

    .venv/bin/python scripts/84_refine_color_boxes_v10.py   → reports/06_browning/color_boxes_refined_v10.csv, data/yolo_v10_cache/refined_boxes.jpg
모델: 색 라벨을 배우지 않은 exp306 · exp309 를 합친 박스. 중심이 서로 안에 있고 IoU 0.2 이상일 때만 바꾸고, 없으면 원래 박스를 쓴다.
"""
import csv
import importlib.util
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import cv2
import numpy as np

ROOT = Path(__file__).resolve().parents[1]


def load(n, f):
    s = importlib.util.spec_from_file_location(n, ROOT / "scripts" / f)
    m = importlib.util.module_from_spec(s)
    s.loader.exec_module(m)
    return m


def main():
    from ultralytics.nn.tasks import load_checkpoint
    z = load("z74", "74_zoom_browning_v10.py")
    b, registry = load("b56", "56_browning_search_v10.py"), __import__("src.registry", fromlist=["x"])
    boxes = z.answers("train", which=("color",))
    nets = [load_checkpoint(str(registry.find_weight(n)), device="cpu")[0].float().fuse(verbose=False).eval().cuda() for n in (z.m68.NEW[0], z.m68.NEW[3])]
    read = lambda s: (s, cv2.imread(str(ROOT / f"data/yolo_v10/images/train/{s}.jpg")))  # noqa: E731
    rows, shots, stems = [], [], sorted(boxes)
    with ThreadPoolExecutor(4) as ex:
        for i in range(0, len(stems), 12):
            for s, im in ex.map(read, stems[i:i + 12]):
                x, c = b.fuse([[b.look(m, im, "t1408", ("none",))["none"]] for m in nets], .7)[0]
                for g in np.array(boxes[s], float):
                    new = None
                    if len(x):
                        lt, rb = np.maximum(x[:, :2], g[:2]), np.minimum(x[:, 2:], g[2:])
                        inter = np.clip(rb - lt, 0, None).prod(1)
                        iou = inter / ((x[:, 2:] - x[:, :2]).prod(1) + (g[2:] - g[:2]).prod() - inter)
                        m, gm = (x[:, :2] + x[:, 2:]) / 2, (g[:2] + g[2:]) / 2
                        ok = (iou >= .2) & (c >= .01) & ((m >= g[:2]) & (m <= g[2:])).all(1) & ((gm >= x[:, :2]) & (gm <= x[:, 2:])).all(1)
                        if ok.any():
                            j = np.flatnonzero(ok)[np.argmax((iou * np.sqrt(c))[ok])]
                            new = x[j].astype(float)
                    n = g if new is None else new
                    rows.append({"stem": s, **{k: round(float(v), 1) for k, v in zip(("x1", "y1", "x2", "y2"), n)}, "refined": int(new is not None), "iou": "" if new is None else round(float(iou[j]), 3)})
                    if new is not None and len(shots) < 60:
                        cx, cy = (int(np.clip((g[k] + g[k + 2]) / 2, 40, lim - 40)) for k, lim in ((0, im.shape[1]), (1, im.shape[0])))
                        t = cv2.resize(im[cy - 40:cy + 40, cx - 40:cx + 40], (200, 200), interpolation=cv2.INTER_CUBIC)
                        for q, col in ((g, (0, 0, 255)), (new, (255, 0, 0))):
                            p = [int((q[k] - (cx - 40 if k % 2 == 0 else cy - 40)) * 2.5) for k in range(4)]
                            cv2.rectangle(t, p[:2], p[2:], col, 1)
                        shots.append(cv2.copyMakeBorder(t, 1, 1, 1, 1, cv2.BORDER_CONSTANT))
    with open(ROOT / "reports/06_browning/color_boxes_refined_v10.csv", "w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, rows[0])
        w.writeheader(), w.writerows(rows)
    pick = shots[::2][:24]
    cv2.imwrite(str(ROOT / "data/yolo_v10_cache/refined_boxes.jpg"), np.vstack([np.hstack(pick[i:i + 8]) for i in range(0, len(pick) // 8 * 8, 8)]))
    v = [r["iou"] for r in rows if r["refined"]]
    print("색 라벨", len(rows), "· 다듬음", len(v), "· 원래 박스와 IoU 중앙값", round(float(np.median(v)), 3))


if __name__ == "__main__":
    main()
