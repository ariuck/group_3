"""색으로 찾은 새 후보를 눈으로 판정할 화면을 만든다. 판정의 정확도를 재려고 사람 라벨 갈변 30곳 · 이전 판정 '아님' 30곳을 출처를 숨기고 섞는다.

    .venv/bin/python scripts/77_color_review_sheets_v10.py   → data/yolo_v10_cache/color_review/*.jpg, reports/06_browning/color_review_v10_items.csv
"""
import csv
import importlib.util
import random
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import cv2
import numpy as np

ROOT = Path(__file__).resolve().parents[1]
R, OUT = ROOT / "reports/06_browning", ROOT / "data/yolo_v10_cache/color_review"
s = importlib.util.spec_from_file_location("c75", ROOT / "scripts/75_color_candidates_v10.py")
c75 = importlib.util.module_from_spec(s)
s.loader.exec_module(c75)
COLS, ROWS, CELL, HALF = 7, 5, 220, 55


def merge(rows, gap=12):
    """같은 사진에서 12px 안에 붙은 후보는 한 곳으로 합친다"""
    out = []
    for r in rows:
        for o in out:
            if o["x1"] - gap < r["x2"] and r["x1"] - gap < o["x2"] and o["y1"] - gap < r["y2"] and r["y1"] - gap < o["y2"]:
                o.update(x1=min(o["x1"], r["x1"]), y1=min(o["y1"], r["y1"]), x2=max(o["x2"], r["x2"]), y2=max(o["y2"], r["y2"]))
                break
        else:
            out.append(dict(r))
    return out


def main():
    rng, by = random.Random(0), {}
    for r in csv.DictReader(open(R / "color_candidates_v10.csv", encoding="utf-8-sig")):
        by.setdefault((r["split"], r["stem"]), []).append({**r, **{k: int(r[k]) for k in ("x1", "y1", "x2", "y2")}})
    items = [{**o, "source": "new"} for v in by.values() for o in merge(v)]
    gold = []
    for p in sorted((ROOT / "data/yolo_v10/labels/train").glob("*.txt")):
        c, xy = c75.labels("train", p.stem)
        gold += [("train", p.stem, *map(int, b)) for k, b in zip(c, xy) if k == 5 and max(b[2] - b[0], b[3] - b[1]) < 60]
    no = [(r["split"], r["stem"], *(int(float(r[k])) for k in ("x1", "y1", "x2", "y2"))) for r in
          csv.DictReader(open(R / "missing_review_v10/answers_claude.csv", encoding="utf-8-sig")) if r["answer"] == "아님"]
    for name, pool in (("check_yes", gold), ("check_no", no)):
        items += [dict(zip(("split", "stem", "x1", "y1", "x2", "y2"), g), score="", source=name) for g in rng.sample(pool, 30)]
    rng.shuffle(items)
    OUT.mkdir(exist_ok=True)
    cells, need = [None] * len(items), {}
    for i, r in enumerate(items):
        r["no"] = i + 1
        need.setdefault((r["split"], r["stem"]), []).append(i)

    def draw(k):
        im = cv2.imread(str(ROOT / f"data/yolo_v10/images/{k[0]}/{k[1]}.jpg"))
        for i in need[k]:
            r = items[i]
            x, y = (r["x1"] + r["x2"]) // 2, (r["y1"] + r["y2"]) // 2
            h = max(HALF, int(max(r["x2"] - r["x1"], r["y2"] - r["y1"]) * .8))
            x0, y0 = min(max(0, x - h), im.shape[1] - 2 * h), min(max(0, y - h), im.shape[0] - 2 * h)
            f, c = CELL / (2 * h), None
            c = cv2.resize(im[y0:y0 + 2 * h, x0:x0 + 2 * h], (CELL, CELL), interpolation=cv2.INTER_CUBIC)
            a, b = (int((r["x1"] - x0) * f) - 6, int((r["y1"] - y0) * f) - 6), (int((r["x2"] - x0) * f) + 6, int((r["y2"] - y0) * f) + 6)
            for p, q in ((a, (1, 1)), ((b[0], a[1]), (-1, 1)), ((a[0], b[1]), (1, -1)), (b, (-1, -1))):   # 모서리만 그려 가리지 않게
                cv2.line(c, p, (p[0] + 8 * q[0], p[1]), (255, 0, 0), 1), cv2.line(c, p, (p[0], p[1] + 8 * q[1]), (255, 0, 0), 1)
            cv2.putText(c, str(r["no"]), (3, 16), 0, .5, (255, 255, 255), 3), cv2.putText(c, str(r["no"]), (3, 16), 0, .5, (0, 0, 200), 1)
            cells[i] = cv2.copyMakeBorder(c, 1, 1, 1, 1, cv2.BORDER_CONSTANT)

    with ThreadPoolExecutor(5) as ex:
        list(ex.map(draw, need))
    n = COLS * ROWS
    for p in range(0, len(cells), n):
        g = cells[p:p + n] + [np.zeros_like(cells[0])] * (n - len(cells[p:p + n]))
        cv2.imwrite(str(OUT / f"s{p // n + 1:02d}.jpg"), np.vstack([np.hstack(g[i:i + COLS]) for i in range(0, n, COLS)]), [cv2.IMWRITE_JPEG_QUALITY, 92])
    with open(R / "color_review_v10_items.csv", "w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, ["no", "split", "stem", "x1", "y1", "x2", "y2", "score", "source"])
        w.writeheader(), w.writerows(items)
    print("판정할 곳", len(items), {t: sum(r["split"] == t and r["source"] == "new" for r in items) for t in ("train", "val")}, "화면", -(-len(items) // n))


if __name__ == "__main__":
    main()
