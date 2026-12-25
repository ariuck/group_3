"""kimchi_v11 갈변 라벨과 검사 기준. 사진과 분할(Train 659 · Val 104 · Test 81)은 v10 그대로, 갈변 라벨만 새로 만든다. CPU 만 쓴다.

    .venv/bin/python scripts/104_kimchi_v11_labels.py   → manifests/kimchi_v11/browning_labels.csv · reports/06_browning/kimchi_v11_score.csv
라벨: Claude 가 한 기준으로 다시 판정 (사람 확인 전). Test 는 사람 표시 371 + 모델 표시 742 (출처를 가리고) + 색으로만 찾은 300곳 + 새 모델만 찾은 178곳에서 판정.
검사 기준 (2026-12-25)
  갈변   : 뚜렷한 갈변이고 긴 변 10px 이상
  세지 않음: 애매 · 시든 잎 · 10px 미만. 정답으로도 틀린 표시로도 세지 않는다 (COCO 크기 구간 채점과 같은 방식)
  크기 제한이 없는 점수도 항상 함께 적는다.
밝기 차이 기준도 시험했으나 Train · Val 의 '갈변'과 '애매'를 가르는 균형 정확도가 0.556 뿐이라 뺐다. 값은 참고로 라벨 파일에 남긴다.
모델 조합과 확신도 기준은 새 Val 로만 고른다. 기준 자체는 Test 를 여러 번 본 뒤 정한 것이라 점수는 참고 점수다.
"""
import csv
import importlib.util
import sys
from multiprocessing import get_context
from pathlib import Path

import cv2
import numpy as np

ROOT = Path(__file__).resolve().parents[1]
MIN = 10


