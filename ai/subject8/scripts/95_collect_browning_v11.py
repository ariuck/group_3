"""지금까지 판정한 갈변을 한 목록으로 모은다 (사람이 새로 볼 것 없음). 사진 · 모델 · Bridge 는 읽지 않는다.

    .venv/bin/python scripts/95_collect_browning_v11.py     → manifests/kimchi_v11_draft/browning_labels.csv
Train · Val: v10 라벨 + Claude 판정(모델 후보 scripts/67 · 색 후보 78 · 81 · 틀린 표시 83 · 라벨 없는 표시 88). Test: 5명 중 3명 이상의 판정.
kind = 갈변 | 애매. 먼저 넣은 것과 겹치면(IoU 0.3 이상 또는 가운데가 안에 있음) 넣지 않는다. 갈변을 먼저, 애매를 나중에 넣는다.
"""
import collections
import csv
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
R, OUT, W, H = ROOT / "reports/06_browning", ROOT / "manifests/kimchi_v11_draft", 4848, 2704
rows = lambda p: list(csv.DictReader(open(p, encoding="utf-8-sig")))  # noqa: E731
box = lambda r: tuple(float(r[k]) for k in ("x1", "y1", "x2", "y2"))  # noqa: E731


def same(a, b):
    w, h = min(a[2], b[2]) - max(a[0], b[0]), min(a[3], b[3]) - max(a[1], b[1])
    if w <= 0 or h <= 0:
        return False
    i, sa, sb = w * h, (a[2] - a[0]) * (a[3] - a[1]), (b[2] - b[0]) * (b[3] - b[1])
    inside = lambda p, q: q[0] <= (p[0] + p[2]) / 2 <= q[2] and q[1] <= (p[1] + p[3]) / 2 <= q[3]  # noqa: E731
    return i / (sa + sb - i) >= .3 or inside(a, b) or inside(b, a)


def main():
    F = {r["stem"]: r for r in rows(OUT / "folds.csv")}
    L = []           # (stem, 판정, 출처, 박스)
    for s, r in F.items():
        if r["v10_split"] == "test":
            continue
        p = ROOT / f"data/yolo_v10/labels/{r['v10_split']}/{s}.txt"
        for q in (x.split() for x in p.read_text().splitlines() if x.strip()) if p.is_file() else []:
            if q[0] == "5":
                x, y, w, h = (float(v) for v in q[1:])
                L.append((s, "갈변", "v10", ((x - w / 2) * W, (y - h / 2) * H, (x + w / 2) * W, (y + h / 2) * H)))
    L += [(r["stem"], r["answer"], "모델 후보", box(r)) for r in rows(R / "missing_review_v10/answers_claude.csv")]
    L += [(r["stem"], "갈변", "색 후보", box(r)) for r in rows(R / "color_boxes_refined_v10.csv")]
    L += [(r["stem"], r["answer"], "색 후보", (float(r["x1"]) - 2, float(r["y1"]) - 2, float(r["x2"]) + 1, float(r["y2"]) + 1)) for r in rows(R / "color_review_v10_answers.csv") if r["source"] == "new"]
    for f, tag in (("false_marks_v10_answers", "틀린 표시"), ("train_marks_v10_answers", "라벨 없는 표시")):
        L += [(r["stem"], r["answer"], tag, box(r)) for r in rows(R / f"{f}.csv") if r["source"] == "mark"]
    for i, a in zip(rows(R / "test_review_v10/items.csv"), rows(R / "test_review_v10/answers.csv")):
        assert i["no"] == a["no"]
        v = list(a.values())[1:]
        L.append((i["stem"], "갈변" if v.count("갈변") >= 3 else "아님" if v.count("아님") >= 3 else "애매", "Test 5명 판정", box(i)))
    keep = collections.defaultdict(list)
    for kind in ("갈변", "애매"):
        for s, k, src, b in L:
            if k == kind and not any(same(b, o[2]) for o in keep[s]):
                keep[s].append((k, src, b))
    assert set(keep) <= set(F), "목록에 없는 사진"
    with open(OUT / "browning_labels.csv", "w", encoding="utf-8-sig", newline="") as f:
        w = csv.writer(f)
        w.writerow(["stem", "kind", "source", "x1", "y1", "x2", "y2"])
        w.writerows([s, k, src, *[round(v, 1) for v in b]] for s in sorted(keep) for k, src, b in keep[s])
    print("구분 | 배추 사진 | 갈변 | 장당 | 중앙값 | 15px 미만 | 100px 이상 | 애매 | 갈변 없는 사진")
    for col in ("v10_split", "fold"):
        for v in sorted({r[col] for r in F.values()}):
            S = [s for s, r in F.items() if r[col] == v and r["capture_group"] != "G17"]
            if not S:
                continue
            z = np.array([max(b[2] - b[0], b[3] - b[1]) for s in S for k, _, b in keep[s] if k == "갈변"])
            print(f"{v} | {len(S)} | {len(z)} | {len(z) / len(S):.2f} | {np.median(z):.0f}px | {(z < 15).mean():.0%} | {(z >= 100).mean():.0%} | {sum(k == '애매' for s in S for k, *_ in keep[s])} | {sum(not any(k == '갈변' for k, *_ in keep[s]) for s in S)}")
    print("출처", dict(collections.Counter((src, k) for v in keep.values() for k, src, _ in v)))


if __name__ == "__main__":
    sys.exit(main())
