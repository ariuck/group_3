"""여러 모델 × 네 방향 뒤집기를 합쳐 사진 한 장을 검사하는 검출기. 한 Class(갈변)만 전담 모델 결과로 바꿀 수 있다.

    det = EnsembleDetector.from_config("configs/best_model_v8.yaml")
    for d in det.predict(cv2.imread("사진.jpg")): print(d["class_name"], d["confidence"], d["box"])

전처리는 Validation 채점(scripts/29_fuse_models_v6.py)과 같다: 긴 변을 imgsz 로 맞추고 정사각형으로 채운다.
전담 모델은 줄이지 않은 원본을 조각(tile)으로 잘라 본다 (scripts/31_browning_tiles_v6.py 의 swap 과 같은 방법).
"""
from pathlib import Path
from typing import Dict, List, Sequence

import cv2
import numpy as np
import torch
import yaml
from torchvision.ops import batched_nms
from ultralytics.data.augment import LetterBox
from ultralytics.nn.tasks import load_checkpoint
from ultralytics.utils.nms import non_max_suppression

from src import registry
from src.fusion import FLIPS, flip_images, unflip_boxes, weighted_box_fusion

PROJECT_ROOT = Path(__file__).resolve().parents[1]
NMS_IOU, NMS_CONF, MAX_DET = 0.7, 0.001, 300  # 채점과 같은 값. 판정 기준은 합친 뒤에 적용한다


def tile_windows(w: int, h: int, tile: int):
    """사진을 덮는 tile × tile 조각 자리 (x0, y0). 칸 수는 올림, 끝에 맞춰 고르게 (4848×2704 · 1408 → 4×2)"""
    xs, ys = (np.linspace(0, max(0, n - tile), int(np.ceil(n / tile))).round().astype(int) for n in (w, h))
    return [(int(x), int(y)) for y in ys for x in xs]


def replace_class(base, special, class_id: int):
    """base 에서 class_id 박스를 빼고 special 박스를 넣는다. 둘 다 (박스, 신뢰도, Class)"""
    keep = np.asarray(base[2]) != class_id
    return tuple(np.concatenate([np.asarray(b)[keep], np.asarray(s)]) for b, s in zip(base, special))


