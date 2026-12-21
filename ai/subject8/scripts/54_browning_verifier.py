"""2단계 갈변 확인기 (kimchi_v10). GPU 전용.

    KIMCHI_DATA=v10 .venv/bin/python scripts/54_browning_verifier.py

왜: 탐지 모델이 신문지 글씨 · 작은 검은 점을 갈변으로 착각한다. 탐지된 갈변 박스를 잘라 "진짜 갈변인지" 한 번 더 본다.
방법: 사전학습 이미지 모델 DINOv2 ViT-S/14 (고정) 로 조각 특징을 뽑고, 그 위에 선형 분류기만 학습한다 (몇 초).
학습 자료 (Train 만, Val · Test 는 쓰지 않음):
  갈변   = Train 갈변 라벨 박스 전부
  아님   = 사람/Claude 가 '아님'으로 판정한 Train 자리 + Train 의 다른 Class 라벨 박스(나뭇가지 부스러기 · 신문지 글씨 등) + 라벨 없는 배경 조각
결과: models/history/kimchi_v10/browning_verifier.pt (선형 분류기) · 사진 단위 검증은 Train 사진 5묶음 교차검증으로 잰다.
"""
import importlib.util
import os
import random
import sys
from pathlib import Path

import cv2
import numpy as np
import torch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from src.inference import load_gt  # noqa: E402

_spec = importlib.util.spec_from_file_location("hn", ROOT / "scripts" / "52_hardneg_v10.py")
hn = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(hn)
W, H, SIZE = 4848, 2704, 224
Y = ROOT / "data" / "yolo_v10"
OUT = ROOT / "models" / "history" / "kimchi_v10" / "browning_verifier.pt"
if not torch.cuda.is_available():
    sys.exit("GPU 없음 — 멈춤")
DEV = "cuda"


def crop(img, x1, y1, x2, y2):
    """박스 중심, 박스 크기의 2배 (최소 64px) 정사각형 → 224."""
    cx, cy, s = (x1 + x2) / 2, (y1 + y2) / 2, max(64, 2 * max(x2 - x1, y2 - y1))
    a, b = int(max(0, cx - s / 2)), int(max(0, cy - s / 2))
    c, d = int(min(img.shape[1], cx + s / 2)), int(min(img.shape[0], cy + s / 2))
    return cv2.resize(img[b:d, a:c], (SIZE, SIZE), interpolation=cv2.INTER_AREA)


_MODEL = None


@torch.no_grad()
def features(crops):
    """DINOv2 특징 (원본 + 좌우 뒤집기 평균), L2 정규화."""
    global _MODEL
    if _MODEL is None:
        _MODEL = torch.hub.load("facebookresearch/dinov2", "dinov2_vits14", verbose=False).to(DEV).half().eval()
    mean = torch.tensor([0.485, 0.456, 0.406], device=DEV).view(1, 3, 1, 1)
    std = torch.tensor([0.229, 0.224, 0.225], device=DEV).view(1, 3, 1, 1)
    out = []
    for i in range(0, len(crops), 32):
        x = torch.from_numpy(np.stack([c[:, :, ::-1].copy() for c in crops[i:i + 32]])).to(DEV).permute(0, 3, 1, 2).float() / 255
        x = ((x - mean) / std).half()
        f = (_MODEL(x) + _MODEL(torch.flip(x, dims=[3]))).float() / 2
        out.append(torch.nn.functional.normalize(f, dim=1).cpu())
    return torch.cat(out)


