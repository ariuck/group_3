"""61번 보정 모델을 v10 Val 탐지 결과에 적용해 채점한다. Test 는 읽지 않는다.

    .venv/bin/python scripts/62_apply_refiner_v10.py <보정 모델 이름,...>
필요: data/yolo_v10_cache/e2e_best_model_v10_2.pkl (최종 후보 2 의 predict_raw 결과를 사진 순서대로 저장한 것)
섞는 비율은 전체 Val 점수와 함께, 사진 묶음 절반으로 고르고 나머지 절반으로 채점한 값도 본다.
"""
import importlib.util
import os
import pickle
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
os.chdir(ROOT)
import cv2  # noqa: E402
import numpy as np  # noqa: E402
import torch  # noqa: E402


def mod(n, p):
    s = importlib.util.spec_from_file_location(n, ROOT / "scripts" / p)
    m = importlib.util.module_from_spec(s)
    s.loader.exec_module(m)
    return m


R, b56 = mod("r61", "61_box_refiner_v10.py"), mod("b56", "56_browning_search_v10.py")
CACHE, DET = R.CACHE, "e2e_best_model_v10_2.pkl"
CLS, MIN = (0, 1, 2, 3, 6, 5), 0.02


@torch.inference_mode()
def look(m, x, c):
    """여덟 방향으로 보고 평균 → 변 위치(0~1), 예측 IoU"""
    P, Q = [], []
    for t in (0, 1):
        for fx in (0, 1):
            for fy in (0, 1):
                z = x.transpose(2, 3) if t else x
                z = z.flip(3) if fx else z
                z = z.flip(2) if fy else z
                with torch.autocast("cuda", torch.bfloat16):
                    _, p, q = m(z, c)
                p, q = p.float(), q.float()
                p = torch.stack([p[:, 0], 1 - p[:, 3], p[:, 2], 1 - p[:, 1]], 1) if fy else p
                p = torch.stack([1 - p[:, 2], p[:, 1], 1 - p[:, 0], p[:, 3]], 1) if fx else p
                P.append(p[:, [1, 0, 3, 2]] if t else p), Q.append(q.sigmoid())
    return torch.stack(P).mean(0), torch.stack(Q).mean(0)


def refine(models, im, box, cls, passes=1):
    """box = 치우침을 뺀 박스 → (모델 평균 박스, 예측 IoU)"""
    c = torch.from_numpy(cls).long().cuda()
    b, q = box.astype(np.float32), None
    for _ in range(passes):
        reg = R.region(b, R.CTX, R.PAD)
        x = np.stack([R.cut(im, r, R.SIZE)[..., ::-1].transpose(2, 0, 1) for r in reg])
        x = R.norm(torch.from_numpy(x.copy()).cuda().float() / 255)
        ps, qs = zip(*[[torch.cat(v) for v in zip(*[look(m, x[k:k + 32], c[k:k + 32]) for k in range(0, len(x), 32)])] for m in models])
        p, q = torch.stack(ps).mean(0).cpu().numpy(), torch.stack(qs).mean(0).cpu().numpy()
        b = (reg[:, [0, 1, 0, 1]] + p * np.tile(reg[:, 2:] - reg[:, :2], 2)).astype(np.float32)
    return b, q


def load(names):
    ms = []
    for n in names:
        m = R.Refiner(pretrained=False)
        m.load_state_dict({k: v.float() if v.is_floating_point() else v for k, v in torch.load(CACHE / "refiner" / f"{n}.pt").items()})
        ms.append(m.cuda().eval())
    return ms


def run(names, passes=1):
    out = CACHE / "refiner" / f"val__{'+'.join(names)}__p{passes}.pkl"
    if out.exists():
        return pickle.load(open(out, "rb"))
    ms, O = load(names), pickle.load(open(CACHE / DET, "rb"))
    files, res = sorted((ROOT / "data/yolo_v10/images/val").glob("*.jpg")), []
    with ThreadPoolExecutor(4) as ex:
        for k in range(0, len(files), 8):
            for im, (b, s, c) in zip(ex.map(lambda p: cv2.imread(str(p)), files[k:k + 8]), O[k:k + 8]):
                keep = s >= MIN
                sh = np.where((c == 5)[:, None], 0, R.SHIFT)
                n, q = b.astype(np.float32).copy(), np.full(len(s), 0.5, np.float32)
                if keep.any():
                    r, qq = refine(ms, im, (b - sh)[keep], c[keep], passes)
                    n[keep], q[keep] = r + sh[keep], qq
                res.append((n, q))
    pickle.dump(res, open(out, "wb"))
    return res


def table(res):
    G, O = pickle.load(open(CACHE / "gt_all.pkl", "rb")), pickle.load(open(CACHE / DET, "rb"))
    grid, tot = [(w, a) for w in (0, 0.25, 0.5, 0.75, 1) for a in (0, 0.5, 1, 2)], {}
    rng, honest = np.random.default_rng(0), []
    H = []
    for _ in range(8):
        bl = rng.permutation(np.arange(0, 104, 5))
        H.append([np.concatenate([np.arange(i, min(i + 5, 104)) for i in z]) for z in (bl[::2], bl[1::2])])
    for c in CLS:
        g = [gb[gl == c].astype(np.float32) for gb, gl in G]
        S = {}
        for w, a in grid:
            P = [(((1 - w) * b + w * n)[k == c].astype(np.float32), (s * q ** a)[k == c]) for (b, s, k), (n, q) in zip(O, res)]
            S[w, a] = (P, b56.hits(P, g))
        f = {k: b56.ap(h, P, g) for k, (P, h) in S.items()}
        gain = []
        for h in H:
            for x, y in (h, h[::-1]):
                if min(sum(len(g[i]) for i in z) for z in (x, y)) == 0:
                    continue
                j = max(S, key=lambda k: b56.ap(S[k][1], S[k][0], g, x)[0])
                gain.append(b56.ap(S[j][1], S[j][0], g, y)[0] - b56.ap(S[0, 0][1], S[0, 0][0], g, y)[0])
        best = max(f, key=lambda k: f[k][0])
        tot[c] = (f, best, np.mean(gain))
        print(f"{c}: 지금 {f[0, 0][0]:.4f} | 보정만 {f[1, 0][0]:.4f} 반반 {f[.5, 0][0]:.4f} | IoU 순위만 {f[0, 1][0]:.4f} 둘 다 {f[1, 1][0]:.4f} 반반+순위 {f[.5, 1][0]:.4f} | 최고 {best} {f[best][0]:.4f} | 나머지 절반 이득 {np.mean(gain):+.4f}")
    for k in grid:
        print("  전체", k, "%.4f / %.4f" % tuple(np.mean([tot[c][0][k] for c in CLS], 0)))
    print("Class 별 최고 %.4f · 정직한 기대값 %.4f" % (np.mean([t[0][t[1]][0] for t in tot.values()]), np.mean([t[0][0, 0][0] + t[2] for t in tot.values()])))


if __name__ == "__main__":
    for p in (1, 2):
        print("==", sys.argv[1], "반복", p)
        table(run(sys.argv[1].split(","), p))
