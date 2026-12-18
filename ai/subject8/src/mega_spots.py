"""갈변 대량 합성: 조각(1408×1408)마다 다른 갈변을 새로 만들어 붙인다. 재료 · 색 · 모양은 모두 Train 에서만 가져온다.

갈변 종류
  patch   Train 작은 갈변을 크기 · 찌그러짐 · 회전 · 색을 바꿔 붙임
  shred   Train 큰 갈변의 안쪽을 작은 불규칙 모양으로 잘게 잘라 붙임
  stroke  진한 타원 · 휜 획 1~3개 (Train 작은 반점의 모양)
  streak  결을 따라 번진 얼룩 (Train 중간 갈변의 모양)
헷갈리는 것 (라벨 없음): 같은 모양의 초록 조각 · 흐린 그림자. 모양만 보고 갈변이라고 하지 않게 한다.
"""
import os
from pathlib import Path

import cv2
import numpy as np

from src.normal_crops import H, W, overlaps, read_boxes

KINDS, KIND_P = ("patch", "shred", "stroke", "streak"), (0.25, 0.2, 0.4, 0.15)
# mix: Train 작은 갈변 두 개를 휜 경계로 반씩 잘라 합친다 (새 모양 · 새 무늬). MEGA_MIX=확률 로 켤 때만 (기본 꺼짐)


def _kinds():
    mix = float(os.environ.get("MEGA_MIX", 0) or 0)
    if mix <= 0:
        return KINDS, KIND_P
    return KINDS + ("mix",), tuple(p * (1 - mix) for p in KIND_P) + (mix,)
BOX_PAD = (2, 5)   # 사람이 그린 박스처럼 반점보다 조금 넓게 (원본 px)


class Sources:
    """Train 갈변 조각과 진한 부분의 색 (BGR)"""

    def __init__(self, yolo_dir):
        self.small, self.big, self.colors = [], [], []
        y = Path(yolo_dir)
        for lp in sorted((y / "labels" / "train").glob("*.txt")):
            boxes = read_boxes(lp, "5")
            if not boxes:
                continue
            im = cv2.imread(str(y / "images" / "train" / f"{lp.stem}.jpg"))
            for x0, y0, x1, y1 in boxes:
                m = 0.12 * max(x1 - x0, y1 - y0)
                small = max(x1 - x0, y1 - y0) < 110
                if not small:
                    m = -0.15 * min(x1 - x0, y1 - y0)   # 큰 갈변은 안쪽만
                p = im[int(max(0, y0 - m)):int(min(H, y1 + m)), int(max(0, x0 - m)):int(min(W, x1 + m))].copy()
                if min(p.shape[:2]) < 8:
                    continue
                (self.small if small else self.big).append(p)
                if small:
                    flat = p.reshape(-1, 3)
                    v = flat.max(1)
                    self.colors.append(flat[v <= np.percentile(v, 12)].mean(0))


