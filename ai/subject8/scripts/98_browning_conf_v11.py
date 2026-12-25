"""갈변 확신도 기준을 확장 Val 에서 고른다. 저장한 예측만 쓰고(CPU) Test 는 읽지 않는다.

    CUDA_VISIBLE_DEVICES= .venv/bin/python scripts/98_browning_conf_v11.py   → reports/06_browning/conf_v11.csv
고르는 규칙(G12 점수를 보기 전에 정함, 2026-12-24): 0.05 간격 중 F1 이 가장 높은 값. 차이가 0.005 안이면 틀린 표시가 적은 높은 값.
틀린 표시: 갈변 · 애매로 판정한 곳은 세지 않는다. 확장 Val 라벨 일부는 모델이 찾은 후보를 Claude 가 판정한 것이라 실제보다 후한 값이다.
"""
import contextlib
import csv
import importlib.util
import io
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.argv = sys.argv[:1]
s = importlib.util.spec_from_file_location("z80", ROOT / "scripts/80_zoom_first_look_v10.py")
z = importlib.util.module_from_spec(s)
with contextlib.redirect_stdout(io.StringIO()):
    s.loader.exec_module(z)
OLD, FILL, N = z.m68.OLD, z.m68.NEW, sum(map(len, z.G))
name = lambda n, tag, o: f"exp{n}_v10_{tag}_from{o[3:6]}_{o.split('_')[-1]}"  # noqa: E731
CTRL = [name(n, "cleankeep", o) for n, o in zip((333, 335, 336, 337, 338, 339), OLD)]
G12 = [name(340 + i, "g12front", o) for i, o in enumerate(OLD)]
SETS = {"ens_v10_2 갈변 6개": OLD, "ens_v10_3 갈변 12개": OLD + FILL, "12개 + 어제 6개": OLD + FILL + CTRL, "12개 + G12 6개": OLD + FILL + G12}


def count(P, t):
    tp = fp = 0
    for (x, c), g, k in zip(P, z.G, z.stems):
        o = np.argsort(-c)
        x, a, used = x[o][c[o] >= t], z.arr(z.skip, k), set()
        v = z.iou(x, g) if len(g) and len(x) else np.zeros((len(x), 1))
        w = z.iou(x, a).max(1) if len(a) and len(x) else np.zeros(len(x))
        for i in range(len(x)):
            j = int(v[i].argmax())
            if v[i, j] >= .5 and j not in used:
                used.add(j)
                tp += 1
            elif w[i] <= .1:
                fp += 1
    return tp, fp


out = []
for n, models in SETS.items():
    if not all((z.b.CACHE / f"{m}__t1408_none.pkl").is_file() for m in models):
        print(n, ": 예측이 아직 없어 건너뜀")
        continue
    P, R = z.b.fuse([z.get(m) for m in models], .7), []
    for t in np.arange(.5, .04, -.05).round(2):
        tp, fp = count(P, t)
        R.append({"조합": n, "확신도 기준": t, "찾음": tp, "전체": N, "틀린 표시": fp, "정밀도": round(tp / max(1, tp + fp), 3), "재현율": round(tp / N, 3), "F1": round(2 * tp / (tp + fp + N), 3)})
    best = next(r for r in R if r["F1"] >= max(q["F1"] for q in R) - .005)
    out += [{**r, "고름": "O" if r is best else ""} for r in R]
    print(n, "→", best)
with open(ROOT / "reports/06_browning/conf_v11.csv", "w", encoding="utf-8-sig", newline="") as f:
    w = csv.DictWriter(f, out[0])
    w.writeheader(), w.writerows(out)