def contrast(im, boxes):
    """박스 안 어두운 30% 의 밝기와 둘레(박스 밖 띠) 밝기 중앙값의 차이 (Lab L, 0~100)"""
    out = []
    for x1, y1, x2, y2 in boxes:
        m = max(8, int(.6 * max(x2 - x1, y2 - y1)))
        a, b, c, d = (int(round(v)) for v in (x1, y1, x2, y2))
        X, Y = max(0, a - m), max(0, b - m)
        z = cv2.cvtColor(im[Y:d + m, X:c + m].astype(np.float32) / 255, cv2.COLOR_BGR2LAB)[..., 0]
        k = np.zeros(z.shape, bool)
        k[b - Y:max(d, b + 1) - Y, a - X:max(c, a + 1) - X] = True
        v = np.sort(z[k])
        out.append(float(np.median(z[~k]) - v[:max(1, len(v) * 3 // 10)].mean()) if len(v) and (~k).any() else 0.)
    return out


def job(a):
    cv2.setNumThreads(1)
    return a[0], contrast(cv2.imread(a[1]), a[2])


def measure(items):
    """{키: (사진 경로, 박스들)} → {키: 밝기 차이}"""
    with get_context("fork").Pool(6) as p:
        return dict(p.imap_unordered(job, [(k, f, b) for k, (f, b) in items.items() if len(b)], chunksize=2))


def inside(a, b):
    w, h = min(a[2], b[2]) - max(a[0], b[0]), min(a[3], b[3]) - max(a[1], b[1])
    return max(w, 0) * max(h, 0) / max(1e-6, min((a[2] - a[0]) * (a[3] - a[1]), (b[2] - b[0]) * (b[3] - b[1])))


def main():
    sys.argv = ["x"]
    s = importlib.util.spec_from_file_location("t", ROOT / "scripts/101_score_faint_v11.py")
    t = importlib.util.module_from_spec(s)
    s.loader.exec_module(t)
    split = {p.stem: (d, str(p)) for d in ("train", "val", "test") for p in (ROOT / f"data/yolo_v10/images/{d}").glob("*.jpg")}
    L = {}
    for r in t.rows("manifests/kimchi_v11_draft/browning_labels.csv"):
        if split[r["stem"]][0] != "test":
            L.setdefault(r["stem"], []).append([t.xy(r), r["kind"], r["source"]])
    for r in t.rows("reports/06_browning/test_fill_v11.csv"):
        if r["claude"] != "아님":
            L.setdefault(r["stem"], []).append([t.xy(r), r["claude"], r["source"]])
    fix = {(r["stem"], r["x1"], r["y1"]): r["answer"] for r in t.rows("reports/06_browning/on_object_v11.csv") if r["answer"] != "갈변"}
    used = 0
    for k, v in L.items():    # 돌 · 나뭇가지 · 이물 잎 위에 잘못 단 갈변을 고친다
        for q in v:
            new = fix.get((k, str(round(q[0][0], 2)), str(round(q[0][1], 2)))) if q[1] == "갈변" else None
            if new:
                q[1], used = new, used + 1
        v[:] = [q for q in v if q[1] != "아님"]
        for q in v:
            if q[2] == "틀린 표시":      # scripts/82 가 모델 박스의 소수점을 버리고 저장해 평균 0.5px 왼쪽 위로 밀려 있다
                q[0] = [c + .5 for c in q[0]]
    assert used == len(fix), (used, len(fix))
    for r in t.rows("reports/06_browning/unlabelled_v11.csv"):    # Train · Val 에서 라벨이 없던 모델 표시를 판정해 채운다
        assert split[r["stem"]][0] == r["split"] != "test"
        if r["answer"] != "아님":
            L.setdefault(r["stem"], []).append([t.xy(r), r["answer"], "라벨 없던 표시"])
    for r in t.rows("reports/06_browning/pooled_v11.csv"):        # 새 모델(exp361~366)만 찾은 Val · Test 표시도 같은 기준으로 판정해 채운다
        if r["answer"] != "아님":
            L.setdefault(r["stem"], []).append([t.xy(r), r["answer"], "새 모델 표시"])
    for sp in ("val", "test"):    # 모델이 그린 박스는 clean 6 + 새 6 의 평균 박스로 바꾼다. 한쪽 모델의 박스가 정답이면 그 모델에 유리하기 때문이다
        st, P = t.predict(sp)
        new = [n for n in P if "relabel" in n]
        for k, (x, _) in zip(st, t.b.fuse([P[n] for n in t.CLEAN + new], .7)):
            for q in L.get(k, []):
                if q[2] in ("라벨 없던 표시", "새 모델 표시", "model") and len(x):
                    v = t.iou(t.arr([q[0]]), x)[0]
                    if v.max() >= .5:
                        q[0] = [float(z) for z in x[int(v.argmax())]]
    for r in t.rows("reports/06_browning/train_round2_v11.csv"):  # Train 2차: 새 모델만 찾은 자리를 더하고, 새 모델이 거의 믿지 않는 기존 라벨을 다시 판정한다
        assert split[r["stem"]][0] == r["split"] == "train"
        v = L.setdefault(r["stem"], [])
        if r["kind"] == "새 자리":
            if r["answer"] != "아님":
                v.append([t.xy(r), r["answer"], "새 모델 표시"])
            continue
        hit = [q for q in v if q[1] == "갈변" and max(abs(c - d) for c, d in zip(q[0], t.xy(r))) < .02]
        assert hit, r
        for q in hit:
            q[1] = r["answer"]
        v[:] = [q for q in v if q[1] != "아님"]
    for v in L.values():      # 같은 곳에 겹친 갈변 박스는 큰 것 하나만 정답, 나머지는 세지 않는다
        v.sort(key=lambda q: -(q[0][2] - q[0][0]) * (q[0][3] - q[0][1]))
        for i, q in enumerate(v):
            if q[1] == "갈변" and any(p[1] == "갈변" and inside(p[0], q[0]) > .7 for p in v[:i]):
                q[1] = "겹침"
    C = measure({k: (split[k][1], [q[0] for q in v]) for k, v in L.items()})
    big = lambda b: max(b[2] - b[0], b[3] - b[1])  # noqa: E731
    fit = [(c, q[1] == "갈변") for k, v in L.items() if split[k][0] != "test" for q, c in zip(v, C[k]) if q[1] != "겹침" and big(q[0]) >= MIN]
    c, y = np.array([f[0] for f in fit]), np.array([f[1] for f in fit])
    grid = np.arange(2, 40, .5)
    acc = [((c[y] >= g).mean() + (c[~y] < g).mean()) / 2 for g in grid]
    cut = float(grid[int(np.argmax(acc))])
    print(f"(쓰지 않음) 밝기 차이 {cut} (Train·Val 균형 정확도 {max(acc):.3f}, 갈변 {y.sum()} · 애매 {(~y).sum()})")
    out = ROOT / "manifests/kimchi_v11"
    out.mkdir(exist_ok=True)
    n, G, A = {}, {}, {}
    with open(out / "browning_labels.csv", "w", encoding="utf-8-sig", newline="") as f:
        w = csv.writer(f)
        w.writerow(["stem", "split", "label", "source", "x1", "y1", "x2", "y2", "long_px", "contrast"])
        for k in sorted(L):
            for (b, kind, src), z in zip(L[k], C[k]):
                lab = kind if kind != "갈변" else "10px 미만" if big(b) < MIN else "갈변"
                w.writerow([k, split[k][0], lab, src, *[round(v, 2) for v in b], round(big(b), 1), round(z, 1)])
                n[(split[k][0], lab)] = n.get((split[k][0], lab), 0) + 1
                (G if kind == "갈변" else A).setdefault(k, []).append(b)
    print({" ".join(k): v for k, v in sorted(n.items())})

    res, F, RULES = [], {}, {"10px 이상": MIN, "크기 제한 없음": 0}
    for sp in ("val", "test"):
        st, P = t.predict(sp)
        for name in t.SETS:
            D = t.b.fuse([P[m] for m in t.SETS[name]], .7)
            for rule, low in RULES.items():
                g = [t.arr([b for b in G.get(k, []) if big(b) >= low]) for k in st]
                a = [t.arr(A.get(k, []) + [b for b in G.get(k, []) if big(b) < low]) for k in st]
                Q = []
                for (x, c), gg, aa in zip(D, g, a):
                    if len(x):
                        v = t.iou(x, gg).max(1) if len(gg) else np.zeros(len(x))
                        amb = t.iou(x, aa).max(1) > .1 if len(aa) else np.zeros(len(x), bool)
                        keep = (v >= .5) | ~(((x[:, 2:] - x[:, :2]).max(1) < low) | amb)
                        x, c = x[keep], c[keep]
                    o = np.argsort(-c)
                    Q.append((x[o], c[o]))
                F[rule, sp, name] = (Q, g)

    def at(Q, g, th):
        K = [(x[c >= th], c[c >= th]) for x, c in Q]
        tp = sum(int(h[:, 0].sum()) for h in t.b.hits(K, g))
        return tp, sum(len(x) for x, _ in K) - tp, sum(map(len, g))
    ap = lambda Q, g, i=None: t.b.ap(t.b.hits(Q, g), Q, g, i) if i is not None else t.b.ap(t.b.hits(Q, g), Q, g)  # noqa: E731
    for rule in RULES:
        for name in t.SETS:
            (Qv, gv), (Qt, gt) = F[rule, "val", name], F[rule, "test", name]
            f1 = lambda th: (lambda p: 2 * p[0] / (p[0] + p[1] + p[2]))(at(Qv, gv, th))  # noqa: E731
            th = max(np.arange(.1, .65, .05).round(2), key=f1)
            v, e, (tp, fp, m) = ap(Qv, gv), ap(Qt, gt), at(Qt, gt, th)
            rng = np.random.default_rng(0)
            bs = [ap(Qt, gt, rng.integers(len(gt), size=len(gt)))[1] for _ in range(200)]
            res.append({"검사 기준": rule, "조합": name, "Val mAP50-95": round(float(v[0]), 4), "Val mAP50": round(float(v[1]), 4), "Test mAP50-95": round(float(e[0]), 4), "Test mAP50": round(float(e[1]), 4),
                        "Test mAP50 95% 구간": f"{np.percentile(bs, 2.5):.3f}~{np.percentile(bs, 97.5):.3f}", "확신도 기준(Val)": float(th), "Test 찾음": f"{tp}/{m}", "Test 틀린 표시": fp, "Test 정밀도": round(tp / max(1, tp + fp), 3), "Test 재현율": round(tp / m, 3)})
    for rule in RULES:
        best = max((r for r in res if r["조합"] in t.CAND and r["검사 기준"] == rule), key=lambda r: r["Val mAP50-95"])
        for r in (r for r in res if r["검사 기준"] == rule):
            r["Val 로 고름"] = "O" if r is best else ""
            print(" | ".join(f"{k} {v}" for k, v in r.items()))
    with open(ROOT / "reports/06_browning/kimchi_v11_score.csv", "w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, res[0])
        w.writeheader(), w.writerows(res)


if __name__ == "__main__":
    main()
