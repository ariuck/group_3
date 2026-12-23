"""탐지된 갈변 후보를 한 번 더 판정해 확신도를 고친다 (2단계 확인기). 늘어난 라벨로 다시 시험. Test 는 읽지 않는다.

    .venv/bin/python scripts/79_verifier_v10.py
학습: Train 만. 갈변 = v10 + 채운 갈변 + 색으로 찾은 갈변, 아님 = Claude 가 '아님'으로 판정한 곳 + 색 후보 중 순위가 낮은 곳(약한 아님).
특징: DINOv2 (둘레 64px · 160px 두 크기). 새 확신도 = 탐지^(1-a) × 확인^a. a 는 Val 절반에서 고르고 나머지 절반에서 채점한다 (촬영 순서로 나눔).
"""
import csv
import importlib.util
import pickle
import random
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import cv2  # noqa: E402
import numpy as np  # noqa: E402
import torch  # noqa: E402
from torchvision.ops import box_iou  # noqa: E402


def load(n, f):
    s = importlib.util.spec_from_file_location(n, ROOT / "scripts" / f)
    m = importlib.util.module_from_spec(s)
    s.loader.exec_module(m)
    return m


z, c75 = load("z74", "74_zoom_browning_v10.py"), load("c75", "75_color_candidates_v10.py")
b, m68 = load("b56", "56_browning_search_v10.py"), z.m68
CACHE, PAD = ROOT / "data/yolo_v10_cache", 200


