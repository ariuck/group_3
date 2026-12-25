"""kimchi_v11 초안: 촬영 묶음 단위 3조 나누기.

    .venv/bin/python scripts/92_folds_v11.py     → manifests/kimchi_v11_draft/folds.csv
Bridge(56장)는 목록에서 빼고 사진 · 라벨을 읽지 않는다. 지금 데이터 폴더(yolo_v10)는 바꾸지 않는다.
조는 지금 v10 라벨로 맞춘 초안이다. 갈변 라벨을 다시 달면 같은 규칙으로 다시 계산한다.
"""
import csv
import itertools
import os
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
os.chdir(ROOT)
OUT, DATA = ROOT / "manifests/kimchi_v11_draft", ROOT / "data/yolo_v10"
W, H, K = 4848, 2704, 3
TRAIN_ONLY, BLOCK = "G17", "G00"      # G17 = 배추 없는 이물 단독 사진(시험에 쓰지 않음) · G00 = 파/고추가 거의 이 묶음에만 있어 시간 순서로 3등분하는 예외
COLS = ["사진", "잎/종이", "플라스틱", "나뭇가지", "벌레", "갈변 15px 미만", "갈변 15~99px", "갈변 100px 이상"]
WEIGHT = np.array([1, .5, 1, 1, 1, 1, 2, .25])   # 큰 갈변은 거의 G09 에만 있어 맞출 수 없으므로 비중을 낮춘다


def photos():
    """[(stem, 묶음, 지금 split, 특징 8개)]. Bridge 제외"""
    out = []
    for r in csv.DictReader(open(ROOT / "manifests/split_manifest_v6.csv", encoding="utf-8-sig")):
        if r["split"] not in ("train", "val", "test"):
            continue
        stem, f = Path(r["이미지 파일명"]).stem, np.zeros(8)
        f[0] = 1
        p = DATA / "labels" / r["split"] / f"{stem}.txt"
        for q in (s.split() for s in p.read_text().splitlines() if s.strip()) if p.is_file() else []:
            c = int(q[0])
            if c < 4:
                f[1 + c] += 1
            elif c == 5:
                z = max(float(q[3]) * W, float(q[4]) * H)
                f[5 if z < 15 else 6 if z < 100 else 7] += 1
        out.append((stem, r["capture_group"], r["split"], f))
    return sorted(out, key=lambda r: r[0])


def folds():
    P = photos()
    names = sorted({g for _, g, _, _ in P} - {TRAIN_ONLY, BLOCK})
    F = np.array([sum(f for _, g, _, f in P if g == n) for n in names])
    block = [r[0] for r in P if r[1] == BLOCK]
    blocks = {s: k for k, part in enumerate(np.array_split(block, K)) for s in part}
    fixed = np.array([sum((f for s, _, _, f in P if blocks.get(s) == k), np.zeros(8)) for k in range(K)])
    goal = (F.sum(0) + fixed.sum(0)) / K
    best = (np.inf, None)
    combos = np.array(list(itertools.product(range(K), repeat=len(names) - 1)), np.int8)   # 첫 묶음은 0조로 고정 (조 번호만 바뀐 같은 답 제외)
    for part in np.array_split(combos, 200):
        a = np.column_stack([np.zeros(len(part), np.int8), part])
        tot = np.stack([(a == k).astype(float) @ F for k in range(K)], 1) + fixed
        cost = (np.abs(tot - goal) / np.maximum(goal, 1) * WEIGHT).sum((1, 2))
        cost[a[:, names.index("G09")] == a[:, names.index("G12")]] = np.inf      # 큰 갈변(G09)과 작은 갈변(G12)이 함께 빠지면 배울 갈변이 거의 남지 않는다
        i = int(cost.argmin())
        if cost[i] < best[0]:
            best = (float(cost[i]), a[i].copy())
    fold = dict(zip(names, best[1]))
    OUT.mkdir(parents=True, exist_ok=True)
    rows = [[s, g, sp, "항상 Train" if g == TRAIN_ONLY else int(blocks[s] if g == BLOCK else fold[g]) + 1] for s, g, sp, _ in P]
    with open(OUT / "folds.csv", "w", encoding="utf-8-sig", newline="") as fp:
        w = csv.writer(fp)
        w.writerow(["stem", "capture_group", "v10_split", "fold"]), w.writerows(rows)
    print("조 | 묶음 | " + " | ".join(COLS))
    for k in range(K):
        t = sum(f for (s, g, _, f), r in zip(P, rows) if r[3] == k + 1)
        print(k + 1, "|", " ".join(n for n in names if fold[n] == k), "+ G00 일부 |", " | ".join(str(int(v)) for v in t))
    print("항상 Train | G17 |", int(sum(r[3] == "항상 Train" for r in rows)), "장 · 합계", len(rows))
    bad = {g for g in names if len({r[3] for r in rows if r[1] == g}) != 1}
    assert not bad and len(rows) == 844, bad


if __name__ == "__main__":
    folds()
