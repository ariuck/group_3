"""kimchi_v6 이물 합성 — 배추 없이 이물만 찍은 사진(촬영 묶음 G17)의 이물을 오려 배추 위에 붙인다.

이유: 잎/종이(Class 0)는 Train 중앙값 178px, Val 361px 이고, Val 에 많은 "배추 위의 큰 구겨진 종이"가
Train 에서는 주로 배추 없는 G17 에 있다. G17 은 배경이 단순해서 박스 라벨만으로 이물 모양을 오려 낼 수 있다.

scripts/22_train_v6.py 가 반점 합성 사진(make_synth2) 위에 이어서 붙인다. 원천은 Train 뿐이고 Val · Test · Bridge 는 읽지 않는다.
"""
import random
from pathlib import Path

import cv2
import numpy as np

OBJ_CLASSES = ("0", "1", "2", "3")   # G17 에 있는 Class
OBJ_SCALE = (0.9, 1.3)               # 같은 카메라 · 같은 거리라 원본 크기 근처
OBJ_SEED = 0
CABBAGE_SAT = 60                     # 배추 위 판정 (make_synth2 와 같은 기준: 배경 S 약 25, 배추 70 이상)
MARGIN = 20                          # 기존 박스와 띄우는 거리 (px)


def read_labels(path):
    return [line.split() for line in Path(path).read_text(encoding="utf-8").splitlines() if line.strip()]


def cutout(im, box):
    """박스(cx, cy, w, h px) 안의 이물을 오린다. 반환 (BGR 패치, 0/1 마스크) · 깔끔하게 안 잘리면 None.

    박스 둘레의 배경 색을 평면으로 맞추고, 그 배경과 색 차이가 큰 픽셀을 이물로 본다."""
    H, W = im.shape[:2]
    cx, cy, w, h = box
    pad = max(12, int(0.15 * max(w, h)))
    x0, y0 = int(max(0, cx - w / 2 - pad)), int(max(0, cy - h / 2 - pad))
    x1, y1 = int(min(W, cx + w / 2 + pad)), int(min(H, cy + h / 2 + pad))
    patch = im[y0:y1, x0:x1]
    lab = cv2.cvtColor(patch, cv2.COLOR_BGR2LAB).astype(np.float32)
    hh, ww = lab.shape[:2]
    inside = np.zeros((hh, ww), bool)
    inside[int(max(0, cy - h / 2 - y0)):int(cy + h / 2 - y0) + 1, int(max(0, cx - w / 2 - x0)):int(cx + w / 2 - x0) + 1] = True
    outside = ~inside.ravel()
    if outside.sum() < 50:
        return None

    yy, xx = np.mgrid[0:hh, 0:ww]
    A = np.stack([np.ones(hh * ww), xx.ravel() / ww, yy.ravel() / hh], 1)
    bg = np.zeros_like(lab)
    for c in range(3):
        v, keep = lab[..., c].ravel(), outside.copy()
        for _ in range(3):   # 둘레에 낀 다른 물체는 빼고 다시 맞춘다
            coef = np.linalg.lstsq(A[keep], v[keep], rcond=None)[0]
            res = v - A @ coef
            keep = outside & (np.abs(res) < 2.5 * max(1.0, float(res[keep].std())))
        bg[..., c] = (A @ coef).reshape(hh, ww)
        if c == 0 and np.abs(res[outside]).mean() > 6:
            return None      # 둘레가 고르지 않음 (트레이 가장자리에 걸린 이물)

    diff = cv2.GaussianBlur(np.sqrt(((lab - bg) ** 2).sum(2)), (0, 0), 1)
    thr = float(np.clip(0.4 * np.percentile(diff[inside], 90), 5, 30))
    if thr <= 5:
        return None          # 박스 안이 거의 배경색 (가는 줄기 · 흰 플라스틱) → 배경까지 통째로 잘린다
    m = ((diff > thr) & inside).astype(np.uint8)
    k = max(5, int(0.05 * max(w, h)) | 1)
    m = cv2.morphologyEx(m, cv2.MORPH_CLOSE, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (k, k)))
    n, lb, st, _ = cv2.connectedComponentsWithStats(m)
    if n < 2:
        return None
    big = st[1:, cv2.CC_STAT_AREA].max()
    if big < 0.8 * m.sum():
        return None          # 여러 조각으로 갈라짐 (배경과 비슷한 흰 종이)
    m = np.isin(lb, [i for i in range(1, n) if st[i, cv2.CC_STAT_AREA] >= 0.1 * big]).astype(np.uint8)
    n, lb, st, _ = cv2.connectedComponentsWithStats(1 - m)   # 안쪽의 작은 구멍은 메운다
    for i in range(1, n):
        x, y, bw, bh, area = st[i]
        if x > 0 and y > 0 and x + bw < ww and y + bh < hh and area < 0.08 * m.sum():
            m[lb == i] = 1
    if max(w, h) > 80 and m.sum() > 0.25 * w * h:
        m = cv2.erode(m, np.ones((3, 3), np.uint8))          # 가장자리에 남은 배경 한 겹 제거

    ys, xs = np.where(m)
    if len(xs) < 50 or min((np.ptp(xs) + 1) / w, (np.ptp(ys) + 1) / h) < 0.7:
        return None          # 라벨 박스를 못 채움 → 일부만 잘림
    pts = np.vstack([c[:, 0] for c in cv2.findContours(m, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_NONE)[0]])
    solidity = m.sum() / max(1.0, cv2.contourArea(cv2.convexHull(pts)))
    strong = (diff[m > 0] > 2 * thr).mean()   # 배경과 확실히 다른 픽셀 비율
    if solidity < 0.85 and (thr < 12 or (thr < 20 and strong < 0.5)):
        return None          # 배경과 색이 비슷한데 모양도 성김 → 일부만 잘리거나 배경이 섞임 (흰 종이 · 돌 일부, 반투명 조각)
    return patch.copy(), m


