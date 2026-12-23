"""Train · Val 에서 라벨이 빠진 갈변 후보를 여러 사람이 나눠 판정하는 화면을 만든다 (Test · Bridge 는 읽지 않는다).

    .venv/bin/python scripts/67_split_missing_browning_review_v10.py <만들 폴더> [사람 수=5]
후보: scripts/63 이 모은 곳 중 갈변 전담 모델이 신뢰도 0.05 이상으로 본 곳. 이어 찍은 사진은 같은 사람이 보도록 시간 순서로 나눈다.
출처 표: reports/06_browning/missing_review_v10/items.csv
"""
import base64
import csv
import importlib.util
import json
import os
import pickle
import sys
from concurrent.futures import ThreadPoolExecutor
from itertools import groupby
from pathlib import Path

import cv2
import numpy as np

ROOT = Path(__file__).resolve().parents[1]
os.chdir(ROOT)
CONF = 0.05
s = importlib.util.spec_from_file_location("b65", ROOT / "scripts/65_blind_browning_review_v10.py")
b65 = importlib.util.module_from_spec(s)
s.loader.exec_module(b65)


def work(g):
    (stem, split), rows = g
    im = cv2.imread(str(ROOT / f"data/yolo_v10/images/{split}/{stem}.jpg"))
    h, w = im.shape[:2]
    small = cv2.resize(im, (1600, round(1600 * h / w)), interpolation=cv2.INTER_AREA)
    full = "data:image/jpeg;base64," + base64.b64encode(cv2.imencode(".jpg", small, [1, 75])[1]).decode()
    out = []
    for x in rows:
        z = max(x[2] - x[0], x[3] - x[1])
        a, b = b65.crop(im, x, max(100, 2.8 * z), 480), b65.crop(im, x, max(500, 5 * z), 480)
        out.append([a[0], a[1], b[0], b[1], [round(float(v), 5) for v in x / np.array([w, h, w, h])]])
    return full, out


def main(folder, people=5):
    L = sorted((stem, sp, tuple(map(float, x))) for sp in ("train", "val") for stem, x, c, _, _ in pickle.load(open(ROOT / f"data/yolo_v10_cache/miss_{sp}.pkl", "rb")) if c >= CONF)
    G = [(k, [np.array(r[2]) for r in v]) for k, v in groupby(L, key=lambda r: r[:2])]
    ends = np.cumsum([len(r) for _, r in G])
    part = np.minimum((ends - 1) * people // len(L), people - 1)
    html = (ROOT / "scripts/65_blind_browning_review_v10.html").read_text(encoding="utf-8")
    folder, rows = Path(folder), []
    folder.mkdir(parents=True, exist_ok=True)
    for p in range(people):
        g = [G[i] for i in np.flatnonzero(part == p)]
        with ThreadPoolExecutor(6) as ex:
            W = list(ex.map(work, g))
        D = [[*d, n] for n, (_, q) in enumerate(W) for d in q]
        t = html.replace("browning_v10_", f"browning_miss{p + 1}_").replace("갈변판정_${", f"학습갈변_{p + 1}번_${{").replace("<h1>갈변 판정</h1>", f"<h1>학습 사진 갈변 판정 {p + 1}번</h1>")
        t = t.replace("/*DATA*/[]", json.dumps(D)).replace("/*FULL*/[]", json.dumps([f for f, _ in W]))
        (folder / f"학습갈변_{p + 1}번.html").write_text(t, encoding="utf-8")
        rows += [[p + 1, i + 1, *r] for i, r in enumerate((sp, st, *[round(float(v), 1) for v in x]) for (st, sp), q in g for x in q)]
        print(p + 1, "번", len(D), "곳", len(W), "장")
    out = ROOT / "reports/06_browning/missing_review_v10"
    out.mkdir(parents=True, exist_ok=True)
    with open(out / "items.csv", "w", encoding="utf-8-sig", newline="") as f:
        w = csv.writer(f)
        w.writerow(["part", "no", "split", "stem", "x1", "y1", "x2", "y2"])
        w.writerows(rows)


if __name__ == "__main__":
    main(sys.argv[1], *map(int, sys.argv[2:]))
