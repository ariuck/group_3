"""갈변 안경: 학습 없이, 모델에 넣기 전 사진을 갈변이 도드라지게 바꾸면 갈변 확신도 순서가 좋아지는지 본다. Test 는 읽지 않는다.

    .venv/bin/python scripts/86_browning_glasses_v10.py   → data/yolo_v10_cache/glasses.pkl
contrast 둘레와의 차이를 1.5배 · glasses Train 사람 라벨 갈변의 색 방향으로 어두워진 만큼만 2배 · bright 밝게(감마 0.8) · dark 어둡게(감마 1.25)
adabn 사진마다 정규화 통계를 10% 섞음
"""
import importlib.util
import pickle
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import cv2
import numpy as np
import torch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
NAMES = ("exp306", "exp324")


def load(n, f):
    s = importlib.util.spec_from_file_location(n, ROOT / "scripts" / f)
    m = importlib.util.module_from_spec(s)
    s.loader.exec_module(m)
    return m


def direction():
    """갈변 안쪽 − 둘레 색 차이의 방향 (BGR). Train 라벨만"""
    from src.normal_crops import H, W, read_boxes
    d = []
    files = [p for p in sorted((ROOT / "data/yolo_v10/labels/train").glob("*.txt")) if read_boxes(p, "5")][::4]
    for p in files:
        im = cv2.imread(str(ROOT / f"data/yolo_v10/images/train/{p.stem}.jpg")).astype(np.float32)
        for x0, y0, x1, y1 in read_boxes(p, "5"):
            if max(x1 - x0, y1 - y0) > 60:
                continue
            q = im[max(0, int(y0) - 12):min(H, int(y1) + 12), max(0, int(x0) - 12):min(W, int(x1) + 12)].reshape(-1, 3)
            v = q.sum(1)
            d.append(q[v <= np.percentile(v, 8)].mean(0) - np.median(q, 0))
    d = np.median(d, 0)
    print("갈변 색 방향 (BGR)", d.round(1), "·", len(files), "장", flush=True)
    return d / np.linalg.norm(d)


def change(im, kind, d):
    if kind in ("plain", "adabn"):
        return im
    if kind in ("bright", "dark"):
        return cv2.LUT(im, (255 * (np.arange(256) / 255) ** (.8 if kind == "bright" else 1.25)).round().astype(np.uint8))
    f = im.astype(np.float32)
    small = cv2.resize(im, None, fx=.25, fy=.25, interpolation=cv2.INTER_AREA)
    diff = f - cv2.resize(cv2.medianBlur(small, 11), (im.shape[1], im.shape[0])).astype(np.float32)   # 둘레 약 44px 의 중앙값과 비교
    if kind == "contrast":
        f += .5 * diff
    else:
        f += np.clip(diff @ d.astype(np.float32), 0, None)[..., None] * d.astype(np.float32)
    return np.clip(f, 0, 255).astype(np.uint8)


def main():
    from ultralytics.nn.tasks import load_checkpoint
    b, registry = load("b56", "56_browning_search_v10.py"), __import__("src.registry", fromlist=["x"])
    d = direction()
    pts = [next((ROOT / "models/history/kimchi_v10").glob(f"{n}_*.pt")) for n in NAMES]
    nets = [load_checkpoint(str(p), device="cpu")[0].float().fuse(verbose=False).eval().cuda() for p in pts]
    ada = [load_checkpoint(str(p), device="cpu")[0].float().eval().cuda() for p in pts]
    bns = [[(m, m.running_mean.clone(), m.running_var.clone()) for m in a.modules() if isinstance(m, torch.nn.BatchNorm2d)] for a in ada]
    files = sorted((b.VAL / "images/val").glob("*.jpg"))
    kinds = ("plain", "contrast", "glasses", "bright", "dark", "adabn")
    out = {(n, k): [] for n in NAMES for k in kinds}

    def prep(p):
        im = cv2.imread(str(p))
        return {k: change(im, k, d) for k in kinds if k != "adabn"}
    with torch.inference_mode(), ThreadPoolExecutor(3) as ex:
        for i in range(0, len(files), 3):
            for v in ex.map(prep, files[i:i + 3]):
                for n, m, a, bn in zip(NAMES, nets, ada, bns):
                    for k in kinds:
                        if k != "adabn":
                            out[n, k].append(b.look(m, v[k], "t1408", ("none",))["none"])
                            continue
                        for q, mu, var in bn:
                            q.running_mean.copy_(mu), q.running_var.copy_(var)
                            q.momentum = .1
                            q.train()
                        y = np.stack([v["plain"][t:t + b.NET, s:s + b.NET] for s, t in b.windows(4848, 2704, b.NET, 0)][::3])
                        a(torch.from_numpy(y[..., ::-1].transpose(0, 3, 1, 2).copy()).cuda().float() / 255)
                        for q, _, _ in bn:
                            q.eval()
                        out[n, k].append(b.look(a, v["plain"], "t1408", ("none",))["none"])
            print(i + 3, "/", len(files), flush=True) if i % 30 == 0 else None
    pickle.dump(out, open(b.CACHE / "glasses.pkl", "wb"))


if __name__ == "__main__":
    main()
