"""Val 에서 어떤 라벨과도 겹치지 않는 모델 표시(확신도 0.35 이상)를 어느 모델 것인지 가리고 판정할 화면을 만든다. Test 는 읽지 않는다.

    .venv/bin/python scripts/82_review_false_marks_v10.py   → data/yolo_v10_cache/false_review/*.jpg, reports/06_browning/false_marks_v10_items.csv
확인용으로 사람 라벨 Val 갈변 15곳 · 이전 판정 '아님' 15곳을 섞는다.
"""
import csv
import importlib.util
import pickle
import random
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import cv2
import numpy as np

ROOT = Path(__file__).resolve().parents[1]
R, CACHE, OUT = ROOT / "reports/06_browning", ROOT / "data/yolo_v10_cache", ROOT / "data/yolo_v10_cache/false_review"
MODELS = {"exp306": "exp306_v10_fill_from269_seed42", "exp315": "exp315_v10_color1408_seed42"}
COLS, ROWS, CELL = 8, 6, 190


def iou(a, b):
    lt, rb = np.maximum(a[:, None, :2], b[None, :, :2]), np.minimum(a[:, None, 2:], b[None, :, 2:])
    i = np.clip(rb - lt, 0, None).prod(2)
    return i / (np.prod(a[:, 2:] - a[:, :2], 1)[:, None] + np.prod(b[:, 2:] - b[:, :2], 1)[None] - i)


def main():
    s = importlib.util.spec_from_file_location("z74", ROOT / "scripts/74_zoom_browning_v10.py")
    z = importlib.util.module_from_spec(s)
    s.loader.exec_module(z)
    stems = [p.stem for p in sorted((ROOT / "data/yolo_v10/images/val").glob("*.jpg"))]
    gt = [g[k == 5].reshape(-1, 4) for g, k in pickle.load(open(CACHE / "gt_all.pkl", "rb"))]
    yes, amb, no = z.answers("val"), z.answers("val", "애매"), z.answers("val", "아님")
    P = {m: pickle.load(open(CACHE / f"{f}__t1408_none.pkl", "rb")) for m, f in MODELS.items()}
    items, rng, known_no = [], random.Random(0), 0
    for i, st in enumerate(stems):
        lab = np.concatenate([gt[i], *(np.array(d.get(st, []), float).reshape(-1, 4) for d in (yes, amb))])
        bad, mine = np.array(no.get(st, []), float).reshape(-1, 4), []
        for m in MODELS:
            x, c = P[m][i]
            for q, v in zip(x, c):
                q1 = q[None].astype(float)
                if v < .35 or (len(lab) and iou(q1, lab).max() >= .1):
                    continue
                if len(bad) and iou(q1, bad).max() >= .3:       # 이미 '아님' 판정
                    known_no += 1
                    continue
                same = next((o for o in mine if iou(q1, np.array([[o[k] for k in ("x1", "y1", "x2", "y2")]], float)).max() >= .3), None)
                if same:
                    same[m] = round(float(v), 3)
                else:
                    mine.append({"stem": st, **dict(zip(("x1", "y1", "x2", "y2"), (int(t) for t in q))), "exp306": "", "exp315": "", "source": "mark", m: round(float(v), 3)})
        items += mine
    gold = [(st, *b) for st, g in zip(stems, gt) for b in g if max(b[2] - b[0], b[3] - b[1]) < 60]
    for name, pool in (("check_yes", gold), ("check_no", [(st, *b) for st, v in no.items() for b in v])):
        items += [{**dict(zip(("stem", "x1", "y1", "x2", "y2"), (g[0], *(int(t) for t in g[1:])))), "exp306": "", "exp315": "", "source": name} for g in rng.sample(pool, 15)]
    rng.shuffle(items)
    OUT.mkdir(exist_ok=True)
    cells, need = [None] * len(items), {}
    for i, r in enumerate(items):
        r["no"] = i + 1
        need.setdefault(r["stem"], []).append(i)

    def draw(st):
        im = cv2.imread(str(ROOT / f"data/yolo_v10/images/val/{st}.jpg"))
        for i in need[st]:
            r = items[i]
            h = max(48, int(max(r["x2"] - r["x1"], r["y2"] - r["y1"]) * .8))
            x0 = min(max(0, (r["x1"] + r["x2"]) // 2 - h), im.shape[1] - 2 * h)
            y0 = min(max(0, (r["y1"] + r["y2"]) // 2 - h), im.shape[0] - 2 * h)
            f, c = CELL / (2 * h), cv2.resize(im[y0:y0 + 2 * h, x0:x0 + 2 * h], (CELL, CELL), interpolation=cv2.INTER_CUBIC)
            a, b = (int((r["x1"] - x0) * f) - 6, int((r["y1"] - y0) * f) - 6), (int((r["x2"] - x0) * f) + 6, int((r["y2"] - y0) * f) + 6)
            for p, q in ((a, (1, 1)), ((b[0], a[1]), (-1, 1)), ((a[0], b[1]), (1, -1)), (b, (-1, -1))):
                cv2.line(c, p, (p[0] + 7 * q[0], p[1]), (255, 0, 0), 1), cv2.line(c, p, (p[0], p[1] + 7 * q[1]), (255, 0, 0), 1)
            cv2.putText(c, str(r["no"]), (3, 15), 0, .5, (255, 255, 255), 3), cv2.putText(c, str(r["no"]), (3, 15), 0, .5, (0, 0, 200), 1)
            cells[i] = cv2.copyMakeBorder(c, 1, 1, 1, 1, cv2.BORDER_CONSTANT)

    with ThreadPoolExecutor(5) as ex:
        list(ex.map(draw, need))
    n = COLS * ROWS
    for p in range(0, len(cells), n):
        g = cells[p:p + n] + [np.zeros_like(cells[0])] * (n - len(cells[p:p + n]))
        cv2.imwrite(str(OUT / f"f{p // n + 1:02d}.jpg"), np.vstack([np.hstack(g[i:i + COLS]) for i in range(0, n, COLS)]), [cv2.IMWRITE_JPEG_QUALITY, 92])
    with open(R / "false_marks_v10_items.csv", "w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, ["no", "stem", "x1", "y1", "x2", "y2", "exp306", "exp315", "source"])
        w.writeheader(), w.writerows(items)
    print("판정할 곳", len(items), "화면", -(-len(items) // n), "· 이미 '아님'으로 판정된 표시", known_no)


if __name__ == "__main__":
    main()
