"""심판 모델: 갈변 전담 18개를 평균하지 않고, 각 모델의 확신도 · 색 · 크기 · 사진 분위기를 보고 갈변 후보의 순서를 다시 매긴다. CPU, Test 는 읽지 않는다.

    .venv/bin/python scripts/87_judge_v10.py
Val 을 촬영 묶음(파일 이름의 시각이 10분 안) 단위로 5등분해, 4/5 로 배우고 남은 1/5 의 순서를 매긴다. 배운 사진으로 채점하지 않는다.
채점은 scripts/80 과 같은 확장 Val. 기준은 scripts/81 과 같다 (0.5391 · 0.8717).
첫 시험(중복 후보까지 정답으로 가르침)에서 8가지 중 신경망 · 색까지 + 평균 반반이 0.5395 · 0.8701 로 가장 높았지만 전체 기준 미달. 중복을 고친 뒤에는 이 방식 하나만 판정에 쓴다.
"""
import re
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import cv2
import numpy as np
import torch

ROOT = Path(__file__).resolve().parents[1]
sys.argv = sys.argv[:1]
code = (ROOT / "scripts/80_zoom_first_look_v10.py").read_text(encoding="utf-8").split("old, fill =")[0]
exec(compile(code, "80", "exec"))   # 채점에 쓰는 라벨과 함수를 그대로 가져온다
torch.set_num_threads(4)
NEW = sorted(p.name.split("__")[0] for p in b.CACHE.glob("exp32[4-9]_*__t1408_none.pkl"))
MODELS = m68.OLD + m68.NEW + NEW
per = [get(n) for n in MODELS]
F = b.fuse(per, .7)


def overlap(x, c):
    """나보다 확신도가 높은 후보와 겹친 정도 (중복 표시인지)"""
    if not len(x):
        return np.zeros(0, np.float32)
    return np.where(c[None] > c[:, None], iou(x, x), 0).max(1)


def best(x, c, g):
    """갈변 하나에 가장 확신도 높은 후보 하나만 정답 (IoU 0.5 이상)"""
    y = np.zeros(len(x), np.float32)
    if len(x) and len(g):
        I, used = iou(x, g), set()
        for i in np.argsort(-c):
            j = next((j for j in np.argsort(-I[i]) if I[i, j] >= .5 and j not in used), None)
            if j is not None:
                y[i] = 1
                used.add(j)
    return y


def color(k):
    im = cv2.imread(str(b.VAL / f"images/val/{stems[k]}.jpg"))
    lab = cv2.cvtColor(im, cv2.COLOR_BGR2LAB).astype(np.float32)
    mean, out = lab[::16, ::16].reshape(-1, 3).mean(0), []
    for x0, y0, x1, y1 in F[k][0]:
        r = 12 + .5 * max(x1 - x0, y1 - y0)
        q = lab[int(max(0, y0 - r)):int(y1 + r) + 1, int(max(0, x0 - r)):int(x1 + r) + 1].reshape(-1, 3)
        p = lab[int(y0):int(y1) + 1, int(x0):int(x1) + 1].reshape(-1, 3)
        dark = p[p[:, 0] <= np.percentile(p[:, 0], 25)].mean(0)
        out.append(np.r_[dark - np.median(q, 0), dark, q.std(0), np.median(q, 0) - mean, mean])
    return np.array(out, np.float32).reshape(-1, 15)


def feats():
    with ThreadPoolExecutor(4) as ex:
        C = list(ex.map(color, range(len(stems))))
    A, B = [], []
    logit = lambda p: np.log(np.clip(p, 1e-3, .999) / (1 - np.clip(p, 1e-3, .999)))  # noqa: E731
    for i, (x, c) in enumerate(F):
        v = np.stack([(np.where((I := iou(x, q[i][0])) > .4, q[i][1][None], 0).max(1) if len(q[i][0]) and len(x) else np.zeros(len(x))) for q in per], 1)
        v = logit(v)
        w = np.maximum(x[:, 2:] - x[:, :2], 1)
        near = np.log1p(np.array([(c > .3).sum()] * len(x)))
        s = np.sort(v, 1)
        A.append(np.c_[logit(c), v[:, :6].mean(1), v[:, 6:12].mean(1), v[:, 12:].mean(1), s[:, -1], s[:, 0], s.std(1), v, np.log(w.max(1)), np.log(w[:, 0] / w[:, 1]), near, overlap(x, c)].astype(np.float32))
        B.append(np.c_[A[-1], C[i]].astype(np.float32))
    return A, B


def fit(X, Y, W, Z, hidden):
    m, s = X.mean(0), X.std(0) + 1e-6
    X, Z = torch.tensor((X - m) / s), torch.tensor((Z - m) / s)
    Y, W, out = torch.tensor(Y), torch.tensor(W), 0
    for seed in range(5):
        torch.manual_seed(seed)
        d = X.shape[1]
        net = torch.nn.Linear(d, 1) if not hidden else torch.nn.Sequential(torch.nn.Linear(d, hidden), torch.nn.ReLU(), torch.nn.Dropout(.3), torch.nn.Linear(hidden, 1))
        o = torch.optim.AdamW(net.parameters(), 1e-2, weight_decay=.1)
        for _ in range(300):
            loss = (torch.nn.functional.binary_cross_entropy_with_logits(net(X)[:, 0], Y, reduction="none") * W).mean()
            o.zero_grad(), loss.backward(), o.step()
        net.eval()
        out = out + net(Z)[:, 0].detach().numpy() / 5
    return out


def main():
    A, B = feats()
    lab, use = [], []
    for (x, c), g, k in zip(F, G, stems):
        I = iou(x, g).max(1) if len(g) and len(x) else np.zeros(len(x))
        a = arr(skip, k)
        ig = (iou(x, a).max(1) > .1) & (I < .5) if len(a) and len(x) else np.zeros(len(x), bool)
        lab.append(best(x, c, g)), use.append(~ig & (c > .005))
    # 촬영 묶음: 이름에서 읽은 시각이 가까운 사진끼리
    key = [int("".join(re.findall(r"\d+", s))[-14:] or 0) for s in stems]
    order = np.argsort(key)
    fold = np.zeros(len(stems), int)
    fold[order] = np.arange(len(stems)) * 5 // len(stems)      # 시간 순으로 이어진 5덩어리 → 비슷한 사진이 양쪽에 갈라지지 않게
    show("평균 18개 (그대로)", F)
    for name, X, h in (("심판 직선 · 색까지", B, 0), ("심판 신경망 · 색까지", B, 16)):
        P = [None] * len(stems)
        for f in range(5):
            tr = [i for i in range(len(stems)) if fold[i] != f]
            te = [i for i in range(len(stems)) if fold[i] == f]
            q = np.concatenate([use[i] for i in tr])
            y = np.concatenate([lab[i] for i in tr])[q]
            z_ = fit(np.concatenate([X[i] for i in tr])[q], y, np.where(y > 0, 1., .5).astype(np.float32), np.concatenate([X[i] for i in te]), h)
            for i, s in zip(te, np.split(z_, np.cumsum([len(X[i]) for i in te])[:-1])):
                P[i] = 1 / (1 + np.exp(-s))
        show(name, [(x, p) for (x, _), p in zip(F, P)])
        show(name + " + 평균 반반", [(x, (p * c) ** .5) for (x, c), p in zip(F, P)])


if __name__ == "__main__":
    main()