class EnsembleDetector:
    def __init__(self, weights: Sequence, imgsz: int = 2240, flips: Sequence[str] = tuple(FLIPS), wbf_iou: float = 0.7,
                 conf: float = 0.25, class_conf: Dict[int, float] = None, device: str = None, specialist: dict = None,
                 helper: dict = None, box_shift: Sequence[float] = None):
        """specialist: {"class_id", "weights", "tile", "merge_iou", "wbf_iou"} — 이 Class 는 전담 모델 결과만 쓴다 (없으면 안 씀)
        helper: {"class_id", "weights", "wbf_iou"} — 이 Class 만 기본 모델에 도우미 모델을 더해 합친다
        box_shift: 기본 모델 박스에 더하는 보정 [왼쪽, 위, 오른쪽, 아래] (원본 px). 전담 Class 에는 쓰지 않는다"""
        if not weights:
            raise ValueError("Weight 가 1개 이상 필요합니다.")
        if not flips or set(flips) - set(FLIPS):
            raise ValueError(f"뒤집기는 {list(FLIPS)} 중에서 고릅니다: {list(flips)}")
        self.device = torch.device(device or ("cuda" if torch.cuda.is_available() else "cpu"))
        load = lambda w: load_checkpoint(str(w), device="cpu")[0].float().fuse(verbose=False).eval().to(self.device)  # noqa: E731
        self.models = [load(w) for w in weights]
        self.names: Dict[int, str] = self.models[0].names
        if any(m.names != self.names for m in self.models):
            raise ValueError("모델마다 Class 이름이 다릅니다.")
        self.imgsz, self.flips, self.wbf_iou, self.conf = imgsz, tuple(flips), wbf_iou, conf
        self.class_conf = {int(k): float(v) for k, v in (class_conf or {}).items()}   # Class 별 판정 기준 (없으면 conf)
        if set(self.class_conf) - set(self.names):
            raise ValueError(f"없는 Class 의 판정 기준입니다: {sorted(set(self.class_conf) - set(self.names))}")
        self.specialist = dict(specialist) if specialist else None
        if self.specialist:
            if not self.specialist["weights"]:
                raise ValueError("전담 모델 Weight 가 1개 이상 필요합니다.")
            self.specialists, c = [load(w) for w in self.specialist["weights"]], self.specialist["class_id"]
            if any(m.names.get(c) != self.names.get(c) for m in self.specialists):
                raise ValueError(f"전담 모델의 Class {c} 이름이 다릅니다.")
        self.helper = dict(helper) if helper else None
        self.helpers = [load(w) for w in self.helper["weights"]] if self.helper else []
        if any(m.names != self.names for m in self.helpers):
            raise ValueError("도우미 모델의 Class 이름이 다릅니다.")
        if box_shift is not None and len(box_shift) != 4:
            raise ValueError("box_shift 는 숫자 4개입니다: [왼쪽, 위, 오른쪽, 아래]")
        self.box_shift = box_shift

    @classmethod
    def from_config(cls, path, device: str = None):
        path = Path(path)
        cfg = yaml.safe_load((path if path.is_absolute() else PROJECT_ROOT / path).read_text(encoding="utf-8"))
        find = lambda d: {**{k: v for k, v in d.items() if k != "models"}, "weights": [registry.find_weight(r) for r in d["models"]]} if d else None  # noqa: E731
        return cls([registry.find_weight(r) for r in cfg["models"]], cfg["imgsz"], cfg["flips"], cfg["wbf_iou"], cfg["conf"],
                   cfg.get("class_conf"), device, find(cfg.get("specialist")), find(cfg.get("helper")), cfg.get("box_shift"))

    def _prepare(self, image: np.ndarray):
        h0, w0 = image.shape[:2]
        r = self.imgsz / max(h0, w0)
        if r != 1:
            size = (min(int(np.ceil(w0 * r)), self.imgsz), min(int(np.ceil(h0 * r)), self.imgsz))
            image = cv2.resize(image, size, interpolation=cv2.INTER_LINEAR)
        h, w = image.shape[:2]
        pad = round((self.imgsz - w) / 2 - 0.1), round((self.imgsz - h) / 2 - 0.1)
        image = LetterBox((self.imgsz, self.imgsz), auto=False, scaleup=False)(image=image)
        x = torch.from_numpy(np.ascontiguousarray(image[..., ::-1].transpose(2, 0, 1)))[None].to(self.device).float() / 255
        return x, pad, (w / w0, h / h0)

    def _look(self, models, x):
        """모델 × 뒤집기마다 (박스 imgsz 좌표, 신뢰도, Class)"""
        preds = []
        for m in models:
            for f in self.flips:
                o = non_max_suppression(m(flip_images(x, f)), NMS_CONF, NMS_IOU, multi_label=True, max_det=MAX_DET)[0].cpu()
                preds.append((unflip_boxes(o[:, :4], f, self.imgsz, self.imgsz).numpy(), o[:, 4].numpy(), o[:, 5].numpy()))
        return preds

    @torch.inference_mode()
    def predict_raw(self, image: np.ndarray):
        """BGR 사진 → 합친 (박스 xyxy 원본 좌표, 신뢰도, Class). 판정 기준을 적용하지 않은 값"""
        x, (px, py), (rx, ry) = self._prepare(image)
        preds = self._look(self.models, x)
        out = weighted_box_fusion(preds, self.wbf_iou, MAX_DET) if len(preds) > 1 else preds[0]
        if self.helper:
            c = self.helper["class_id"]
            only = [tuple(v[p[2] == c] for v in p) for p in preds + self._look(self.helpers, x)]
            out = replace_class(out, weighted_box_fusion(only, self.helper["wbf_iou"], MAX_DET), c)
        box, conf, cls = out
        box = (np.asarray(box, np.float32).reshape(-1, 4) - [px, py, px, py]) / [rx, ry, rx, ry]
        if self.box_shift is not None:
            box = box + np.asarray(self.box_shift)
        h0, w0 = image.shape[:2]
        out = np.clip(box, 0, [w0, h0, w0, h0]), np.asarray(conf), np.asarray(cls).astype(int)
        return replace_class(out, self._predict_specialist(image), self.specialist["class_id"]) if self.specialist else out

    def _predict_specialist(self, image: np.ndarray):
        """전담 모델마다 원본 조각을 보고 → 조각끼리 NMS → 모델끼리 WBF. 전담 Class 박스만 (원본 좌표)"""
        sp, (h0, w0) = self.specialist, image.shape[:2]
        tile, c = sp["tile"], sp["class_id"]
        wins = tile_windows(w0, h0, tile)
        x = np.full((len(wins), tile, tile, 3), 114, np.uint8)        # 사진이 조각보다 작으면 남는 자리는 회색
        for i, (x0, y0) in enumerate(wins):
            part = image[y0:y0 + tile, x0:x0 + tile]
            x[i, :part.shape[0], :part.shape[1]] = part
        x = torch.from_numpy(np.ascontiguousarray(x[..., ::-1].transpose(0, 3, 1, 2)))
        preds = []
        for m in self.specialists:
            found = []
            for i, (x0, y0) in enumerate(wins):                       # 한 조각씩 (GPU 메모리)
                o = non_max_suppression(m(x[i:i + 1].to(self.device).float() / 255), NMS_CONF, NMS_IOU, max_det=MAX_DET)[0].cpu()
                o = o[o[:, 5] == c]
                o[:, :4] = o[:, :4].clamp(0, tile) + torch.tensor([x0, y0, x0, y0])
                found.append(o)
            o = torch.cat(found)
            o = o[batched_nms(o[:, :4], o[:, 4], o[:, 5], sp["merge_iou"])[:MAX_DET]]
            preds.append((o[:, :4].numpy(), o[:, 4].numpy(), o[:, 5].numpy()))
        box, conf, cls = weighted_box_fusion(preds, sp["wbf_iou"], MAX_DET) if len(preds) > 1 else preds[0]
        return np.clip(np.asarray(box, np.float32).reshape(-1, 4), 0, [w0, h0, w0, h0]), np.asarray(conf), np.asarray(cls).astype(int)

    def threshold(self, class_id: int) -> float:
        return self.class_conf.get(int(class_id), self.conf)

    def predict(self, image: np.ndarray) -> List[dict]:
        """판정 기준을 넘은 박스만. 기준은 Class 별 class_conf, 없으면 conf"""
        return [{"class_id": int(k), "class_name": self.names[int(k)], "confidence": round(float(c), 4), "box": [round(float(v), 1) for v in b]}
                for b, c, k in zip(*self.predict_raw(image)) if c >= self.threshold(k)]