def train_samples():
    rng = random.Random(0)
    neg_spots = {}
    for stem, *b in hn.negatives():
        neg_spots.setdefault(stem, []).append(b)
    crops, y, groups = [], [], []
    for gi, lp in enumerate(sorted((Y / "labels" / "train").glob("*.txt"))):
        img = cv2.imread(str(Y / "images" / "train" / f"{lp.stem}.jpg"))
        boxes = [(c, x1 * W, y1 * H, x2 * W, y2 * H) for c, x1, y1, x2, y2 in load_gt(lp)]
        items = [(1, b[1:]) for b in boxes if b[0] == 5]
        items += [(0, b) for b in neg_spots.get(lp.stem, [])]
        for c, x1, y1, x2, y2 in boxes:
            if c == 5:
                continue
            if max(x2 - x1, y2 - y1) > 120:   # 큰 종이 · 큰 줄기는 갈변 크기 창으로 안쪽 한 곳
                s = rng.uniform(20, 60)
                cx, cy = rng.uniform(x1 + s, max(x1 + s, x2 - s)), rng.uniform(y1 + s, max(y1 + s, y2 - s))
                items.append((0, (cx - s / 2, cy - s / 2, cx + s / 2, cy + s / 2)))
            else:
                items.append((0, (x1, y1, x2, y2)))
        for _ in range(2):   # 라벨 없는 배경 (김치)
            s = rng.uniform(20, 60)
            cx, cy = rng.uniform(100, W - 100), rng.uniform(100, H - 100)
            bb = (cx - s / 2, cy - s / 2, cx + s / 2, cy + s / 2)
            if not any(not (bb[2] < b[1] - 40 or bb[0] > b[3] + 40 or bb[3] < b[2] - 40 or bb[1] > b[4] + 40) for b in boxes):
                items.append((0, bb))
        for lab, b in items:
            crops.append(crop(img, *b)); y.append(lab); groups.append(gi)
    return crops, np.array(y), np.array(groups)


def fit(X, y, wd=1e-3, epochs=300):
    """로지스틱 회귀 (GPU). 갈변 · 아님 수가 달라 가중치로 맞춘다."""
    X, yt = X.to(DEV), torch.as_tensor(y, dtype=torch.float32, device=DEV)
    lin = torch.nn.Linear(X.shape[1], 1).to(DEV)
    opt = torch.optim.LBFGS(lin.parameters(), max_iter=epochs, line_search_fn="strong_wolfe")
    pw = torch.tensor((len(y) - y.sum()) / max(y.sum(), 1), device=DEV)

    def closure():
        opt.zero_grad()
        loss = torch.nn.functional.binary_cross_entropy_with_logits(lin(X).squeeze(1), yt, pos_weight=pw) + wd * lin.weight.pow(2).sum()
        loss.backward()
        return loss
    opt.step(closure)
    return lin.cpu()


def predict(lin, X):
    with torch.no_grad():
        return torch.sigmoid(lin(X).squeeze(1)).numpy()


def main():
    cache = ROOT / "data" / "yolo_v10_aug" / "verifier_train_feats.pt"   # 특징 캐시 (Git 제외)
    if cache.is_file():
        X, y, g = torch.load(cache, weights_only=False)
    else:
        crops, y, g = train_samples()
        X = features(crops)
        cache.parent.mkdir(parents=True, exist_ok=True)
        torch.save((X, y, g), cache)
    print(f"Train 조각: 갈변 {int(y.sum())} · 아님 {int((1 - y).sum())}", flush=True)
    best = None
    for wd in (1e-6, 1e-5, 1e-4, 1e-3):   # 사진 5묶음 교차검증 (같은 사진은 같은 묶음)
        p = np.zeros(len(y))
        for k in range(5):
            te = g % 5 == k
            p[te] = predict(fit(X[~te], y[~te], wd), X[te])
        acc = ((p >= 0.5) == y).mean()
        keep_pos = (p[y == 1] >= 0.2).mean()
        drop_neg = (p[y == 0] < 0.2).mean()
        print(f"wd {wd:g}: 정확도 {acc:.1%} · 기준 0.2 에서 갈변 유지 {keep_pos:.1%} · 아님 거름 {drop_neg:.1%}", flush=True)
        if keep_pos >= 0.97 and (best is None or drop_neg > best[2]):   # 진짜 갈변은 97% 이상 살리고, 그 안에서 가장 많이 거른다
            best = (wd, acc, drop_neg)
    lin = fit(X, y, best[0])
    OUT.parent.mkdir(parents=True, exist_ok=True)
    torch.save({"state_dict": lin.state_dict(), "wd": best[0], "cv_acc": float(best[1]), "backbone": "dinov2_vits14", "size": SIZE}, OUT)
    print(f"저장: {OUT.relative_to(ROOT)} (wd {best[0]:g}, 교차검증 정확도 {best[1]:.1%})")


def load():
    ck = torch.load(OUT, map_location="cpu")
    lin = torch.nn.Linear(384, 1)
    lin.load_state_dict(ck["state_dict"])
    return lin


if __name__ == "__main__":
    os.environ.setdefault("KIMCHI_DATA", "v10")
    main()
