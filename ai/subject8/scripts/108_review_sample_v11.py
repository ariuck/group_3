"""kimchi_v11 Test 갈변 라벨을 사람이 마지막으로 확인하는 화면. 출처를 가린 60곳만 본다.

    .venv/bin/python scripts/108_review_sample_v11.py            → data/review_v11/index.html (회사 사진이 들어 있어 Git 에 올리지 않는다)
    .venv/bin/python scripts/108_review_sample_v11.py score 받은파일.csv
네 묶음에서 무작위로 15곳씩: 둘 다 갈변 · AI 만 갈변 · 사람(5명 다수결)만 갈변 · 둘 다 갈변이라고 하지 않음(AI 애매)
"""
import base64
import csv
import json
import random
import sys
from collections import Counter
from pathlib import Path

import cv2
import numpy as np

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "data/review_v11"
KINDS = ("둘 다 갈변", "AI 만 갈변", "사람만 갈변", "AI 애매")


def rows(f):
    return list(csv.DictReader(open(f, encoding="utf-8-sig")))


def near(a, b):
    """겹치거나 중심이 12px 안이면 같은 곳으로 본다"""
    w, h = min(a[2], b[2]) - max(a[0], b[0]), min(a[3], b[3]) - max(a[1], b[1])
    return w > 0 and h > 0 or abs(a[0] + a[2] - b[0] - b[2]) + abs(a[1] + a[3] - b[1] - b[3]) < 24


def crop(im, b, half, size):
    x, y = int((b[0] + b[2]) / 2), int((b[1] + b[3]) / 2)
    z = cv2.copyMakeBorder(im, half, half, half, half, cv2.BORDER_CONSTANT)[y:y + 2 * half, x:x + 2 * half]
    k = size / (2 * half)
    z = cv2.resize(z, (size, size), interpolation=cv2.INTER_CUBIC)
    p = [int((v - o + half) * k) for v, o in zip(b, (x, y, x, y))]
    cv2.rectangle(z, (p[0] - 6, p[1] - 6), (p[2] + 6, p[3] + 6), (255, 0, 0), 1)
    return "data:image/jpeg;base64," + base64.b64encode(cv2.imencode(".jpg", z)[1]).decode()


def build():
    xy = lambda r: [float(r[k]) for k in ("x1", "y1", "x2", "y2")]  # noqa: E731
    ai, hu = {}, {}
    for r in rows(ROOT / "manifests/kimchi_v11/browning_labels.csv"):
        if r["split"] == "test" and r["label"] != "겹침":
            ai.setdefault(r["stem"], []).append((xy(r), "애매" if r["label"] == "애매" else "갈변"))
    test = {p.stem for p in (ROOT / "data/yolo_v10/images/test").glob("*.jpg")}
    for r in rows(ROOT / "manifests/kimchi_v11_draft/browning_labels.csv"):
        if r["stem"] in test and r["kind"] == "갈변":
            hu.setdefault(r["stem"], []).append(xy(r))
    pool = {k: [] for k in KINDS}
    for s in sorted(test):
        A, H = ai.get(s, []), hu.get(s, [])
        for b, lab in A:
            h = any(near(b, q) for q in H)
            if lab == "갈변":
                pool[KINDS[0] if h else KINDS[1]].append((s, b))
            elif not h:
                pool[KINDS[3]].append((s, b))
        pool[KINDS[2]] += [(s, b) for b in H if not any(near(b, q) and lab == "갈변" for q, lab in A)]
    print({k: len(v) for k, v in pool.items()})
    rng = random.Random(108)
    items = [(k, *z) for k in KINDS for z in rng.sample(pool[k], 15)]
    rng.shuffle(items)
    OUT.mkdir(parents=True, exist_ok=True)
    with open(OUT / "key.csv", "w", encoding="utf-8-sig", newline="") as f:
        w = csv.writer(f)
        w.writerow(["no", "kind", "stem", "x1", "y1", "x2", "y2"])
        w.writerows([i + 1, k, s, *(round(v, 1) for v in b)] for i, (k, s, b) in enumerate(items))
    cards = []
    for k, s, b in items:
        im = cv2.imread(str(ROOT / f"data/yolo_v10/images/test/{s}.jpg"))
        half = max(40, int(max(b[2] - b[0], b[3] - b[1])))
        cards.append([crop(im, b, half, 420), crop(im, b, max(300, 2 * half), 420)])
    page = (ROOT / "scripts/108_review_sample_v11.html").read_text(encoding="utf-8")
    (OUT / "index.html").write_text(page.replace("/*DATA*/[]", json.dumps(cards)), encoding="utf-8")
    print(OUT / "index.html", len(cards), "곳")


def score(f):
    ans, C = {r["no"]: r["answer"] for r in rows(f)}, {}
    for r in rows(OUT / "key.csv"):
        C.setdefault(r["kind"], Counter())[ans.get(r["no"], "") or "안 봄"] += 1
    for k in KINDS:
        print(k, dict(C[k]))


if __name__ == "__main__":
    score(sys.argv[2]) if sys.argv[1:2] == ["score"] else build()
