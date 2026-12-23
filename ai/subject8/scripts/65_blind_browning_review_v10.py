"""Test 갈변 라벨을 모델 결과를 가린 채 다시 판정하는 화면을 만든다 (HTML 한 개, 설치 없음).

    .venv/bin/python scripts/65_blind_browning_review_v10.py <만들 폴더>
후보 = 지금 갈변 라벨 + 애매해서 뺐던 곳 + 모델만 표시한 곳. 화면에는 출처를 넣지 않고 순서를 섞는다.
출처 표: reports/06_browning/test_review_v10/items.csv (판정이 끝날 때까지 판정하는 사람에게 보여 주지 않는다).
"""
import base64
import csv
import json
import os
import pickle
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import cv2
import numpy as np

ROOT = Path(__file__).resolve().parents[1]
os.chdir(ROOT)
OUT = ROOT / "reports/06_browning/test_review_v10"
CONF = 0.35


def iou(a, b):
    w = np.clip(np.minimum(a[2], b[:, 2]) - np.maximum(a[0], b[:, 0]), 0, None)
    h = np.clip(np.minimum(a[3], b[:, 3]) - np.maximum(a[1], b[:, 1]), 0, None)
    return w * h / ((a[2] - a[0]) * (a[3] - a[1]) + (b[:, 2] - b[:, 0]) * (b[:, 3] - b[:, 1]) - w * h)


def items():
    amb = {}
    for r in csv.DictReader(open(ROOT / "reports/06_browning/test_review_v8/test_boxes_decision.csv", encoding="utf-8-sig")):
        if r["decision"] != "넣음":
            amb.setdefault(r["stem"], []).append([float(r[k]) for k in ("x1", "y1", "x2", "y2")])
    L = []
    for stem, b, s, k, gb, gl in pickle.load(open(ROOT / "data/yolo_v10_cache/final_test_v10.pkl", "rb")):
        kept = []
        for src, boxes in (("label", gb[gl == 5]), ("ambiguous", amb.get(stem, [])), ("model", b[(k == 5) & (s >= CONF)])):
            for x in boxes:
                x = np.asarray(x, float)
                if src != "label" and kept and iou(x, np.array(kept)).max() > 0.1:  # 이미 있는 곳과 겹치면 한 번만 묻는다
                    continue
                kept.append(x)
                L.append((stem, src, x))
    return [L[i] for i in np.random.default_rng(20261222).permutation(len(L))]


def crop(im, x, width, n=620):
    cx, cy = (x[0] + x[2]) / 2, (x[1] + x[3]) / 2
    z = n / width
    p = cv2.warpAffine(im, np.array([[z, 0, -(cx - width / 2) * z], [0, z, -(cy - width / 2) * z]]), (n, n), flags=cv2.INTER_CUBIC if z > 1 else cv2.INTER_AREA)
    r = [((x[0] - cx) * z + n / 2) / n, ((x[1] - cy) * z + n / 2) / n, ((x[2] - cx) * z + n / 2) / n, ((x[3] - cy) * z + n / 2) / n]
    return "data:image/jpeg;base64," + base64.b64encode(cv2.imencode(".jpg", p, [1, 88])[1]).decode(), [round(float(v), 4) for v in r]


def main(folder):
    L = items()
    by = {}
    for i, (stem, _, x) in enumerate(L):
        by.setdefault(stem, []).append((i, x))

    def work(a):
        im = cv2.imread(str(ROOT / f"data/yolo_v10/images/test/{a[0]}.jpg"))
        full = "data:image/jpeg;base64," + base64.b64encode(cv2.imencode(".jpg", cv2.resize(im, (2000, round(2000 * im.shape[0] / im.shape[1])), interpolation=cv2.INTER_AREA), [1, 80])[1]).decode()
        hw = np.array([im.shape[1], im.shape[0]] * 2)
        return full, [(i, crop(im, x, max(100, 2.8 * max(x[2] - x[0], x[3] - x[1]))), crop(im, x, max(500, 5 * max(x[2] - x[0], x[3] - x[1]))), [round(float(v), 5) for v in x / hw]) for i, x in a[1]]
    with ThreadPoolExecutor(6) as ex:
        W = list(ex.map(work, by.items()))
    D = sorted(((*r, n) for n, (_, q) in enumerate(W) for r in q), key=lambda r: r[0])
    OUT.mkdir(parents=True, exist_ok=True)
    with open(OUT / "items.csv", "w", encoding="utf-8-sig", newline="") as f:
        w = csv.writer(f)
        w.writerow(["no", "stem", "source", "x1", "y1", "x2", "y2"])
        w.writerows([i + 1, s, src, *[round(float(v), 1) for v in x]] for i, (s, src, x) in enumerate(L))
    html = (ROOT / "scripts/65_blind_browning_review_v10.html").read_text(encoding="utf-8")
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "갈변판정_열기.html").write_text(html.replace("/*DATA*/[]", json.dumps([[a[0], a[1], b[0], b[1], x, n] for _, a, b, x, n in D])).replace("/*FULL*/[]", json.dumps([f for f, _ in W])), encoding="utf-8")
    print(len(L), "곳", {s: sum(o[1] == s for o in L) for s in ("label", "ambiguous", "model")})


if __name__ == "__main__":
    main(sys.argv[1])
