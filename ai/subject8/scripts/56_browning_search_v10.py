"""갈변(Class 5) 조합 탐색: 모델 × 보는 방법마다 v10 Val 예측을 한 번만 저장(cache)하고, 조합은 저장한 예측으로 채점한다.

    .venv/bin/python scripts/56_browning_search_v10.py cache <view> <flips: none 또는 none,h,v,hv> <실행 이름 | .pt> ...
    view = t1408 (원본 조각, 최종 후보와 같음) · t1408s (조각 자리를 반 칸 옮김) · t1120u · t939u (작은 조각을 1408 로 키워 봄)

Val 만 읽는다. Test · Bridge Holdout 은 읽지 않는다.
"""
import os
import pickle
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
os.chdir(ROOT)
import cv2  # noqa: E402
import numpy as np  # noqa: E402
import torch  # noqa: E402
from torchvision.ops import batched_nms, box_iou  # noqa: E402

CACHE, VAL, C = ROOT / "data/yolo_v10_cache", ROOT / "data/yolo_v10", 5
FLIPS = ("none", "h", "v", "hv")
VIEWS = {"t1408": (1408, 0), "t1408s": (1408, 1), "t1120u": (1120, 0), "t939u": (939, 0)}   # 조각 크기, 자리 옮김
NET, MERGE_IOU, MAX_DET = 1408, 0.6, 300
IOUV = np.linspace(0.5, 0.95, 10)


def windows(w, h, tile, shift):
    from src.ensemble import tile_windows
    if not shift:
        return tile_windows(w, h, tile)
    xs, ys = (np.linspace(0, max(0, n - tile), int(np.ceil(n / tile)) + 1).round().astype(int) for n in (w, h))
    return [(int(x), int(y)) for y in ys for x in xs]


@torch.inference_mode()
def look(m, im, view, flips):
    from ultralytics.utils.nms import non_max_suppression
    from src.fusion import flip_images, unflip_boxes
    tile, shift = VIEWS[view]
    (h0, w0), wins = im.shape[:2], windows(im.shape[1], im.shape[0], tile, shift)
    x = np.stack([im[y:y + tile, a:a + tile] if tile == NET else cv2.resize(im[y:y + tile, a:a + tile], (NET, NET), interpolation=cv2.INTER_CUBIC)
                  for a, y in wins])
    x = torch.from_numpy(x[..., ::-1].transpose(0, 3, 1, 2).copy()).cuda().float() / 255
    out = {}
    for f in flips:
        found = []
        # 반정밀도(fp16)는 쓰지 않는다: 1024 를 넘는 좌표가 1px 단위로 뭉개져 작은 갈변 점수가 0.015 떨어진다
        raw = torch.cat([r[0] if isinstance(r, (tuple, list)) else r for r in (m(flip_images(q, f)) for q in x.split(4))])
        for o, (a, y) in zip(non_max_suppression(raw, 0.001, 0.7, max_det=MAX_DET), wins):
            o = o.cpu()
            o = o[o[:, 5] == C]
            o[:, :4] = unflip_boxes(o[:, :4], f, NET, NET).clamp(0, NET) * (tile / NET) + torch.tensor([a, y, a, y])
            found.append(o)
        o = torch.cat(found)
        o = o[batched_nms(o[:, :4], o[:, 4], o[:, 5], MERGE_IOU)[:MAX_DET]].numpy()
        out[f] = (np.clip(o[:, :4], 0, [w0, h0, w0, h0]).astype(np.float32), o[:, 4])
    return out


def cache(view, names, flips):
    from ultralytics.nn.tasks import load_checkpoint
    from src import registry
    images = sorted((VAL / "images/val").glob("*.jpg"))
    path = lambda n, f: CACHE / f"{Path(n).stem}__{view}_{f}.pkl"  # noqa: E731
    todo = [n for n in names if not all(path(n, f).exists() for f in flips)]
    ims = [cv2.imread(str(p)) for p in images] if todo else []
    for n in todo:
        t = time.time()
        w = Path(n) if n.endswith(".pt") else registry.find_weight(n)
        m = load_checkpoint(str(w), device="cpu")[0].float().fuse(verbose=False).eval().cuda()
        res = [look(m, im, view, flips) for im in ims]
        for f in flips:
            pickle.dump([r[f] for r in res], open(path(n, f), "wb"))
        print("done", view, Path(n).stem, round(time.time() - t), "초", flush=True)


# ---- 채점 (캐시만 사용) ----
def truth():
    out = []
    for f in sorted((VAL / "images/val").glob("*.jpg")):
        h, w = cv2.imread(str(f)).shape[:2]
        p = VAL / "labels/val" / f"{f.stem}.txt"
        a = np.array([list(map(float, s.split())) for s in p.read_text().splitlines() if s.strip()] if p.is_file() else [], np.float32).reshape(-1, 5)
        a = a[a[:, 0] == C]
        out.append(np.stack([(a[:, 1] - a[:, 3] / 2) * w, (a[:, 2] - a[:, 4] / 2) * h, (a[:, 1] + a[:, 3] / 2) * w, (a[:, 2] + a[:, 4] / 2) * h], 1))
    return out


def hits(preds, gts):
    from ultralytics.engine.validator import BaseValidator
    M = type("M", (), {"iouv": torch.tensor(IOUV)})()
    out = []
    for (b, _), g in zip(preds, gts):
        h = np.zeros((len(b), 10), bool)
        if len(b) and len(g):
            h = BaseValidator.match_predictions(M, torch.zeros(len(b)), torch.zeros(len(g)),
                                                box_iou(torch.as_tensor(g), torch.as_tensor(np.asarray(b, np.float32)))).numpy()
        out.append(h)
    return out


def ap(hit, preds, gts, idx=None):
    """(mAP50-95, mAP50). idx = 쓸 사진 번호"""
    from ultralytics.utils.metrics import ap_per_class
    idx = range(len(gts)) if idx is None else idx
    tp, cf = np.concatenate([hit[i] for i in idx]), np.concatenate([preds[i][1] for i in idx])
    n = sum(len(gts[i]) for i in idx)
    a = ap_per_class(tp, cf, np.zeros(len(cf)), np.zeros(n))[5][0]
    return float(a.mean()), float(a[0])


def load(name, view="t1408", flips=("none",)):
    return [pickle.load(open(CACHE / f"{name}__{view}_{f}.pkl", "rb")) for f in flips]


def fuse(sources, iou=0.7):
    from src.fusion import weighted_box_fusion
    out = []
    for per in zip(*sources):
        b, c, _ = weighted_box_fusion([(b, c, np.zeros(len(c))) for b, c in per], iou, MAX_DET) if len(per) > 1 else (*per[0], 0)
        out.append((np.asarray(b, np.float32).reshape(-1, 4), np.asarray(c)))
    return out


if __name__ == "__main__":
    if len(sys.argv) < 5 or sys.argv[1] != "cache":
        sys.exit(__doc__)
    cache(sys.argv[2], sys.argv[4:], sys.argv[3].split(","))
