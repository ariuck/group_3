"""학습 없이 모델을 합치는 방법: 가중치 평균(모델 1개로 합치기) · WBF(여러 모델의 박스 합치기) · 뒤집기(한 모델이 사진을 네 방향으로 보기).

가중치 평균은 같은 Weight 에서 이어 학습한 모델끼리만 된다. 시작점이 다르면 (seed 가 다른 모델 등)
평균한 모델이 망가지므로 (Val mAP50-95 0.05 수준) 학습 기록의 시작 Weight 를 비교해 막는다.
"""
from pathlib import Path
from typing import List, Sequence, Tuple

import numpy as np
import torch

Pred = Tuple[np.ndarray, np.ndarray, np.ndarray]  # (박스 Nx4 xyxy, 신뢰도 N, Class N)
PRETRAINED = ("yolo11", "yolov8", "yolo26")       # COCO 사전학습에서 바로 시작한 모델은 같은 시작점으로 보지 않는다


def start_weight(ckpt: dict) -> str:
    """이 모델이 학습을 시작한 Weight 이름 (예: exp075_v6_cp2_seed1). PC 마다 폴더가 달라 이름만 비교한다"""
    return Path(str(ckpt["train_args"]["model"]).replace("\\", "/")).stem


def average_weights(paths: Sequence, out) -> Path:
    """같은 Weight 에서 이어 학습한 모델들의 가중치를 평균해 모델 1개로 저장한다 (반정밀도, 원본과 같은 형식)"""
    paths, out = [Path(p) for p in paths], Path(out)
    if len(paths) < 2 or len({p.resolve() for p in paths}) != len(paths):
        raise ValueError("서로 다른 Weight 가 2개 이상 필요합니다.")
    if out.exists():
        raise FileExistsError(f"이미 있는 Weight 입니다: {out} (덮어쓰지 않음)")
    ckpts = [torch.load(p, map_location="cpu", weights_only=False) for p in paths]
    starts = [start_weight(c) for c in ckpts]
    if len(set(starts)) != 1 or starts[0].startswith(PRETRAINED):
        raise ValueError("같은 Weight 에서 이어 학습한 모델끼리만 평균할 수 있습니다: "
                         + ", ".join(f"{p.stem} ← {s}" for p, s in zip(paths, starts)))
    states = [(c.get("ema") or c["model"]).float().state_dict() for c in ckpts]
    if any(s.keys() != states[0].keys() or any(s[k].shape != v.shape for k, v in states[0].items()) for s in states[1:]):
        raise ValueError("모델 구조가 서로 다릅니다.")
    mean = {k: torch.stack([s[k] for s in states]).mean(0) if v.is_floating_point() else v for k, v in states[0].items()}
    base = ckpts[0]
    model = base.get("ema") or base["model"]
    model.load_state_dict(mean)
    # 성능 기록은 재료 모델의 값이라 평균 모델에 남기지 않는다
    for key in ("best_fitness", "train_metrics", "train_results"):
        base[key] = None
    base.update(model=model.half(), ema=None, averaged_from=[p.stem for p in paths])
    out.parent.mkdir(parents=True, exist_ok=True)
    torch.save(base, out)
    return out


FLIPS = {"none": (), "h": (3,), "v": (2,), "hv": (2, 3)}  # 이름 → 뒤집을 축 (NCHW). 크기는 바꾸지 않는다 (축소하면 작은 갈변을 놓친다)


def flip_images(img: torch.Tensor, flip: str) -> torch.Tensor:
    """NCHW 사진 묶음을 좌우(h) · 상하(v) · 둘 다(hv) 뒤집는다"""
    return torch.flip(img, FLIPS[flip]) if FLIPS[flip] else img


def unflip_boxes(boxes, flip: str, height: int, width: int):
    """뒤집은 사진에서 나온 xyxy 박스를 원래 방향 좌표로 되돌린다 (numpy · torch 모두)"""
    out = boxes.clone() if isinstance(boxes, torch.Tensor) else np.array(boxes, copy=True)
    if 3 in FLIPS[flip]:
        out[:, 0], out[:, 2] = width - boxes[:, 2], width - boxes[:, 0]
    if 2 in FLIPS[flip]:
        out[:, 1], out[:, 3] = height - boxes[:, 3], height - boxes[:, 1]
    return out


def _iou(box: np.ndarray, boxes: np.ndarray) -> np.ndarray:
    iw = np.clip(np.minimum(boxes[:, 2], box[2]) - np.maximum(boxes[:, 0], box[0]), 0, None)
    ih = np.clip(np.minimum(boxes[:, 3], box[3]) - np.maximum(boxes[:, 1], box[1]), 0, None)
    inter = iw * ih
    area = (boxes[:, 2] - boxes[:, 0]) * (boxes[:, 3] - boxes[:, 1])
    return inter / (area + (box[2] - box[0]) * (box[3] - box[1]) - inter + 1e-9)


def weighted_box_fusion(preds: List[Pred], iou: float = 0.7, max_det: int = 300) -> Pred:
    """모델별 예측을 합친다. 같은 Class 의 겹친 박스를 신뢰도로 가중 평균해 하나로 만든다.

    신뢰도 = 모델마다 가장 높은 신뢰도의 합 / 전체 모델 수. 일부 모델만 찾은 박스는 신뢰도가 낮아지므로
    단일 모델에서 정한 판정 기준(conf)을 그대로 쓰면 안 된다.
    """
    n_models = len(preds)
    if not n_models:
        raise ValueError("합칠 예측이 없습니다.")
    boxes = np.concatenate([np.asarray(p[0], np.float64).reshape(-1, 4) for p in preds])
    conf = np.concatenate([np.asarray(p[1], np.float64).reshape(-1) for p in preds])
    cls = np.concatenate([np.asarray(p[2]).reshape(-1).astype(int) for p in preds])
    src = np.concatenate([np.full(len(p[1]), i) for i, p in enumerate(preds)])
    out = []
    for c in np.unique(cls):
        idx = np.flatnonzero(cls == c)
        idx = idx[np.argsort(-conf[idx], kind="stable")]
        fused, groups = np.zeros((0, 4)), []
        for i in idx:
            j = -1
            if groups:
                u = _iou(boxes[i], fused)
                j = int(u.argmax()) if u.max() > iou else -1
            if j < 0:
                groups.append([i])
                fused = np.vstack([fused, boxes[i]])
            else:
                groups[j].append(i)
                fused[j] = np.average(boxes[groups[j]], axis=0, weights=conf[groups[j]])
        for g, box in zip(groups, fused):
            score = sum(max(conf[i] for i in g if src[i] == m) for m in {int(src[i]) for i in g}) / n_models
            out.append((score, int(c), box))
    out.sort(key=lambda r: -r[0])
    out = out[:max_det]
    return (np.array([r[2] for r in out], np.float32).reshape(-1, 4), np.array([r[0] for r in out], np.float32),
            np.array([r[1] for r in out], int))