def load_objects(yolo_dir, stems):
    """stems(배추 없는 Train 사진)의 이물을 오린다. 반환 {class: [(패치, 마스크)]}, 전체 박스 수"""
    out, total = {c: [] for c in OBJ_CLASSES}, 0
    for stem in sorted(stems):
        im = cv2.imread(str(yolo_dir / "images" / "train" / f"{stem}.jpg"))
        H, W = im.shape[:2]
        for r in read_labels(yolo_dir / "labels" / "train" / f"{stem}.txt"):
            if r[0] not in out:
                continue
            total += 1
            got = cutout(im, (float(r[1]) * W, float(r[2]) * H, float(r[3]) * W, float(r[4]) * H))
            if got:
                out[r[0]].append(got)
    return out, total


def vary(patch, mask, rng):
    """크기 · 방향 · 밝기를 바꾼다. 반환 (BGR float32, alpha 0~1) — 이물에 딱 맞게 자른 것"""
    s = rng.uniform(*OBJ_SCALE)
    if rng.random() < 0.5:
        patch, mask = patch[:, ::-1], mask[:, ::-1]
    h, w = mask.shape
    M = cv2.getRotationMatrix2D((w / 2, h / 2), rng.uniform(0, 360), s)
    cos, sin = abs(M[0, 0]), abs(M[0, 1])
    nw, nh = int(h * sin + w * cos) + 4, int(h * cos + w * sin) + 4
    M[0, 2] += nw / 2 - w / 2
    M[1, 2] += nh / 2 - h / 2
    p = cv2.warpAffine(np.ascontiguousarray(patch), M, (nw, nh), flags=cv2.INTER_LINEAR, borderMode=cv2.BORDER_REFLECT)
    a = cv2.warpAffine(np.ascontiguousarray(mask).astype(np.float32), M, (nw, nh), flags=cv2.INTER_LINEAR)
    a = np.clip(cv2.GaussianBlur(a, (0, 0), 0.8), 0, 1)
    p = np.clip(p.astype(np.float32) * rng.uniform(0.92, 1.1), 0, 255)
    ys, xs = np.where(a > 0.5)
    y0, y1, x0, x1 = max(0, ys.min() - 2), ys.max() + 3, max(0, xs.min() - 2), xs.max() + 3
    return p[y0:y1, x0:x1], a[y0:y1, x0:x1]


