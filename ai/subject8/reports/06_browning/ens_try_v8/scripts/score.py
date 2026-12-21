"""캐시한 예측으로 조합을 채점 (scripts/30_predict_best_v6.py check_val 과 같은 방식). Val 만 쓴다.

recipe = {class_id: (sources, wbf_iou)} , sources = ["model__view_flip", ...]
"""
import pickle
import sys
from functools import lru_cache
from pathlib import Path

WT = Path("/tmp/claude-1000/s/429191555669/scratchpad/sb/ai/subject8")
sys.path.insert(0, str(WT))
import cv2  # noqa: E402
import numpy as np  # noqa: E402
import torch  # noqa: E402
from ultralytics.engine.validator import BaseValidator  # noqa: E402
from ultralytics.utils.metrics import ap_per_class, box_iou  # noqa: E402

from src.fusion import weighted_box_fusion  # noqa: E402

CACHE = Path(__file__).parent / "cache"
VAL = WT / "data" / "yolo_v8"
IMAGES = sorted((VAL / "images" / "val").glob("*.jpg"))
NAMES = {0: "leaf_paper", 1: "plastic_stone_metal", 2: "branch", 3: "insect", 5: "disease_browning", 6: "green_onion_pepper"}
FLIPS = ("none", "h", "v", "hv")


def _gts():
    out = []
    for f in IMAGES:
        h, w = cv2.imread(str(f)).shape[:2]
        p = VAL / "labels" / "val" / f"{f.stem}.txt"
        rows = [list(map(float, ln.split())) for ln in p.read_text().splitlines() if ln.strip()] if p.is_file() else []
        a = np.array(rows, np.float32).reshape(-1, 5)
        b = np.stack([(a[:, 1] - a[:, 3] / 2) * w, (a[:, 2] - a[:, 4] / 2) * h, (a[:, 1] + a[:, 3] / 2) * w, (a[:, 2] + a[:, 4] / 2) * h], 1)
        out.append((b, a[:, 0].astype(int)))
    return out


GTS = None


def gts():
    global GTS
    if GTS is None:
        gp = CACHE.parent / "gts.pkl"
        if gp.exists():
            GTS = pickle.load(open(gp, "rb"))
        else:
            GTS = _gts()
            pickle.dump(GTS, open(gp, "wb"))
    return GTS


@lru_cache(maxsize=None)
def src(name):
    """per image, per class: (box, conf, cls)"""
    preds = pickle.load(open(CACHE / f"{name}.pkl", "rb"))
    out = []
    for b, c, k in preds:
        out.append({int(cl): (b[k == cl], c[k == cl], k[k == cl]) for cl in np.unique(k)})
    return out


def expand(models, views=("full",), flips=FLIPS):
    return [f"{m}__{v}_{f}" for m in models for v in views for f in flips]


def fuse(recipe):
    """recipe → per image (box, conf, cls)"""
    res = []
    empty = (np.zeros((0, 4), np.float32), np.zeros(0, np.float32), np.zeros(0, int))
    for i in range(len(IMAGES)):
        parts = []
        for c, (sources, iou) in recipe.items():
            preds = [src(s)[i].get(c, empty) for s in sources]
            if sum(len(p[1]) for p in preds) == 0:
                continue
            parts.append(weighted_box_fusion(preds, iou, 300) if len(preds) > 1 else preds[0])
        if parts:
            res.append(tuple(np.concatenate([np.asarray(p[j]).reshape((-1, 4) if j == 0 else (-1,)) for p in parts]) for j in range(3)))
        else:
            res.append(empty)
    return res


def score(preds, verbose=False):
    iouv = torch.linspace(0.5, 0.95, 10)
    matcher = type("M", (), {"iouv": iouv})()
    tp, conf, cls, gl_all = [], [], [], []
    for (box, cf, cl), (gb, gl) in zip(preds, gts()):
        hit = np.zeros((len(box), 10), bool)
        if len(box) and len(gl):
            hit = BaseValidator.match_predictions(matcher, torch.as_tensor(cl.astype(int)), torch.as_tensor(gl),
                                                  box_iou(torch.as_tensor(gb), torch.as_tensor(box.astype(np.float32)))).numpy()
        tp.append(hit); conf.append(cf); cls.append(cl); gl_all.append(gl)  # noqa: E702
    ap, ids = ap_per_class(np.concatenate(tp), np.concatenate(conf), np.concatenate(cls).astype(int), np.concatenate(gl_all))[5:7]
    per = {int(c): float(ap[i].mean()) for i, c in enumerate(ids)}
    return float(ap.mean()), per


def fmt(total, per):
    return f"all {total:.4f} | " + " ".join(f"{NAMES[c][:6]} {v:.3f}" for c, v in sorted(per.items()))


def run(recipe, label=""):
    t, p = score(fuse(recipe))
    print(f"{label:40s} {fmt(t, p)}", flush=True)
    return t, p
