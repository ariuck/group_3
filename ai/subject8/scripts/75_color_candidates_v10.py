"""모델 없이 색만으로 갈변 후보를 찾는다 (Train · Val 만 읽는다). 지금까지의 라벨 후보는 모델이 찾은 것이라 모델이 못 보는 갈변이 빠졌을 수 있다.

    .venv/bin/python scripts/75_color_candidates_v10.py [사진 수]   → data/yolo_v10_cache/color_candidates.pkl
둘레(중앙값)보다 어둡고 둘레보다 붉은 쪽(Lab a*)으로 치우친 덩어리를 찾아 특징을 저장하고, 사람 라벨 · 채운 라벨을 얼마나 덮는지 잰다.
"""
import csv
import pickle
import random
import sys
from multiprocessing import get_context
from pathlib import Path

import cv2
import numpy as np

ROOT = Path(__file__).resolve().parents[1]
Y, W, H = ROOT / "data/yolo_v10", 4848, 2704


def one(job):
    split, stem = job
    cv2.setNumThreads(1)
    im = cv2.imread(str(Y / f"images/{split}/{stem}.jpg"))
    lab = cv2.cvtColor(im.astype(np.float32) / 255, cv2.COLOR_BGR2LAB)
    small = cv2.resize(lab, (W // 4, H // 4), interpolation=cv2.INTER_AREA)
    # 둘레 색: 1/4 크기에서 약 84px(원본) 중앙값
    q = np.dstack([small[..., 0] * 2.55, small[..., 1] + 128, small[..., 2] + 128]).clip(0, 255).astype(np.uint8)
    bg = cv2.resize(cv2.medianBlur(q, 21).astype(np.float32), (W, H), interpolation=cv2.INTER_LINEAR)
    L, a, b = cv2.split(cv2.GaussianBlur(lab, (0, 0), 0.8))
    dL, da = bg[..., 0] / 2.55 - L, a - (bg[..., 1] - 128)
    m = ((dL > 7) & (da > 1)).astype(np.uint8)
    m = cv2.morphologyEx(m, cv2.MORPH_CLOSE, np.ones((5, 5), np.uint8))
    n, lb, st, _ = cv2.connectedComponentsWithStats(m)
    out = []
    for i in range(1, n):
        x, y, w, h, area = st[i]
        if area < 25 or max(w, h) > 200 or max(w, h) < 7:
            continue
        k = lb[y:y + h, x:x + w] == i
        s = np.s_[y:y + h, x:x + w]
        out.append((x, y, x + w, y + h, area, dL[s][k].mean(), da[s][k].mean(), L[s][k].mean(), a[s][k].mean(), b[s][k].mean(),
                    bg[y + h // 2, x + w // 2, 0] / 2.55, bg[y + h // 2, x + w // 2, 1] - 128, bg[y + h // 2, x + w // 2, 2] - 128))
    return split, stem, np.array(out, np.float32).reshape(-1, 13)


def labels(split, stem):
    rows = [list(map(float, s.split())) for s in (Y / f"labels/{split}/{stem}.txt").read_text().splitlines() if s.strip()]
    r = np.array(rows, np.float32).reshape(-1, 5)
    xy = np.stack([(r[:, 1] - r[:, 3] / 2) * W, (r[:, 2] - r[:, 4] / 2) * H, (r[:, 1] + r[:, 3] / 2) * W, (r[:, 2] + r[:, 4] / 2) * H], 1)
    return r[:, 0], xy


def covered(g, c):
    """라벨 g 안(4px 여유)에 중심이 있는 후보가 있는가"""
    if not len(c):
        return np.zeros(len(g), bool)
    x, y = (c[:, 0] + c[:, 2]) / 2, (c[:, 1] + c[:, 3]) / 2
    return ((x >= g[:, None, 0] - 4) & (x <= g[:, None, 2] + 4) & (y >= g[:, None, 1] - 4) & (y <= g[:, None, 3] + 4)).any(1)


def main():
    jobs = [(s, p.stem) for s in ("train", "val") for p in sorted((Y / f"images/{s}").glob("*.jpg"))]
    if len(sys.argv) > 1:
        jobs = random.Random(0).sample(jobs, int(sys.argv[1]))
    with get_context("spawn").Pool(int(__import__("os").environ.get("PROCS", 6))) as pool:
        res = {(s, t): c for s, t, c in pool.imap_unordered(one, jobs, chunksize=4)}
    pickle.dump(res, open(ROOT / "data/yolo_v10_cache/color_candidates.pkl", "wb"))
    fill = {}
    for r in csv.DictReader(open(ROOT / "reports/06_browning/missing_review_v10/answers_claude.csv", encoding="utf-8-sig")):
        fill.setdefault((r["split"], r["stem"], r["answer"]), []).append([float(r[k]) for k in ("x1", "y1", "x2", "y2")])
    got = {}
    for (s, t), c in res.items():
        k, xy = labels(s, t)
        g = xy[(k == 5) & ((xy[:, 2:] - xy[:, :2]).max(1) < 200)]
        for name, z in (("사람 라벨", g), ("채운 갈변", np.array(fill.get((s, t, "갈변"), []), np.float32).reshape(-1, 4))):
            v = got.setdefault((s, name), [0, 0])
            v[0] += int(covered(z, c).sum()); v[1] += len(z)
    print("사진", len(res), "후보", sum(map(len, res.values())), "장당", round(np.mean([len(c) for c in res.values()]), 1))
    print({" ".join(k): f"{a}/{b}" for k, (a, b) in got.items()})


if __name__ == "__main__":
    main()