def paste_objects(yolo_dir, stems, base_images, out_dir):
    """base_images(반점 합성 사진)마다 이물 2개(잎/종이 1 + 다른 Class 1)를 배추 위에 붙여 out_dir 에 저장한다.

    이미 있으면 그대로 쓴다. 같은 seed · 같은 Train 이면 어느 PC 에서나 같다. 반환 [사진 경로]
    다른 Class 도 함께 붙이는 이유: 잎/종이만 붙이면 "붙인 자국 = 잎/종이" 로 배울 수 있다."""
    out_img, out_lbl = out_dir / "images" / "train", out_dir / "labels" / "train"
    done = out_dir / f"done_{len(base_images)}_seed{OBJ_SEED}.txt"
    if done.is_file():
        return sorted(out_img.glob("*.jpg"))
    out_img.mkdir(parents=True, exist_ok=True)
    out_lbl.mkdir(parents=True, exist_ok=True)
    rng = random.Random(OBJ_SEED)
    objs, total = load_objects(yolo_dir, stems)
    others = [c for c in OBJ_CLASSES if c != "0" and objs[c]]
    print(f" 이물 합성: 배추 없는 사진 {len(stems)}장의 이물 {total}개 중 깔끔하게 잘린 "
          + " · ".join(f"Class {c} {len(v)}개" for c, v in objs.items()))
    pasted = dict.fromkeys(OBJ_CLASSES, 0)
    for src in sorted(base_images):
        im = cv2.imread(str(src)).astype(np.float32)
        H, W = im.shape[:2]
        sat = cv2.cvtColor(im.astype(np.uint8), cv2.COLOR_BGR2HSV)[..., 1]
        rows = read_labels(src.parents[2] / "labels" / "train" / f"{src.stem}.txt")
        taken = [(float(r[1]) * W, float(r[2]) * H, float(r[3]) * W / 2, float(r[4]) * H / 2) for r in rows]
        for c in ("0", rng.choice(others)):
            p, a = vary(*rng.choice(objs[c]), rng)
            h, w = a.shape
            for _try in range(200):
                x, y = rng.randint(int(W * 0.05), int(W * 0.95) - w), rng.randint(int(H * 0.05), int(H * 0.95) - h)
                mx, my = x + w / 2, y + h / 2
                if any(abs(mx - tx) < tw + w / 2 + MARGIN and abs(my - ty) < th + h / 2 + MARGIN for tx, ty, tw, th in taken):
                    continue
                if (sat[y:y + h, x:x + w] >= CABBAGE_SAT).mean() < 0.6:   # 이물이 놓일 자리의 60% 이상이 배추
                    continue
                im[y:y + h, x:x + w] = im[y:y + h, x:x + w] * (1 - a[..., None]) + p * a[..., None]
                ys, xs = np.where(a > 0.5)
                bx0, bx1, by0, by1 = x + xs.min(), x + xs.max() + 1, y + ys.min(), y + ys.max() + 1
                rows.append([c, f"{(bx0 + bx1) / 2 / W:.6f}", f"{(by0 + by1) / 2 / H:.6f}", f"{(bx1 - bx0) / W:.6f}", f"{(by1 - by0) / H:.6f}"])
                taken.append((mx, my, w / 2, h / 2))
                pasted[c] += 1
                break
        name = f"{src.stem}_obj"
        cv2.imwrite(str(out_img / f"{name}.jpg"), np.clip(im, 0, 255).astype(np.uint8), [cv2.IMWRITE_JPEG_QUALITY, 95])
        (out_lbl / f"{name}.txt").write_text("\n".join(" ".join(r) for r in rows) + "\n", encoding="utf-8")
    done.write_text(f"pasted {pasted}\n", encoding="utf-8")
    print(f" 이물 합성 완료: 사진 {len(base_images)}장 · 붙인 수 {pasted}")
    return sorted(out_img.glob("*.jpg"))
