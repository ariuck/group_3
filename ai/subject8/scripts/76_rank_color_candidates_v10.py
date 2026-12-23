"""색으로 찾은 후보(scripts/75)를 갈변다운 순서로 매기고, 아직 아무도 판정하지 않은 상위 후보만 뽑는다. Test 는 읽지 않는다.

    .venv/bin/python scripts/76_rank_color_candidates_v10.py   → reports/06_browning/color_candidates_v10.csv
1) 색 · 모양 특징만 쓰는 작은 분류기로 거르고 2) 남은 것을 DINOv2 특징으로 다시 매긴다. 점수는 모두 그 사진이 속한 촬영 묶음을 빼고 학습한 값이다.
"""
import csv
import importlib.util
import pickle
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import cv2
import numpy as np
import torch

ROOT = Path(__file__).resolve().parents[1]
s = importlib.util.spec_from_file_location("c75", ROOT / "scripts/75_color_candidates_v10.py")
c75 = importlib.util.module_from_spec(s)
s.loader.exec_module(c75)
KEEP, FOLDS, CTX = 25, 5, 64      # 사진 1장에서 남길 후보, 묶음 수, 잘라 볼 크기(원본 px)


def judged():
    d = {}
    for r in csv.DictReader(open(ROOT / "reports/06_browning/missing_review_v10/answers_claude.csv", encoding="utf-8-sig")):
        d.setdefault((r["split"], r["stem"]), []).append(([float(r[k]) for k in ("x1", "y1", "x2", "y2")], r["answer"]))
    return d


def fit(X, y, w, epochs=300, hidden=64, wd=1e-3):
    """X, y 를 GPU 에 한꺼번에 올려 배우는 작은 분류기"""
    torch.manual_seed(0)
    mu, sd = X.mean(0), X.std(0) + 1e-6
    net = torch.nn.Sequential(torch.nn.Linear(X.shape[1], hidden), torch.nn.GELU(), torch.nn.Dropout(.3), torch.nn.Linear(hidden, 1)).cuda()
    opt = torch.optim.AdamW(net.parameters(), 3e-3, weight_decay=wd)
    for _ in range(epochs):
        opt.zero_grad()
        (torch.nn.functional.binary_cross_entropy_with_logits(net((X - mu) / sd)[:, 0], y, reduction="none") * w).sum().div(w.sum()).backward()
        opt.step()
    net.eval()
    return lambda Z: torch.sigmoid(net((Z - mu) / sd)[:, 0]).detach()


def oof(X, y, w, fold, **k):
    out = torch.zeros(len(X), device="cuda")
    for f in range(FOLDS):
        t = (fold != f) & (w > 0)
        out[fold == f] = fit(X[t], y[t], w[t], **k)(X[fold == f])
    return out.cpu().numpy()


def report(tag, score, y, photo, known):
    line = []
    for n in (5, 10, 20, 30):
        top = np.zeros(len(score), bool)
        for i in np.split(np.arange(len(score)), np.unique(photo, return_index=True)[1][1:]):
            top[i[np.argsort(-score[i])[:n]]] = True
        line.append(f"상위 {n}개 {int((top & (y == 1)).sum())}/{known}")
    print(tag, " · ".join(line), flush=True)


