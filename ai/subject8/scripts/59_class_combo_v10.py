"""Class 마다 다른 모델 묶음을 쓰면 오르는지: 저장한 v10 Val 예측(56 · 58)으로 채점. 학습 · Test 없음.

    .venv/bin/python scripts/59_class_combo_v10.py
고른 조합이 우연인지 보려고, 사진을 5장씩 묶어 절반으로 고르고 나머지 절반으로 채점한다 (20번 반복 평균).
"""
import importlib.util
import pickle
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
_s = importlib.util.spec_from_file_location("b56", ROOT / "scripts/56_browning_search_v10.py")
b = importlib.util.module_from_spec(_s)
_s.loader.exec_module(b)
BASE = b.CACHE / "base"
NAMES = {0: "잎/종이", 1: "플라스틱", 2: "나뭇가지", 3: "벌레", 6: "파/고추"}
BROWN = 0.7218                      # 갈변은 지금 전담 6개 그대로
FAM = {"S": ["soup3_v6_cp3"], "S10": ["soup3cp3_ftsyn50"], "V8ep80": ["exp263", "exp264", "exp265"], "V8ft": ["exp266", "exp267", "exp268"],
       "cp3v8": ["exp250", "exp251", "exp252"], "cp3v8ft": ["exp253", "exp254", "exp255"], "S6": ["soup3_v6_seed"], "S2": ["soup2"],
       "box10": ["exp167", "exp168", "exp169"], "cp3": ["exp200", "exp201", "exp202"], "V81": ["exp275", "exp276", "exp277"], "ep80v6": ["exp183", "exp188", "exp189"]}
TILE = {"tO": ["exp269", "exp270", "exp271"], "tH": ["exp236", "exp237", "exp238"], "tS": ["soup3_v6_cp3"], "tN": ["exp293", "exp294", "exp295"]}
A4 = ("none", "h", "v", "hv")


def files(keys, view, flips):
    return [str(p) for f in flips for p in sorted(BASE.glob(f"*__{view}_{f}.pkl")) if any(k in p.name for k in keys)]


def recipes():
    f = lambda *n, fl=("none",): [x for k in n for x in files(FAM[k], 2240, fl)]  # noqa: E731
    t = lambda *n: [x for k in n for x in files(TILE[k], "t1408", ("none",))]      # noqa: E731
    r = {"지금 S": f("S")}
    r.update({k: f(k) for k in FAM if k != "S"})
    r.update({f"S+{k}": f("S", k) for k in FAM if k != "S"})
    r.update({"S 뒤집기4": f("S", fl=A4), "S+S10 뒤집기4": f("S", "S10", fl=A4), "S+V8 뒤집기4": f("S", "V8ep80", "V8ft", fl=A4),
              "S+S10+V8 뒤집기4": f("S", "S10", "V8ep80", "V8ft", fl=A4), "S+V8 둘": f("S", "V8ep80", "V8ft"), "V8 뒤집기4": f("V8ep80", "V8ft", fl=A4),
              "S+cp3v8 둘": f("S", "cp3v8", "cp3v8ft"), "S+v8 전부": f("S", "V8ep80", "V8ft", "cp3v8", "cp3v8ft"), "전부": f(*FAM)})
    r.update({k: t(k) for k in TILE})
    r.update({f"S+{k}": f("S") + t(k) for k in TILE})
    r["S 뒤집기4+tO+tH"] = f("S", fl=A4) + t("tO", "tH")
    return {k: v for k, v in r.items() if v}


def one(a):
    """(조합, Class, 합치기 기준) → 전체 점수와 사진 묶음별 재료"""
    lab, c, iou, src = a
    G = pickle.load(open(b.CACHE / "gt_all.pkl", "rb"))
    gts = [gb[gl == c] for gb, gl in G]
    S = []
    for f in src:
        S.append([(x[k == c], s[k == c]) for x, s, k in pickle.load(open(f, "rb"))])
    P = b.fuse(S, iou)
    return lab, c, iou, len(src), P, b.hits(P, gts), gts


def halves(n, rng):
    bl = rng.permutation(np.arange(0, n, 5))
    h = [np.concatenate([np.arange(i, min(i + 5, n)) for i in q]) for q in (bl[::2], bl[1::2])]
    return h


def per_class(c):
    R = [one((lab, c, iou, src)) for lab, src in recipes().items() for iou in (0.6, 0.7, 0.8)]
    ap = lambda r, idx=None: b.ap(r[5], r[4], r[6], idx)[0] if idx is None or sum(len(r[6][i]) for i in idx) else np.nan  # noqa: E731
    full = [ap(r) for r in R]
    base = next(i for i, r in enumerate(R) if r[0] == "지금 S" and r[2] == 0.7)
    rng, gain, pick = np.random.default_rng(0), [], []
    for _ in range(20):
        h = halves(len(R[0][6]), rng)
        for x, y in (h, h[::-1]):
            s = [ap(r, x) for r in R]
            if np.isnan(s[0]) or np.isnan(ap(R[base], y)):
                continue
            j = int(np.argmax(s))
            pick.append((R[j][0], R[j][2]))
            gain.append(ap(R[j], y) - ap(R[base], y))
    rows = [(r[0], r[2], r[3], v) for r, v in zip(R, full)]
    return c, full[base], rows, float(np.mean(gain)), pick


if __name__ == "__main__":
    with ProcessPoolExecutor(5) as ex:
        out = list(ex.map(per_class, NAMES))
    pickle.dump(out, open(b.CACHE / "class_combo.pkl", "wb"))
    now, best, honest = [], [], []
    for c, v, rows, gain, pick in out:
        rows.sort(key=lambda r: -r[3])
        print(f"\n[{NAMES[c]}] 지금 {v:.4f} · 고른 조합의 실제 이득(나머지 절반) {gain:+.4f}")
        for lab, iou, n, s in rows[:7]:
            print(f"   {lab:18s} 합치기 {iou} 예측 {n:2d}개  {s:.4f} ({s - v:+.4f})")
        now.append(v), best.append(rows[0][3]), honest.append(v + gain)
    f = lambda x: (sum(x) + BROWN) / 6  # noqa: E731
    print(f"\n전체: 지금 {f(now):.4f} · Class 마다 최고를 고르면 {f(best):.4f} · 우연을 뺀 기대값 {f(honest):.4f}")
    # Class 를 따로 고르지 않고 모든 Class 에 같은 조합을 쓸 때
    tab = {}
    for c, v, rows, _, _ in out:
        for lab, iou, n, s in rows:
            tab.setdefault((lab, iou, n), []).append(s)
    for k, s in sorted(tab.items(), key=lambda z: -sum(z[1]))[:10]:
        print(f"  같은 조합 {k[0]:18s} 합치기 {k[1]} 예측 {k[2]:2d}개  전체 {f(s):.4f}  " + " ".join(f"{x:.3f}" for x in s))
