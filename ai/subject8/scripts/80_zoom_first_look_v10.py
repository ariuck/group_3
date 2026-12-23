"""새 라벨로 학습한 모델(확대 · 확대하지 않은 대조군)을 끝나는 대로 확장 Val 로 채점한다 (scripts/74 eval 과 같은 라벨 · 같은 방법). Test 는 읽지 않는다.

    .venv/bin/python scripts/80_zoom_first_look_v10.py <실행 이름> ...
"""
import csv
import importlib.util
import pickle
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
s = importlib.util.spec_from_file_location("z74", ROOT / "scripts/74_zoom_browning_v10.py")
z = importlib.util.module_from_spec(s)
s.loader.exec_module(z)
b, m68 = z.load("b56", "56_browning_search_v10.py"), z.m68
b.VIEWS["t704z"] = (z.Z, 0)
plain = b.windows
b.windows = lambda w, h, t, k: plain(w, h, t, k) if t != z.Z else [(int(x), int(y)) for y in np.linspace(0, h - z.Z, 5).round() for x in np.linspace(0, w - z.Z, 8).round()]
names = sys.argv[1:]
VIEW = {n: "t704z" if "zoom704" in n else "t1408" for n in names}
for n in names:
    b.cache(VIEW[n], [n], ["none"])
get = lambda n, v="t1408": pickle.load(open(b.CACHE / f"{n}__{v}_none.pkl", "rb"))  # noqa: E731
stems = [p.stem for p in sorted((b.VAL / "images/val").glob("*.jpg"))]
G0 = [g[k == 5].astype(np.float32) for g, k in pickle.load(open(b.CACHE / "gt_all.pkl", "rb"))]
add, amb = z.answers("val"), z.answers("val", "애매")
arr = lambda d, k: np.array(d.get(k, []), np.float32).reshape(-1, 4)  # noqa: E731
G = [np.concatenate([g, arr(add, k)]) for g, k in zip(G0, stems)]


# 라벨 없는 표시를 판정한 결과(scripts/82 · 83). 갈변 · 애매로 판정한 곳은 맞음으로도 틀림으로도 세지 않는다 (정답에 넣으면 그 모델 박스가 정답이 되어 유리해진다)
skip = {k: list(v) for k, v in amb.items()}
for q in csv.DictReader(open(ROOT / "reports/06_browning/false_marks_v10_answers.csv", encoding="utf-8-sig")):
    if q["source"] == "mark" and q["answer"] != "아님":
        skip.setdefault(q["stem"], []).append([float(q[k]) for k in ("x1", "y1", "x2", "y2")])


def iou(p, q):
    import torch
    from torchvision.ops import box_iou
    return box_iou(torch.tensor(p), torch.tensor(q)).numpy()


def cut(P, small):
    return [(x[k], c[k]) for x, c in P for k in [((x[:, 2:] - x[:, :2]).max(1) < z.SMALL if len(x) else np.zeros(0, bool)) == small]]


def join(A, B):
    return [(np.concatenate([x, y]), np.concatenate([c, d])) for (x, c), (y, d) in zip(A, B)]


def show(name, P):
    def keep(ignore):
        Q = []
        for (x, c), g, k in zip(P, G, stems):
            a = arr(ignore, k)
            d = (iou(x, a).max(1) > .1) & ((iou(x, g).max(1) if len(g) else np.zeros(len(x))) < .5) if len(a) and len(x) else np.zeros(len(x), bool)
            o = np.argsort(-c[~d])
            Q.append((x[~d][o], c[~d][o]))
        return Q
    Q, S = keep(amb), keep(skip)
    P = [(x[o], c[o]) for x, c in P for o in [np.argsort(-c)]]
    e, f, o = b.ap(b.hits(Q, G), Q, G), b.ap(b.hits(S, G), S, G), b.ap(b.hits(P, G0), P, G0)
    print(f"{name}: 확장 Val {e[0]:.4f} / mAP50 {e[1]:.4f} · 판정한 표시를 뺀 확장 Val {f[0]:.4f} / mAP50 {f[1]:.4f} · 원래 Val {o[0]:.4f} · 전체 {(m68.OTHERS + o[0]) / 6:.4f}", flush=True)


old, fill = [get(n) for n in m68.OLD], [get(n) for n in m68.NEW]
V3 = b.fuse(old + fill, .7)
show("ens_v10_3", V3)
for n in [m68.NEW[0]] + names:
    show(n[:6] + " 단독", get(n) if VIEW.get(n) != "t704z" else join(cut(get(n, VIEW[n]), True), cut(V3, False)))
for k in (1, 2, 4):     # 새 모델의 몫을 늘려 합치기 (같은 모델을 k 번 넣음)
    show(f"ens_v10_3 + 새 모델 ×{k}", join(b.fuse([cut(q, True) for q in old + fill + [get(n, VIEW[n]) for n in names] * k], .7), cut(V3, False)))
    show(f"채움 6개 + 새 모델 ×{k}", join(b.fuse([cut(q, True) for q in fill + [get(n, VIEW[n]) for n in names] * k], .7), cut(V3, False)))
