"""학습 중 즉석 합성 — 학습 사진을 불러올 때마다 갈변 반점과 G17 이물을 그 자리에서 붙인다.

미리 사진을 만들어 저장하면(3만 장 ≈ 9시간 · 90GB) 이 PC 에서 너무 오래 걸린다. 대신 Ultralytics 학습 데이터셋이 사진을
불러온 직후(mosaic 등 증강 전)에 붙이므로, epoch 마다 다른 합성 사진이 나온다. 붙이는 방법은 src/synth_v6.py 와 같다
(반점: spot_variant · 이물: vary). 크기는 불러온 사진의 배율에 맞춘다.

scripts/22_train_v6.py 가 학습용 데이터셋에만 켠다 (Validation 은 그대로).
"""
import random
from pathlib import Path

import cv2
import numpy as np
from ultralytics.data.dataset import YOLODataset

from src import synth_v6

BROWNING = 5


class OnlineSynth:
    """label(불러온 사진 + 정규화 xywh 박스)에 반점 · 이물을 붙여 돌려준다. 원본 사진 배열은 바꾸지 않는다 (mosaic 버퍼 보호)"""

    def __init__(self, yolo_dir, no_cabbage_stems, prob=0.9, spots=3, size_px=(18, 45), src_max_px=200, objects=True):
        self.srcs = [s for s, _ in synth_v6.spot_sources(yolo_dir, src_max_px)]
        self.objs = synth_v6.load_objects(Path(yolo_dir), no_cabbage_stems)[0] if objects else {}
        self.others = [c for c in synth_v6.OBJ_CLASSES if c != "0" and self.objs.get(c)]
        self.skip = frozenset(no_cabbage_stems)
        self.prob, self.spots, self.size_px = prob, spots, size_px

    def eligible(self, label):
        """배추가 있고 갈변이 없는 실제 Train 사진만 (정상 김치 사진 · 배추 없는 G17 · 이미 갈변이 있는 사진은 그대로)"""
        f = str(label["im_file"])
        return "yolo_v6_normal" not in f and Path(f).stem not in self.skip and not (np.asarray(label["cls"]) == BROWNING).any()

    def __call__(self, label, rng=random):
        if not self.eligible(label) or rng.random() >= self.prob:
            return label
        img = label["img"].copy()
        h, w = img.shape[:2]
        r = h / label["ori_shape"][0]
        sat = cv2.cvtColor(img, cv2.COLOR_BGR2HSV)[..., 1]
        old = np.asarray(label["bboxes"], np.float32).reshape(-1, 4)
        taken = [(x * w, y * h, bw * w / 2 + 40 * r, bh * h / 2 + 40 * r) for x, y, bw, bh in old]
        boxes, classes = [], []
        win = max(4, int(60 * r))
        for _ in range(self.spots):
            v = None
            while v is None:
                v = synth_v6.spot_variant(self.srcs[rng.randrange(len(self.srcs))], rng, (self.size_px[0] * r, self.size_px[1] * r))
            p, a, bw, bh, ox, oy = v
            ph, pw = p.shape[:2]
            if pw >= w * 0.9 or ph >= h * 0.9:
                continue
            for _try in range(100):
                x, y = rng.randint(int(w * 0.05), int(w * 0.95) - pw), rng.randint(int(h * 0.05), int(h * 0.95) - ph)
                mx, my = x + pw / 2, y + ph / 2
                if sat[max(0, int(my) - win):int(my) + win, max(0, int(mx) - win):int(mx) + win].mean() < 60:   # 배추 위만
                    continue
                if any(abs(mx - tx) < tw + pw / 2 and abs(my - ty) < th + ph / 2 for tx, ty, tw, th in taken):
                    continue
                aa = a[..., None]
                img[y:y + ph, x:x + pw] = np.clip(img[y:y + ph, x:x + pw] * (1 - aa) + p[..., ::-1].astype(np.float32) * aa, 0, 255).astype(np.uint8)
                boxes.append(((x + ox) / w, (y + oy) / h, bw / w, bh / h))
                classes.append(BROWNING)
                taken.append((mx, my, pw / 2 + 40 * r, ph / 2 + 40 * r))
                break
        if self.objs:
            for c in ("0", rng.choice(self.others)):
                p, a = synth_v6.vary(*rng.choice(self.objs[c]), rng)
                nw, nh = max(2, round(a.shape[1] * r)), max(2, round(a.shape[0] * r))
                p, a = cv2.resize(p, (nw, nh), interpolation=cv2.INTER_AREA), cv2.resize(a, (nw, nh), interpolation=cv2.INTER_AREA)
                if nw >= w * 0.9 or nh >= h * 0.9:
                    continue
                margin = synth_v6.MARGIN * r
                for _try in range(100):
                    x, y = rng.randint(int(w * 0.05), int(w * 0.95) - nw), rng.randint(int(h * 0.05), int(h * 0.95) - nh)
                    mx, my = x + nw / 2, y + nh / 2
                    if any(abs(mx - tx) < tw + nw / 2 + margin and abs(my - ty) < th + nh / 2 + margin for tx, ty, tw, th in taken):
                        continue
                    if (sat[y:y + nh, x:x + nw] >= synth_v6.CABBAGE_SAT).mean() < 0.6:
                        continue
                    aa = a[..., None]
                    img[y:y + nh, x:x + nw] = np.clip(img[y:y + nh, x:x + nw] * (1 - aa) + p * aa, 0, 255).astype(np.uint8)
                    ys, xs = np.where(a > 0.5)
                    if len(xs):
                        bx0, bx1, by0, by1 = x + xs.min(), x + xs.max() + 1, y + ys.min(), y + ys.max() + 1
                        boxes.append(((bx0 + bx1) / 2 / w, (by0 + by1) / 2 / h, (bx1 - bx0) / w, (by1 - by0) / h))
                        classes.append(int(c))
                        taken.append((mx, my, nw / 2, nh / 2))
                    break
        if boxes:
            label["bboxes"] = np.vstack([old, np.array(boxes, np.float32)])
            label["cls"] = np.vstack([np.asarray(label["cls"], np.float32).reshape(-1, 1), np.array(classes, np.float32).reshape(-1, 1)])
        label["img"] = img
        return label


class SynthYOLODataset(YOLODataset):
    """synth 속성이 있으면 불러온 사진마다 즉석 합성 (Dataloader 프로세스에서도 이 클래스로 되살아나도록 모듈 최상위에 둔다)"""
    synth = None

    def update_labels_info(self, label):
        if self.synth is not None:
            label = self.synth(label)
        return super().update_labels_info(label)
