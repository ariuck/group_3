"""여러 모델 × 네 방향 뒤집기를 합쳐 사진 한 장을 검사하는 검출기.

    det = EnsembleDetector.from_config("configs/best_model_v6.yaml")
    for d in det.predict(cv2.imread("사진.jpg")): print(d["class_name"], d["confidence"], d["box"])

전처리는 Validation 채점(scripts/29_fuse_models_v6.py)과 같다: 긴 변을 imgsz 로 맞추고 정사각형으로 채운다.
"""
from pathlib import Path
from typing import Dict, List, Sequence

import cv2
import numpy as np
import torch
import yaml
from ultralytics.data.augment import LetterBox
from ultralytics.nn.tasks import load_checkpoint
from ultralytics.utils.nms import non_max_suppression

from src import registry
from src.fusion import FLIPS, flip_images, unflip_boxes, weighted_box_fusion

PROJECT_ROOT = Path(__file__).resolve().parents[1]
NMS_IOU, NMS_CONF, MAX_DET = 0.7, 0.001, 300  # 채점과 같은 값. 판정 기준은 합친 뒤에 적용한다


class EnsembleDetector:
    def __init__(self, weights: Sequence, imgsz: int = 2240, flips: Sequence[str] = tuple(FLIPS), wbf_iou: float = 0.7,
                 conf: float = 0.25, class_conf: Dict[int, float] = None, device: str = None):
        if not weights:
            raise ValueError("Weight 가 1개 이상 필요합니다.")
        if not flips or set(flips) - set(FLIPS):
            raise ValueError(f"뒤집기는 {list(FLIPS)} 중에서 고릅니다: {list(flips)}")
        self.device = torch.device(device or ("cuda" if torch.cuda.is_available() else "cpu"))
        self.models = [load_checkpoint(str(w), device="cpu")[0].float().fuse(verbose=False).eval().to(self.device) for w in weights]
        self.names: Dict[int, str] = self.models[0].names
        if any(m.names != self.names for m in self.models):
            raise ValueError("모델마다 Class 이름이 다릅니다.")
        self.imgsz, self.flips, self.wbf_iou, self.conf = imgsz, tuple(flips), wbf_iou, conf
        self.class_conf = {int(k): float(v) for k, v in (class_conf or {}).items()}   # Class 별 판정 기준 (없으면 conf)
        if set(self.class_conf) - set(self.names):
            raise ValueError(f"없는 Class 의 판정 기준입니다: {sorted(set(self.class_conf) - set(self.names))}")

    @classmethod
    def from_config(cls, path, device: str = None):
        path = Path(path)
        cfg = yaml.safe_load((path if path.is_absolute() else PROJECT_ROOT / path).read_text(encoding="utf-8"))
        return cls([registry.find_weight(r) for r in cfg["models"]], cfg["imgsz"], cfg["flips"], cfg["wbf_iou"], cfg["conf"],
                   cfg.get("class_conf"), device)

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

    @torch.inference_mode()
    def predict_raw(self, image: np.ndarray):
        """BGR 사진 → 합친 (박스 xyxy 원본 좌표, 신뢰도, Class). 판정 기준을 적용하지 않은 값"""
        x, (px, py), (rx, ry) = self._prepare(image)
        preds = []
        for m in self.models:
            for f in self.flips:
                o = non_max_suppression(m(flip_images(x, f)), NMS_CONF, NMS_IOU, multi_label=True, max_det=MAX_DET)[0].cpu()
                preds.append((unflip_boxes(o[:, :4], f, self.imgsz, self.imgsz).numpy(), o[:, 4].numpy(), o[:, 5].numpy()))
        box, conf, cls = weighted_box_fusion(preds, self.wbf_iou, MAX_DET) if len(preds) > 1 else preds[0]
        box = (np.asarray(box, np.float32).reshape(-1, 4) - [px, py, px, py]) / [rx, ry, rx, ry]
        h0, w0 = image.shape[:2]
        return np.clip(box, 0, [w0, h0, w0, h0]), np.asarray(conf), np.asarray(cls).astype(int)

    def threshold(self, class_id: int) -> float:
        return self.class_conf.get(int(class_id), self.conf)

    def predict(self, image: np.ndarray) -> List[dict]:
        """판정 기준을 넘은 박스만. 기준은 Class 별 class_conf, 없으면 conf"""
        return [{"class_id": int(k), "class_name": self.names[int(k)], "confidence": round(float(c), 4), "box": [round(float(v), 1) for v in b]}
                for b, c, k in zip(*self.predict_raw(image)) if c >= self.threshold(k)]