def _smooth_noise(rng, h, w, cell):
    n = rng.random((max(2, h // cell + 2), max(2, w // cell + 2))).astype(np.float32)
    return cv2.resize(n, (w, h), interpolation=cv2.INTER_CUBIC)


def _stroke_mask(rng, s, n, thick):
    """s×s 안에 휜 획 n개 (4배로 그려 부드럽게). 밖으로 나가 잘리지 않게 여백을 두고 그린 뒤 반점 둘레만 남긴다"""
    k = 4
    o = s * k
    m = np.zeros((2 * o, 2 * o), np.uint8)
    base = rng.uniform(0, 2 * np.pi)
    for _ in range(n):
        L = s * k * rng.uniform(0.25, 0.8 if n > 1 else 0.95)
        a = base + rng.normal(0, 0.7)
        c = np.array([float(o)] * 2) + (rng.uniform(-0.28, 0.28, 2) * s * k if n > 1 else 0)
        t = np.linspace(-0.5, 0.5, 60)
        bend = rng.uniform(-0.35, 0.35) * L
        pts = c + np.outer(t * L, [np.cos(a), np.sin(a)]) + np.outer((t ** 2 - 0.08) * bend, [-np.sin(a), np.cos(a)])
        w0 = thick * s * k * rng.uniform(0.6, 1.3)
        taper = rng.uniform(0.2, 0.9)
        for p, tt in zip(pts, t):
            r = max(2, w0 / 2 * (1 - taper * abs(2 * tt) ** 2) * (1 + 0.15 * np.sin(tt * 9 + base)))
            cv2.circle(m, tuple(int(v) for v in p), int(r), 255, -1)
    return cv2.resize(m, (2 * s, 2 * s), interpolation=cv2.INTER_AREA).astype(np.float32) / 255


def _stain_mask(rng, s):
    """한 방향으로 늘어난 노이즈를 잘라 만든 얼룩 — 결을 따라 번진 갈변"""
    n = 2 * s
    g = _smooth_noise(rng, n, n, 3) * 0.6 + _smooth_noise(rng, n, n, max(4, s // 5)) * 0.6
    g = cv2.GaussianBlur(g, (0, 0), sigmaX=max(1.5, s * rng.uniform(0.05, 0.14)), sigmaY=0.8)
    g = (g - g.mean()) / (g.std() + 1e-6)
    yy, xx = np.mgrid[-1:1:n * 1j, -1:1:n * 1j]
    env = np.clip(1.5 - 3.2 * np.hypot(xx / rng.uniform(0.7, 1.1), yy / rng.uniform(0.35, 1.0)), -2, 1)
    a = np.clip((g + env * 1.6 - rng.uniform(0.6, 1.3)) * 0.9, 0, 1).astype(np.float32)
    return cv2.warpAffine(a, cv2.getRotationMatrix2D((n / 2, n / 2), rng.uniform(0, 360), 1), (n, n))


def _patch(rng, src, s):
    """Train 작은 갈변 하나를 크기 · 찌그러짐 · 회전을 바꿔 → (색, alpha)"""
    p = src.small[rng.integers(len(src.small))]
    f = s / max(p.shape[:2])
    p = cv2.resize(p, (max(6, int(p.shape[1] * f * rng.uniform(0.75, 1.2))), max(6, int(p.shape[0] * f * rng.uniform(0.75, 1.2)))),
                   interpolation=cv2.INTER_AREA if f < 1 else cv2.INTER_CUBIC)
    h, w = p.shape[:2]
    n = int(np.hypot(h, w)) + 2
    M = cv2.getRotationMatrix2D((w / 2, h / 2), rng.uniform(0, 360), 1)
    M[:, 2] += [(n - w) / 2, (n - h) / 2]
    color = cv2.warpAffine(p, M, (n, n), flags=cv2.INTER_LINEAR, borderMode=cv2.BORDER_REFLECT).astype(np.float32)
    L = cv2.cvtColor(color.clip(0, 255).astype(np.uint8), cv2.COLOR_BGR2LAB)[..., 0].astype(np.float32)
    ring = np.concatenate([L[:2].ravel(), L[-2:].ravel(), L[:, :2].ravel(), L[:, -2:].ravel()])
    a = np.clip((np.median(ring) - L - 10) / 25, 0, 1)
    core = np.zeros((n, n), np.float32)
    cv2.ellipse(core, (n // 2, n // 2), (max(3, int(w * 0.47)), max(3, int(h * 0.47))), -0.0, 0, 360, 1.0, -1)
    return color, a * core


def _mix(rng, src, s):
    """작은 갈변 두 개를 같은 크기로 맞춰 휜 경계로 반씩 합친다 → (색, alpha)"""
    (c1, a1), (c2, a2) = _patch(rng, src, s), _patch(rng, src, s)
    n = max(a1.shape[0], a2.shape[0])
    c1, a1 = cv2.resize(c1, (n, n)), cv2.resize(a1, (n, n))
    c2, a2 = cv2.resize(c2, (n, n)), cv2.resize(a2, (n, n))
    yy, xx = np.mgrid[-1:1:n * 1j, -1:1:n * 1j]
    t = rng.uniform(0, 2 * np.pi)
    d = xx * np.cos(t) + yy * np.sin(t) + rng.uniform(-0.3, 0.3) + (_smooth_noise(rng, n, n, max(3, n // 4)) - 0.5) * 0.8
    m = np.clip(d * n / rng.uniform(4, 12) + 0.5, 0, 1)[..., None]   # 휜 경계, 폭 몇 px 로 부드럽게
    return c1 * m + c2 * (1 - m), a1 * m[..., 0] + a2 * (1 - m[..., 0])


def make_spot(rng, src):
    """→ (색 BGR float, alpha 0~1). 긴 변 12~150px (원본 px), 작은 것이 많게"""
    kinds, probs = _kinds()
    kind = rng.choice(kinds, p=probs)
    lo, hi = (40, 150) if kind == "streak" else (14, 90) if kind in ("patch", "shred", "mix") else (12, 60)
    s = int(round(np.exp(rng.uniform(np.log(lo), np.log(hi)))))
    c = src.colors[rng.integers(len(src.colors))]
    color = np.ones((2 * s, 2 * s, 3), np.float32) * c
    if kind == "patch":
        color, a = _patch(rng, src, s)
    elif kind == "mix":
        color, a = _mix(rng, src, s)
    elif kind == "shred":
        p = src.big[rng.integers(len(src.big))]
        k = int(min(min(p.shape[:2]), s * rng.uniform(1, 2.5)))
        y0, x0 = rng.integers(p.shape[0] - k + 1), rng.integers(p.shape[1] - k + 1)
        q = cv2.resize(p[y0:y0 + k, x0:x0 + k], (s, s), interpolation=cv2.INTER_AREA).astype(np.float32)
        color = q * (0.45 * c.mean() / max(q.mean(), 1) + 0.55 * rng.uniform(0.6, 0.95))   # 무늬는 남기고 반점만큼 어둡게
        yy, xx = np.mgrid[-1:1:s * 1j, -1:1:s * 1j]
        r = np.hypot(xx / rng.uniform(0.45, 1), yy / rng.uniform(0.45, 1))
        a = np.clip((0.7 - r + (_smooth_noise(rng, s, s, max(3, s // 4)) - 0.5) * 1.1) * 4, 0, 1) * np.clip((0.98 - np.maximum(abs(xx), abs(yy))) * s / 4, 0, 1)
    elif kind == "stroke":
        a = _stroke_mask(rng, s, int(rng.choice([1, 2, 3], p=[0.45, 0.35, 0.2])), rng.uniform(0.18, 0.5))
    else:
        a = _stain_mask(rng, s)
    if max(a.shape) > 50:   # 큰 반점은 속이 고르지 않다
        a = a * (0.55 + 0.45 * np.clip(_smooth_noise(rng, *a.shape, max(4, a.shape[0] // 9)) * 1.5, 0, 1))
    color = color + (_smooth_noise(rng, *a.shape, 4)[..., None] - 0.5) * rng.uniform(5, 40)
    hsv = cv2.cvtColor(color.clip(0, 255).astype(np.uint8), cv2.COLOR_BGR2HSV).astype(np.float32)
    hsv[..., 0] = np.where(hsv[..., 0] > 90, 10, hsv[..., 0]).clip(8, 34) + rng.uniform(-7, 2)   # 누런 ~ 짙은 갈색 안에서
    hsv[..., 1] = hsv[..., 1].clip(70) * rng.uniform(0.7, 1.35)
    hsv[..., 2] *= rng.uniform(0.6, 1.1)
    color = cv2.cvtColor(hsv.clip(0, 255).astype(np.uint8), cv2.COLOR_HSV2BGR).astype(np.float32)
    a = np.pad(a, 4)
    color = np.pad(color, ((4, 4), (4, 4), (0, 0)), mode="edge")
    a = cv2.GaussianBlur(a.astype(np.float32), (0, 0), rng.uniform(0.6, 1.4)) * rng.uniform(0.7, 1.0)
    return color, a


def make_decoy(rng):
    """라벨 없는 헷갈림: 짙은 초록 조각 또는 흐린 회색 그림자"""
    s = int(round(np.exp(rng.uniform(np.log(12), np.log(80)))))
    if rng.random() < 0.7:
        hsv = np.uint8([[[rng.integers(40, 72), rng.integers(110, 230), rng.integers(45, 130)]]])
        a = _stroke_mask(rng, s, int(rng.integers(1, 4)), rng.uniform(0.15, 0.5))
        a = cv2.GaussianBlur(a, (0, 0), rng.uniform(0.6, 1.2)) * rng.uniform(0.75, 1)
    else:
        hsv = np.uint8([[[rng.integers(25, 50), rng.integers(15, 60), rng.integers(80, 140)]]])
        a = _stroke_mask(rng, s, 1, rng.uniform(0.3, 0.6))
        a = cv2.GaussianBlur(a, (0, 0), max(2.0, s * 0.12)) * rng.uniform(0.15, 0.4)
    return np.ones((*a.shape, 3), np.float32) * cv2.cvtColor(hsv, cv2.COLOR_HSV2BGR)[0, 0].astype(np.float32), a


def _paste(rng, img, color, a, taken, min_contrast=0):
    """배추 위 빈 자리에 붙인다 → 붙인 반점의 박스 또는 None. 바탕의 밝기 결을 조금 남긴다."""
    h, w = a.shape
    T = img.shape[0]
    ys, xs = np.where(a > 0.25)
    if len(xs) >= 8:   # 빈 둘레를 잘라 낸다
        y0, y1, x0, x1 = max(0, ys.min() - 3), ys.max() + 4, max(0, xs.min() - 3), xs.max() + 4
        a, color = a[y0:y1, x0:x1], color[y0:y1, x0:x1]
        h, w = a.shape
        ys, xs = np.where(a > 0.25)
    if len(xs) < 8 or min(h, w) >= T:
        return None
    for _ in range(25):
        x, y = int(rng.integers(0, T - w)), int(rng.integers(0, T - h))
        box = (x + xs.min(), y + ys.min(), x + xs.max() + 1, y + ys.max() + 1)
        if any(overlaps(box, t, 12) for t in taken):
            continue
        bg = img[y:y + h, x:x + w]
        hsv = cv2.cvtColor(bg, cv2.COLOR_BGR2HSV)[a > 0.25]
        # 배추 위(바탕 트레이는 채도 약 25)이고 이미 어둡지 않은 곳
        if np.median(hsv[:, 1]) < 45 or np.percentile(hsv[:, 1], 15) < 35 or np.percentile(hsv[:, 2], 20) < 120:
            continue
        f = bg.astype(np.float32)
        grain = f / np.maximum(cv2.GaussianBlur(f, (0, 0), 3), 1)
        al = a[..., None]
        out = (f * (1 - al) + color * grain * al).clip(0, 255)
        core = a > 0.5 * a.max()
        if (f.mean(2) - out.mean(2))[core].mean() < min_contrast:
            continue   # 눈에 안 띄는 반점에 라벨을 붙이지 않는다
        img[y:y + h, x:x + w] = out.astype(np.uint8)
        return box
    return None


def decorate(rng, img, boxes, src):
    """조각에 갈변 0~6개 · 헷갈림 0~5개를 붙인다. boxes = 이미 있는 박스(px). → 새 갈변 박스(px)"""
    T, taken, new = img.shape[0], list(boxes), []
    for _ in range(int(rng.choice([0, 1, 2, 3, 4, 6], p=[0.12, 0.18, 0.25, 0.2, 0.15, 0.1]))):
        b = _paste(rng, img, *make_spot(rng, src), taken, min_contrast=rng.uniform(18, 35))
        if b:
            p = rng.uniform(*BOX_PAD, 4)
            b = (max(0, b[0] - p[0]), max(0, b[1] - p[1]), min(T, b[2] + p[2]), min(T, b[3] + p[3]))
            taken.append(b)
            new.append(b)
    for _ in range(int(rng.integers(0, 6))):
        b = _paste(rng, img, *make_decoy(rng), taken)
        if b:
            taken.append(b)
    return new