def main():
    t0 = time.time()
    res, J = pickle.load(open(ROOT / "data/yolo_v10_cache/color_candidates.pkl", "rb")), judged()
    keys = sorted(res, key=lambda k: k[1])            # 이름 = 찍은 시각. 이어서 찍은 사진은 같은 묶음에 넣는다
    F, y, w, photo, seen = [], [], [], [], []
    for i, k in enumerate(keys):
        c, (cls, xy) = res[k], c75.labels(*k)
        cx, cy = (c[:, 0] + c[:, 2]) / 2, (c[:, 1] + c[:, 3]) / 2
        inside = lambda b, m=4: (cx >= b[0] - m) & (cx <= b[2] + m) & (cy >= b[1] - m) & (cy <= b[3] + m)  # noqa: E731
        lab, obj, old = np.full(len(c), -1), np.zeros(len(c), bool), np.zeros(len(c), bool)
        for b, a in J.get(k, []):
            q = inside(b)
            old |= q
            lab[q] = {"갈변": 1, "아님": 0, "애매": -2}[a]
        for z, b in zip(cls, xy):
            q = inside(b)
            if z == 5:
                old |= q
                lab[q] = 1 if max(b[2] - b[0], b[3] - b[1]) < 200 else -2
            else:
                obj |= q & (lab != 1)
        a, b2 = c[:, 2] - c[:, 0], c[:, 3] - c[:, 1]
        F.append(np.column_stack([c[:, 4:], np.log(c[:, 4]), a, b2, np.minimum(a, b2) / np.maximum(a, b2), c[:, 4] / (a * b2), c[:, 8] - c[:, 11], c[:, 9] - c[:, 12], c[:, 8] / (c[:, 9].clip(5))]))
        use = ~obj
        y.append(lab), photo.append(np.full(len(c), i)), seen.append(old), w.append(np.where(use, 1, 0))
    C = np.concatenate([res[k] for k in keys])
    F, y, photo, seen, use = (np.concatenate(v) for v in (F, y, photo, seen, w))
    fold = (photo * FOLDS // len(keys)).astype(int)
    known = int((y == 1).sum())
    # 판정이 없는 후보는 대부분 갈변이 아니므로 약한 '아님'으로 쓴다
    W = np.select([y == 1, y == 0, y == -1], [3., 1., .03], 0.) * use
    g = lambda v: torch.tensor(v, dtype=torch.float32, device="cuda")  # noqa: E731
    ft = torch.tensor(fold, device="cuda")
    s1 = oof(g(F), g((y == 1).astype(float)), g(W), ft) * use
    report("1단계(색)", s1, y, photo, known)
    keep = np.zeros(len(C), bool)
    for i in np.split(np.arange(len(C)), np.unique(photo, return_index=True)[1][1:]):
        keep[i[np.argsort(-s1[i])[:KEEP * 2]]] = True
    keep = (keep & (use > 0)) | (y == 1) | (y == 0)
    idx = np.flatnonzero(keep)
    print("2단계 대상", len(idx), round(time.time() - t0), "초", flush=True)
    net = torch.hub.load(str(Path.home() / ".cache/torch/hub/facebookresearch_dinov2_main"), "dinov2_vits14", source="local", verbose=False).cuda().eval()
    mean, std = (torch.tensor(v, device="cuda").view(1, 3, 1, 1) for v in ([.485, .456, .406], [.229, .224, .225]))

    def crops(i):
        im, out = cv2.imread(str(ROOT / f"data/yolo_v10/images/{keys[i][0]}/{keys[i][1]}.jpg")), []
        im = cv2.copyMakeBorder(im, CTX, CTX, CTX, CTX, cv2.BORDER_REFLECT)
        for j in idx[photo[idx] == i]:
            x, yy = int((C[j, 0] + C[j, 2]) / 2) + CTX, int((C[j, 1] + C[j, 3]) / 2) + CTX
            r = max(CTX // 2, int(max(C[j, 2] - C[j, 0], C[j, 3] - C[j, 1]) * .8))
            r = min(r, CTX)
            out.append(cv2.resize(im[yy - r:yy + r, x - r:x + r], (126, 126), interpolation=cv2.INTER_CUBIC))
        return out

    E = []
    with ThreadPoolExecutor(5) as ex, torch.inference_mode():
        for a in range(0, len(keys), 20):
            q = [z for o in ex.map(crops, range(a, min(a + 20, len(keys)))) for z in o]
            x = torch.from_numpy(np.stack(q)[..., ::-1].transpose(0, 3, 1, 2).copy()).cuda().float() / 255
            E += [net((b - mean) / std).float() for b in x.split(256)]
    E = torch.cat(E).clone()
    X = torch.cat([E, g(F[idx]), g(np.log(s1[idx] + 1e-4))[:, None]], 1)
    s2 = oof(X, g((y[idx] == 1).astype(float)), g(np.where(y[idx] == -1, W[idx] * 5, W[idx])), ft[torch.tensor(idx, device="cuda")], epochs=150, hidden=128, wd=.05)
    report("2단계(DINOv2)", s2, y[idx], photo[idx], known)
    for a, n in ((1, "갈변"), (0, "아님"), (-1, "판정 없음")):
        q = s2[y[idx] == a]
        print(n, len(q), {t: int((q >= t).sum()) for t in (.9, .7, .5, .3)}, flush=True)
    rows = [{"split": keys[photo[j]][0], "stem": keys[photo[j]][1], **{n: int(v) for n, v in zip(("x1", "y1", "x2", "y2"), C[j])}, "score": round(float(v), 4)}
            for j, v in zip(idx, s2) if y[j] == -1 and not seen[j]]
    rows.sort(key=lambda r: -r["score"])
    with open(ROOT / "reports/06_browning/color_candidates_v10.csv", "w", encoding="utf-8-sig", newline="") as f:
        o = csv.DictWriter(f, rows[0])
        o.writeheader(), o.writerows(r for r in rows if r["score"] >= .2)
    print("새 후보(0.2 이상)", {s: sum(r["split"] == s and r["score"] >= .2 for r in rows) for s in ("train", "val")}, round(time.time() - t0), "초")


if __name__ == "__main__":
    main()
