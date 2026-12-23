"""학습 중에 갈변을 그 자리에서 합성하는 데이터셋. 저장하지 않으므로 용량이 들지 않고, 같은 조각도 볼 때마다 다르다."""
import os
from pathlib import Path

import cv2
import numpy as np
from ultralytics.data.dataset import YOLODataset
from ultralytics.models.yolo.detect import DetectionTrainer

from src.mega_spots import Sources, decorate

YOLO_DIR = Path(__file__).resolve().parents[1] / "data" / f"yolo_{os.environ.get('KIMCHI_DATA', 'v6')}"
YOLO_DIR = Path(os.environ.get("MEGA_SPOTS", YOLO_DIR))   # 갈변 재료를 가져올 사진 · 라벨 폴더 (라벨을 채운 판을 쓸 때 지정)
BROWNING = 5
_sources = None   # 작업 프로세스마다 한 번만 읽는다


class MegaDataset(YOLODataset):
    def update_labels_info(self, label):
        global _sources
        if _sources is None:
            cv2.setNumThreads(1)
            _sources = Sources(YOLO_DIR)
        # 이어 학습하면 작업 프로세스 seed 가 처음부터 다시 시작하므로 MEGA_SALT 로 다른 합성을 만든다
        rng = np.random.default_rng([int(os.environ.get("MEGA_SALT", 0)), np.random.randint(0, 2 ** 31)])   # Ultralytics 가 작업 프로세스마다 정한 seed 를 따른다
        img = label["img"].copy()   # 원본은 mosaic 버퍼가 다시 쓴다
        h, w = img.shape[:2]
        if h != w:
            raise ValueError(f"정사각 조각만 쓴다: {label['im_file']} {w}×{h}")
        b = label["bboxes"]   # 중심 x · y · 너비 · 높이 (비율)
        near = [tuple(v) for v in np.concatenate([(b[:, :2] - b[:, 2:] / 2) * w, (b[:, :2] + b[:, 2:] / 2) * w], 1)] if len(b) else []
        new = decorate(rng, img, near, _sources)
        if new:
            n = np.array(new, np.float32) / w
            add = np.concatenate([(n[:, :2] + n[:, 2:]) / 2, n[:, 2:] - n[:, :2]], 1)
            label["bboxes"] = np.concatenate([b.reshape(-1, 4), add]).astype(np.float32)
            label["cls"] = np.concatenate([label["cls"].reshape(-1, 1), np.full((len(new), 1), BROWNING, np.float32)]).astype(np.float32)
        label["img"] = img
        return super().update_labels_info(label)


class MegaTrainer(DetectionTrainer):
    def build_dataset(self, img_path, mode="train", batch=None):
        ds = super().build_dataset(img_path, mode, batch)
        if mode == "train":
            ds.__class__ = MegaDataset
        return ds