def embed(jobs, net, flip=False):
    """jobs {(split, stem): 박스 (n, 4)} → {(split, stem): 특징 (n, 768)}"""
    mean, std = (torch.tensor(v, device="cuda").view(1, 3, 1, 1) for v in ([.485, .456, .406], [.229, .224, .225]))

    def cut(k):
        im = cv2.copyMakeBorder(cv2.imread(str(ROOT / f"data/yolo_v10/images/{k[0]}/{k[1]}.jpg")), PAD, PAD, PAD, PAD, cv2.BORDER_REFLECT)
        out = []
        for x1, y1, x2, y2 in jobs[k]:
            x, y, m = int((x1 + x2) / 2) + PAD, int((y1 + y2) / 2) + PAD, max(x2 - x1, y2 - y1)
            for r in (int(np.clip(m * .9, 32, 150)), int(np.clip(m * 2, 80, 190))):
                out.append(cv2.resize(im[y - r:y + r, x - r:x + r], (126, 126), interpolation=cv2.INTER_AREA if r > 63 else cv2.INTER_CUBIC))
        return k, np.stack(out)

    res, keys = {}, [k for k in jobs if len(jobs[k])]
    with ThreadPoolExecutor(6) as ex, torch.inference_mode():
        for a in range(0, len(keys), 24):
            part = list(ex.map(cut, keys[a:a + 24]))
            x = torch.from_numpy(np.concatenate([p for _, p in part])[..., ::-1].transpose(0, 3, 1, 2).copy()).cuda().float() / 255
            e = torch.cat([net(((q.flip(3) if flip else q) - mean) / std).float() for q in x.split(256)]).cpu().reshape(-1, 768)
            for (k, _), v in zip(part, e.split([len(p) // 2 for _, p in part])):
                res[k] = v
    return res


def train_set():
    """{(train, stem): 박스}, 같은 순서의 (정답, 무게)"""
    rng, C = random.Random(0), pickle.load(open(CACHE / "color_candidates.pkl", "rb"))
    yes, no, amb = z.answers("train"), z.answers("train", "아님"), z.answers("train", "애매")
    rank = {}
    for r in csv.DictReader(open(ROOT / "reports/06_browning/color_candidates_v10.csv", encoding="utf-8-sig")):
        rank.setdefault(r["stem"], []).append([float(r[k]) for k in ("x1", "y1", "x2", "y2")])
    jobs, info = {}, {}
    for (sp, st), c in C.items():
        if sp != "train":
            continue
        cls, xy = c75.labels(sp, st)
        side = (xy[:, 2:] - xy[:, :2]).max(1) if len(xy) else np.zeros(0)
        pos = [*xy[(cls == 5) & (side < 200)].tolist(), *yes.get(st, [])]
        block = np.array([*xy.tolist(), *pos, *no.get(st, []), *amb.get(st, []), *rank.get(st, [])], np.float32).reshape(-1, 4)
        free = c[~c75.covered(c[:, :4], block)] if len(block) else c      # 라벨 · 판정 · 상위 후보가 하나도 없는 색 후보
        weak = free[rng.sample(range(len(free)), min(15, len(free))), :4].tolist() if len(free) else []
        jit = [[v + rng.uniform(-3, 3) for v in q] for q in pos]          # 탐지 박스는 몇 px 어긋나므로 흔든 것도 배운다
        jobs[sp, st] = np.array(pos + jit + no.get(st, []) + weak, np.float32).reshape(-1, 4)
        info[sp, st] = [(1, 1.)] * (2 * len(pos)) + [(0, 3.)] * len(no.get(st, [])) + [(0, .5)] * len(weak)
    return jobs, info


def fit(X, y, w, seed):
    torch.manual_seed(seed)
    mu, sd = X.mean(0), X.std(0) + 1e-6
    net = torch.nn.Sequential(torch.nn.Dropout(.3), torch.nn.Linear(X.shape[1], 128), torch.nn.GELU(), torch.nn.Dropout(.5), torch.nn.Linear(128, 1)).cuda()
    opt = torch.optim.AdamW(net.parameters(), 1e-3, weight_decay=.1)
    for _ in range(400):
        i = torch.randint(len(X), (2048,), device="cuda")
        opt.zero_grad()
        (torch.nn.functional.binary_cross_entropy_with_logits(net((X[i] - mu) / sd)[:, 0], y[i], reduction="none") * w[i]).mean().backward()
        opt.step()
    net.eval()
    return lambda Z: torch.sigmoid(net((Z - mu) / sd)[:, 0]).detach()


def main():
    t0 = time.time()
    net = torch.hub.load(str(Path.home() / ".cache/torch/hub/facebookresearch_dinov2_main"), "dinov2_vits14", source="local", verbose=False).cuda().eval()
    jobs, info = train_set()
    E = embed(jobs, net)
    ks = list(E)
    X = torch.cat([E[k] for k in ks]).cuda()
    y, w = (torch.tensor([v[i] for k in ks for v in info[k]], dtype=torch.float32, device="cuda") for i in (0, 1))
    print("학습", len(X), "갈변", int(y.sum()), round(time.time() - t0), "초", flush=True)
    models = [fit(X, y, w, s) for s in range(5)]
    torch.save({"X": X.cpu(), "y": y.cpu(), "w": w.cpu()}, CACHE / "verifier_train.pt")
    get = lambda n: pickle.load(open(CACHE / f"{n}__t1408_none.pkl", "rb"))  # noqa: E731
    V3 = b.fuse([get(n) for n in m68.OLD + m68.NEW], .7)
    V3 = [(x[s > .003], s[s > .003]) for x, s in V3]
    stems = [p.stem for p in sorted((b.VAL / "images/val").glob("*.jpg"))]
    G0 = [gb[gl == 5].astype(np.float32) for gb, gl in pickle.load(open(CACHE / "gt_all.pkl", "rb"))]
    add, amb = z.answers("val"), z.answers("val", "애매")
    arr = lambda d, s: np.array(d.get(s, []), np.float32).reshape(-1, 4)  # noqa: E731
    G = [np.concatenate([g, arr(add, s)]) for g, s in zip(G0, stems)]
    iou = lambda p, q: box_iou(torch.tensor(np.asarray(p, np.float32)), torch.tensor(q)).numpy()  # noqa: E731
    P = []
    for (x, s), g, st in zip(V3, G, stems):
        a = arr(amb, st)
        d = (iou(x, a).max(1) > .1) & ((iou(x, g).max(1) if len(g) else np.zeros(len(x))) < .5) if len(a) and len(x) else np.zeros(len(x), bool)
        P.append((x[~d], s[~d]))
    e = embed({("val", st): x for (x, _), st in zip(P, stems)}, net)
    V = [np.mean([m(e["val", st].cuda()).cpu().numpy() for m in models], 0) if len(x) else np.zeros(0) for (x, _), st in zip(P, stems)]
    n, big = sum(map(len, G)), [(x[:, 2:] - x[:, :2]).max(1) >= 200 if len(x) else np.zeros(0, bool) for x, _ in P]
    top = sum(int((iou(g, x).max(1) >= .5).sum()) for (x, _), g in zip(P, G) if len(g) and len(x))
    print("후보", sum(len(x) for x, _ in P), "· 후보에 들어 있는 갈변", f"{top}/{n}", round(time.time() - t0), "초", flush=True)

    def mix(a, g=G):
        Q = []
        for (x, s), v, k in zip(P, V, big):
            t = np.where(k, s, s ** (1 - a) * v ** a)
            o = np.argsort(-t)
            Q.append((x[o], t[o]))
        return Q, b.hits(Q, g)

    grid, half = (0, .2, .3, .4, .5, .6, .7, .8, .9), [range(0, len(G), 1)[:len(G) // 2], range(len(G))[len(G) // 2:]]
    R = {a: mix(a) for a in grid}
    for a in grid:
        Q0, h0 = mix(a, G0)
        v, o = b.ap(R[a][1], R[a][0], G), b.ap(h0, Q0, G0)
        print(f"a {a}: 확장 Val {v[0]:.4f} / mAP50 {v[1]:.4f} · 원래 Val {o[0]:.4f} · 전체 {(m68.OTHERS + o[0]) / 6:.4f}")
    for i in (0, 1):
        best = max(grid, key=lambda a: b.ap(R[a][1], R[a][0], G, half[i])[0])
        x, y0 = (b.ap(R[a][1], R[a][0], G, half[1 - i])[0] for a in (best, 0))
        print(f"절반 {i} 에서 고른 a {best} → 나머지 절반 {y0:.4f} → {x:.4f}")
    print(round(time.time() - t0), "초")


if __name__ == "__main__":
    main()
