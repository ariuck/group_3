"""사진 단위 판정 (v10 Val 104장, 예측 캐시). 판정 기준은 조합 A 와 같음: 갈변 0.35 · 나머지 0.25.
정상 조각: Val 사진을 1408 조각(4x2)으로 나눠 라벨이 하나도 걸치지 않은 조각만 '정상 김치'로 보고, 그 안에 예측이 하나라도 뜨면 오검출."""
import sys
from score import *
from v10_rescore import C, S, H, O
THR = {0: .25, 1: .25, 2: .25, 3: .25, 5: .35, 6: .25}
W_, H_, T = 4848, 2704, 1408
xs = np.linspace(0, W_-T, 4).round().astype(int); ys = np.linspace(0, H_-T, 2).round().astype(int)
WIN = [(x, y, x+T, y+T) for y in ys for x in xs]
def inside(b, w): return not (b[2] <= w[0] or b[0] >= w[2] or b[3] <= w[1] or b[1] >= w[3])
def photo(preds):
    G = gts(); n = len(G); res = {}
    has = [{int(c) for c in gl} for gb, gl in G]
    det = [{int(c) for b, q, c in zip(*p) if q >= THR.get(int(c), 1)} for p in preds]
    per = {}
    for c in (0, 1, 2, 3, 5, 6):
        pos = [i for i in range(n) if c in has[i]]; neg = [i for i in range(n) if c not in has[i]]
        tp = sum(c in det[i] for i in pos); fp = sum(c in det[i] for i in neg)
        per[c] = ((tp + len(neg) - fp) / n, tp, len(pos), fp, len(neg))
    exact = sum(det[i] == has[i] for i in range(n)) / n
    ng = sum(bool(det[i]) for i in range(n)) / n
    nw = fa = 0
    for (gb, gl), (b, q, c) in zip(G, preds):
        for w in WIN:
            if any(inside(g, w) for g in gb): continue
            nw += 1; fa += any(qq >= THR.get(int(cc), 1) and inside(bb, w) for bb, qq, cc in zip(b, q, c))
    return per, exact, ng, nw, fa
rows = [("D + WBF 0.8 (v10 최고)", C(S,FLIPS,H+O,0.8)), ("A 석범 조합 (ens_v8)", C(S,FLIPS,H)), ("B 전담=exp269~271", C(S,FLIPS,O)),
        ("중간: 뒤집기 없음 + 전담 6", C(S,("none",),H+O)), ("빠른: 평균 모델 1 + 전담 1", C(S[:1],("none",),H[:1]))]
import json
out = []
for lab, r in rows:
    per, exact, ng, nw, fa = photo(fuse(r))
    avg = np.mean([v[0] for v in per.values()])
    out.append([lab, f"{ng:.1%}", f"{avg:.1%}", f"{exact:.1%}", f"{per[5][0]:.1%}", f"{per[5][1]}/{per[5][2]}", f"{per[5][3]}/{per[5][4]}",
                f"{per[0][0]:.1%}", f"{per[1][0]:.1%}", f"{per[2][0]:.1%}", f"{per[3][0]:.1%}", f"{per[6][0]:.1%}", f"{fa}/{nw} ({fa/max(nw,1):.1%})",
                " · ".join(f"{NAMES[c][:5]} {per[c][1]}/{per[c][2]}" for c in (0,1,2,3,6))])
    print(out[-1], flush=True)
json.dump(out, open("v10_photo.json", "w"), ensure_ascii=False)
