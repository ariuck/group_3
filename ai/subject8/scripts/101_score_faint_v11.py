"""애매 라벨까지 넣은 갈변 모델(scripts/100)을 Val 로 고르고 Test 정답 세 가지로 채점한다.

    .venv/bin/python scripts/101_score_faint_v11.py   → reports/06_browning/faint_v11.csv
고르는 규칙 (결과를 보기 전에 정함, 2026-12-24): 아래 후보 중 '넓은 Val'(갈변 + 애매를 모두 갈변으로) mAP50-95 가 가장 높은 조합 하나. Test 점수로 고르지 않는다.
Test 정답: ① 공식 229곳 ② 5명 다수결 298곳 ③ ② + 라벨이 없던 모델 표시를 Claude 가 출처를 가리고 판정해 채운 것(test_fill_v11.csv).
③ 은 모델이 찾은 곳에서 나온 후보라 모델에 유리하고, 박스도 모델 박스라 mAP50-95 가 후하다. 사람 확인 전이다. ② · ③ 은 모두 참고 점수다.
"""
import csv
import importlib.util
import os
import pickle
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
os.chdir(ROOT)


def load(n, f):
    s = importlib.util.spec_from_file_location(n, ROOT / "scripts" / f)
    m = importlib.util.module_from_spec(s)
    s.loader.exec_module(m)
    return m


sys.argv = ["x"]
f100, b = load("m100", "100_faint_browning_v11.py"), load("b56", "56_browning_search_v10.py")
rows = lambda p: list(csv.DictReader(open(ROOT / p, encoding="utf-8-sig")))  # noqa: E731
OLD, CLEAN, FAINT = f100.c.OLD6, f100.START, f100.NEW
m68 = load("m68x", "68_fill_browning_labels_v10.py")
SETS = {"공식 ens_v10_2 6개": m68.OLD, "ens_v10_3 12개": m68.OLD + m68.NEW, "clean 6개": CLEAN, "faint 6개": FAINT, "clean 6 + faint 6": CLEAN + FAINT, "채움 6 + clean 6 + faint 6": m68.NEW + CLEAN + FAINT}
CAND = ["clean 6개", "faint 6개", "clean 6 + faint 6", "채움 6 + clean 6 + faint 6"]
NEED = list(dict.fromkeys(n for v in SETS.values() for n in v))


def predict(split):
    """원본 사진을 1408 조각으로 본 모델별 갈변 후보. 저장해 두고 다시 쓴다"""
    import cv2
    from ultralytics.nn.tasks import load_checkpoint
    p = b.CACHE / f"faint_{split}.pkl"
    P = pickle.load(open(p, "rb")) if p.exists() else {}
    files, todo = sorted((ROOT / f"data/yolo_v10/images/{split}").glob("*.jpg")), [n for n in NEED if n not in P]
    if todo:
        reg = load("b57r", "57_label_rule_test_v10.py").t31.registry
        nets = {n: load_checkpoint(str(b.ROOT / reg.find_weight(n)), device="cpu")[0].float().fuse(verbose=False).eval().cuda() for n in todo}
        P.update({n: [] for n in todo})
        with ThreadPoolExecutor(3) as ex:
            for i in range(0, len(files), 6):
                for im in ex.map(lambda f: cv2.imread(str(f)), files[i:i + 6]):
                    for n in todo:
                        P[n].append(b.look(nets[n], im, "t1408", ["none"])["none"])
        pickle.dump(P, open(p, "wb"))
    return [f.stem for f in files], P


def iou(x, y):
    import torch
    from torchvision.ops import box_iou
    return box_iou(torch.tensor(x), torch.tensor(y)).numpy()


arr = lambda v: np.array(v, np.float32).reshape(-1, 4)  # noqa: E731
xy = lambda r: [float(r[k]) for k in ("x1", "y1", "x2", "y2")]  # noqa: E731


def score(P, G, A):
    Q = []
    for (x, c), g, a in zip(P, G, A):
        d = (iou(x, a).max(1) > .1) & ((iou(x, g).max(1) if len(g) else np.zeros(len(x))) < .5) if len(a) and len(x) else np.zeros(len(x), bool)
        x, c = x[~d], c[~d]
        o = np.argsort(-c)
        Q.append((x[o], c[o]))
    v = b.ap(b.hits(Q, G), Q, G)
    K = [(x[c >= .35], c[c >= .35]) for x, c in Q]
    tp = sum(int(h[:, 0].sum()) for h in b.hits(K, G))
    return round(float(v[0]), 4), round(float(v[1]), 4), f"{tp}/{sum(map(len, G))}", sum(len(x) for x, _ in K) - tp


def main():
    L, FILL = rows("manifests/kimchi_v11_draft/browning_labels.csv"), rows("reports/06_browning/test_fill_v11.csv")
    lab = lambda s, kind: [xy(r) for r in L if r["stem"] == s and r["kind"] in kind]  # noqa: E731
    fill = lambda s, a: [xy(r) for r in FILL if r["stem"] == s and r["source"] == "model" and r["claude"] == a]  # noqa: E731
    vs, V = predict("val")
    ts, T = predict("test")
    none = lambda s: [arr([]) for _ in s]  # noqa: E731
    five, amb = [arr(lab(s, ["갈변"])) for s in ts], [arr(lab(s, ["애매"])) for s in ts]
    raw = {r[0]: arr(np.asarray(r[4])[np.asarray(r[5]) == 5]) for r in pickle.load(open(b.CACHE / "final_test_v10.pkl", "rb"))}
    truth = {"넓은 Val": (V, [arr(lab(s, ["갈변", "애매"])) for s in vs], none(vs)), "뚜렷한 Val": (V, [arr(lab(s, ["갈변"])) for s in vs], [arr(lab(s, ["애매"])) for s in vs]),
             "Test 공식": (T, [raw[s] for s in ts], none(ts)), "Test 5명": (T, five, amb),
             "Test 5명+채움": (T, [arr([*g, *fill(s, "갈변")]) for g, s in zip(five, ts)], [arr([*a, *fill(s, "애매")]) for a, s in zip(amb, ts)])}
    out = []
    for name, ms in SETS.items():
        r = {"조합": name}
        for t, (P, G, A) in truth.items():
            s = score(b.fuse([P[n] for n in ms], .7), G, A)
            r.update({f"{t} mAP50-95": s[0], f"{t} mAP50": s[1], f"{t} 찾음": s[2], f"{t} 틀린 표시": s[3]})
        out.append(r)
        print(" | ".join(f"{k} {v}" for k, v in r.items()), flush=True)
    best = max((r for r in out if r["조합"] in CAND), key=lambda r: r["넓은 Val mAP50-95"])
    for r in out:
        r["Val 로 고름"] = "O" if r is best else ""
    print("고른 조합:", best["조합"])
    with open(ROOT / "reports/06_browning/faint_v11.csv", "w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, out[0])
        w.writeheader(), w.writerows(out)


if __name__ == "__main__":
    main()
