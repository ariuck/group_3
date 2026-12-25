"""고친 kimchi_v11 라벨로 다시 시험하는 2단계 확인기: 갈변 후보를 잘라 보고 '진짜 갈변인지'로 확신도 순서를 고친다.

    .venv/bin/python scripts/107_verifier_v11.py [clean|relabel]
학습: Train 사진의 모델 후보(확신도 .05 이상)만. 정답과 겹침 .5 이상 = 갈변, '아님' 판정 = 아님(무게 3), 라벨 없는 약한 후보 = 약한 아님(.5), 애매 = 쓰지 않음.
새 확신도 = 탐지^(1-a) × 확인^a. a 는 Val 로 고른다 (결과를 보기 전에 정함, 2026-12-25). Val 을 촬영 순서로 반씩 나눠, 한쪽에서 고른 a 가 다른 쪽에서도 mAP50-95 를 올릴 때만 채택한다.
scripts/79 (12/23) 와 특징은 같고 라벨이 다르다: 그때는 빠진 갈변 수백 곳이 '아님'에 섞여 있었다. Test 는 마지막에 고른 a 로만 잰다.
"""
import importlib.util
import pickle
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
arm, sys.argv = (sys.argv[1:] or ["clean"])[0], sys.argv[:1]


def load(n, f):
    s = importlib.util.spec_from_file_location(n, ROOT / "scripts" / f)
    m = importlib.util.module_from_spec(s)
    s.loader.exec_module(m)
    return m


m106, v79 = load("m106", "106_train_relabel_v11.py"), load("v79", "79_verifier_v10.py")
import numpy as np  # noqa: E402
import torch  # noqa: E402

t = m106.t
MODELS = t.CLEAN if arm == "clean" else m106.NEW


def main():
    G, A, N = {}, {}, {}
    for r in t.rows("manifests/kimchi_v11/browning_labels.csv"):
        (G if r["label"] in ("갈변", "10px 미만") else A).setdefault(r["stem"], []).append(t.xy(r))
    for f in ("unlabelled_v11.csv", "on_object_v11.csv"):
        for r in t.rows(f"reports/06_browning/{f}"):
            if r["answer"] == "아님":
                N.setdefault(r["stem"], []).append(t.xy(r))
    net = torch.hub.load(str(Path.home() / ".cache/torch/hub/facebookresearch_dinov2_main"), "dinov2_vits14", source="local", verbose=False).cuda().eval()
    far = lambda x, b: t.iou(x, t.arr(b)).max(1) if len(b) and len(x) else np.zeros(len(x))  # noqa: E731
    st, P = pickle.load(open(t.b.CACHE / "clean6_train.pkl", "rb"))
    jobs, info = {}, {}
    for k, (x, c) in zip(st, t.b.fuse([P[n] for n in t.CLEAN], .7)):
        x = x[c >= .05]
        g, a, no = far(x, G.get(k, [])), far(x, A.get(k, [])), far(x, N.get(k, []))
        use = (g >= .5) | ((g < .2) & (a <= .1))
        jobs["train", k] = np.concatenate([x[use], t.arr(G.get(k, []) + N.get(k, []))])
        info["train", k] = [(float(i >= .5), 1. if i >= .5 else 3. if j > .3 else .5) for i, j in zip(g[use], no[use])] + [(1., 1.)] * len(G.get(k, [])) + [(0., 3.)] * len(N.get(k, []))
    E = v79.embed(jobs, net)
    X = torch.cat(list(E.values())).cuda()
    y, w = (torch.tensor([q[i] for k in E for q in info[k]], dtype=torch.float32, device="cuda") for i in (0, 1))
    print(f"학습 후보 {len(y)} · 갈변 {int(y.sum())} · 판정한 아님 {int((w == 3).sum())}", flush=True)
    nets = [v79.fit(X, y, w, s) for s in range(5)]
    F = {}
    for sp in ("val", "test"):
        st, P = t.predict(sp)
        g, a = [t.arr(G.get(k, [])) for k in st], [A.get(k, []) for k in st]
        D = []
        for (x, c), gg, aa in zip(t.b.fuse([P[n] for n in MODELS], .7), g, a):
            d = (c < .003) | ((far(x, aa) > .1) & (far(x, gg) < .5))
            D.append((x[~d], c[~d]))
        e = v79.embed({(sp, k): x for k, (x, _) in zip(st, D)}, net)
        V = [np.mean([m(e[sp, k].cuda()).cpu().numpy() for m in nets], 0) if len(x) else np.zeros(0) for k, (x, _) in zip(st, D)]
        F[sp] = (D, V, g)

    def mix(sp, a, i=None):
        D, V, g = F[sp]
        Q = []
        for (x, c), v in zip(D, V):
            s = np.where((x[:, 2:] - x[:, :2]).max(1) >= 200, c, c ** (1 - a) * v ** a) if len(x) else c
            o = np.argsort(-s)
            Q.append((x[o], s[o]))
        h = t.b.hits(Q, g)
        return t.b.ap(h, Q, g, i) if i is not None else t.b.ap(h, Q, g)

    grid, n = (0, .1, .2, .3, .4, .5, .6, .7), len(F["val"][2])
    R = {a: mix("val", a) for a in grid}
    print("Val", {a: (round(float(v[0]), 4), round(float(v[1]), 4)) for a, v in R.items()})
    ok = True
    for i, h in enumerate((np.arange(n // 2), np.arange(n // 2, n))):
        o = np.arange(n // 2, n) if i == 0 else np.arange(n // 2)
        k = max(grid, key=lambda a: mix("val", a, h)[0])
        p, q = mix("val", 0, o)[0], mix("val", k, o)[0]
        ok &= bool(q > p)
        print(f"절반 {i} 에서 고른 a {k} → 나머지 절반 {p:.4f} → {q:.4f}")
    best = max(grid, key=lambda a: R[a][0]) if ok else 0
    print("채택" if ok else "채택 안 함", "a", best)
    for a in dict.fromkeys((0, best)):
        print(f"Test a {a}: mAP50-95 {mix('test', a)[0]:.4f} · mAP50 {mix('test', a)[1]:.4f} (고친 kimchi_v11 라벨, 참고 점수)")
    pickle.dump(F, open(t.b.CACHE / f"verifier11_{arm}.pkl", "wb"))


if __name__ == "__main__":
    main()
