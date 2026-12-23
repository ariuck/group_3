"""Train 에서 라벨 없는 자리에 모델이 표시한 곳을 모아 판정할 화면을 만든다 (scripts/82 를 Train 에). Val · Test 는 읽지 않는다.

    .venv/bin/python scripts/88_review_train_marks_v10.py predict | sheets
    → data/yolo_v10_cache/train_review/*.jpg, reports/06_browning/train_marks_v10_items.csv
Val 의 라벨 없는 표시 259곳 중 134곳이 갈변이었다. Train 에도 같은 비율로 빠져 있으면 모델이 그 자리를 '갈변 아님'으로 배운다.
확신도 0.25 이상 (Train 은 '아님'으로 배운 사진이라 Val 의 0.35 보다 낮춤). 확인용으로 사람 라벨 갈변 30곳 · 이전 판정 '아님' 30곳을 섞는다.
"""
import csv
import importlib.util
import pickle
import random
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import cv2
import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
R, CACHE = ROOT / "reports/06_browning", ROOT / "data/yolo_v10_cache"
OUT, PRED = CACHE / "train_review", CACHE / "train_marks.pkl"
NETS = ("exp324", "exp315")
IMG = ROOT / "data/yolo_v10/images/train"


def load(n, f):
    s = importlib.util.spec_from_file_location(n, ROOT / "scripts" / f)
    m = importlib.util.module_from_spec(s)
    s.loader.exec_module(m)
    return m


def predict():
    import torch
    from ultralytics.nn.tasks import load_checkpoint
    b = load("b56", "56_browning_search_v10.py")
    nets = [load_checkpoint(str(next((ROOT / "models/history/kimchi_v10").glob(f"{n}_*.pt"))), device="cpu")[0].float().fuse(verbose=False).eval().cuda() for n in NETS]
    out, files = {}, sorted(IMG.glob("*.jpg"))
    with torch.inference_mode(), ThreadPoolExecutor(4) as ex:
        for i in range(0, len(files), 8):
            for p, im in zip(files[i:i + 8], ex.map(lambda q: cv2.imread(str(q)), files[i:i + 8])):
                out[p.stem] = b.fuse([[b.look(m, im, "t1408", ("none",))["none"]] for m in nets], .7)[0]
            print(i, "/", len(files), flush=True) if i % 80 == 0 else None
    pickle.dump(out, open(PRED, "wb"))


def sheets():
    from src.normal_crops import read_boxes
    f82, z = load("f82", "82_review_false_marks_v10.py"), load("z74", "74_zoom_browning_v10.py")
    iou, COLS, ROWS, CELL = f82.iou, f82.COLS, f82.ROWS, f82.CELL
    yes, amb, no = (z.answers("train", k) for k in ("갈변", "애매", "아님"))
    items, rng, gold, known = [], random.Random(1), [], 0
    for st, (x, c) in pickle.load(open(PRED, "rb")).items():
        gt = np.array(read_boxes(ROOT / f"data/yolo_v10/labels/train/{st}.txt", "5"), float).reshape(-1, 4)
        gold += [(st, *b) for b in gt if max(b[2] - b[0], b[3] - b[1]) < 60]
        lab = np.concatenate([gt, *(np.array(d.get(st, []), float).reshape(-1, 4) for d in (yes, amb))])
        bad, mine = np.array(no.get(st, []), float).reshape(-1, 4), []
        for q, v in sorted(zip(x.astype(float), c), key=lambda t: -t[1]):
            q1 = q[None]
            if v < .25 or (len(lab) and iou(q1, lab).max() >= .1):
                continue
            if len(bad) and iou(q1, bad).max() >= .3:
                known += 1
                continue
            if mine and iou(q1, np.array(mine)).max() >= .3:
                continue
            mine.append(q)
            items.append({"stem": st, **dict(zip(("x1", "y1", "x2", "y2"), (round(float(t), 1) for t in q))), "conf": round(float(v), 3), "source": "mark"})
    for name, pool in (("check_yes", gold), ("check_no", [(st, *b) for st, v in no.items() for b in v])):
        items += [{**dict(zip(("stem", "x1", "y1", "x2", "y2"), (g[0], *(round(float(t), 1) for t in g[1:])))), "conf": "", "source": name} for g in rng.sample(pool, 30)]
    rng.shuffle(items)
    OUT.mkdir(exist_ok=True)
    cells, need = [None] * len(items), {}
    for i, r in enumerate(items):
        r["no"] = i + 1
        need.setdefault(r["stem"], []).append(i)

    def draw(st):
        im = cv2.imread(str(IMG / f"{st}.jpg"))
        for i in need[st]:
            r = items[i]
            x1, y1, x2, y2 = (int(r[k]) for k in ("x1", "y1", "x2", "y2"))
            h = min(1300, max(48, int(max(x2 - x1, y2 - y1) * .8)))
            x0, y0 = min(max(0, (x1 + x2) // 2 - h), im.shape[1] - 2 * h), min(max(0, (y1 + y2) // 2 - h), im.shape[0] - 2 * h)
            f, c = CELL / (2 * h), cv2.resize(im[y0:y0 + 2 * h, x0:x0 + 2 * h], (CELL, CELL), interpolation=cv2.INTER_CUBIC)
            a, b = (int((x1 - x0) * f) - 6, int((y1 - y0) * f) - 6), (int((x2 - x0) * f) + 6, int((y2 - y0) * f) + 6)
            for p, q in ((a, (1, 1)), ((b[0], a[1]), (-1, 1)), ((a[0], b[1]), (1, -1)), (b, (-1, -1))):
                cv2.line(c, p, (p[0] + 7 * q[0], p[1]), (255, 0, 0), 1), cv2.line(c, p, (p[0], p[1] + 7 * q[1]), (255, 0, 0), 1)
            cv2.putText(c, str(r["no"]), (3, 15), 0, .5, (255, 255, 255), 3), cv2.putText(c, str(r["no"]), (3, 15), 0, .5, (0, 0, 200), 1)
            cells[i] = cv2.copyMakeBorder(c, 1, 1, 1, 1, cv2.BORDER_CONSTANT)

    with ThreadPoolExecutor(5) as ex:
        list(ex.map(draw, need))
    n = COLS * ROWS
    for p in range(0, len(cells), n):
        g = cells[p:p + n] + [np.zeros_like(cells[0])] * (n - len(cells[p:p + n]))
        cv2.imwrite(str(OUT / f"t{p // n + 1:02d}.jpg"), np.vstack([np.hstack(g[i:i + COLS]) for i in range(0, n, COLS)]), [cv2.IMWRITE_JPEG_QUALITY, 92])
    with open(R / "train_marks_v10_items.csv", "w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, ["no", "stem", "x1", "y1", "x2", "y2", "conf", "source"])
        w.writeheader(), w.writerows(items)
    print("판정할 곳", len(items), "화면", -(-len(items) // n), "· 이미 '아님'으로 판정된 표시", known)


if __name__ == "__main__":
    {"predict": predict, "sheets": sheets}[sys.argv[1]]()
