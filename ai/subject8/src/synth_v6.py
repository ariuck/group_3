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


def _paste_objects_one(src, objs, others, rng, out_img, out_lbl):
    """반점 합성 사진 1장에 이물 2개(잎/종이 1 + 다른 Class 1)를 붙여 <stem>_obj 로 저장. 반환 {Class: 붙인 수}"""
    pasted = dict.fromkeys(OBJ_CLASSES, 0)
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
    return pasted


def paste_objects(yolo_dir, stems, base_images, out_dir, workers=1):
    """base_images(반점 합성 사진)마다 이물 2개(잎/종이 1 + 다른 Class 1)를 배추 위에 붙여 out_dir 에 저장한다.

    이미 있으면 그대로 쓴다. 같은 seed · 같은 Train 이면 어느 PC 에서나 같다. 반환 [사진 경로]
    다른 Class 도 함께 붙이는 이유: 잎/종이만 붙이면 "붙인 자국 = 잎/종이" 로 배울 수 있다.
    workers > 1 이면 사진마다 난수를 따로 써서 여러 프로세스로 만든다 (1 일 때와 사진은 다르지만 몇 개로 나눠도 같다)."""
    out_img, out_lbl = out_dir / "images" / "train", out_dir / "labels" / "train"
    done = out_dir / f"done_{len(base_images)}_seed{OBJ_SEED}{'_p' if workers > 1 else ''}.txt"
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
    if workers > 1:
        from multiprocessing import Pool
        with Pool(workers, initializer=_obj_init, initargs=(objs, others)) as pool:
            for got in pool.imap(_obj_job, [(src, out_img, out_lbl) for src in sorted(base_images)], chunksize=8):
                for c, n in got.items():
                    pasted[c] += n
    else:
        for src in sorted(base_images):
            for c, n in _paste_objects_one(src, objs, others, rng, out_img, out_lbl).items():
                pasted[c] += n
    done.write_text(f"pasted {pasted}\n", encoding="utf-8")
    print(f" 이물 합성 완료: 사진 {len(base_images)}장 · 붙인 수 {pasted}")
    return sorted(out_img.glob("*.jpg"))


# ── 정상 김치 사진 만들기 (2026-12-17) ──
# Train 은 659장 모두 이물이 있는 사진이라 "깨끗한 배추"만 있는 사진이 없다. 이물 박스(둘레 포함)를 같은 사진의 깨끗한 배추 조각으로
# 덮어 원본 크기의 정상 사진(빈 라벨 = 배경 사진)을 만든다. 크기를 바꾸지 않아야 학습 · 추론 배율이 같다.
NORMAL_SEED = 0
NORMAL_MARGIN = 0.2                  # 박스 둘레로 더 덮는 비율 (최소 16px). 경계의 이물 조각까지 덮는다


def _feather(h, w, f):
    """가장자리 f px 만 부드럽게 0 → 1 (가운데는 1). 덮는 자리의 이물은 가운데에 있으므로 완전히 가려진다"""
    a = np.zeros((h + 2 * f, w + 2 * f), np.float32)
    a[2 * f:h, 2 * f:w] = 1
    a = cv2.GaussianBlur(a, (0, 0), max(1.0, f / 2))[f:f + h, f:f + w]
    return np.clip(a / max(1e-6, a.max()), 0, 1)


def _band(img, x0, y0, x1, y1, f):
    """네모 (x0, y0, x1, y1) 안쪽 가장자리 f px 띠 (덮을 자리에서는 이물이 없는 둘레 부분)"""
    r = img[y0:y1, x0:x1]
    return np.concatenate([r[:f].reshape(-1, 3), r[-f:].reshape(-1, 3), r[f:-f, :f].reshape(-1, 3), r[f:-f, -f:].reshape(-1, 3)])


def _best_patch(lab, busy, box, f, rng, tries=60, step=4):
    """덮을 자리 둘레 띠와 색 · 밝기 분포가 가장 비슷한 깨끗한 조각의 왼쪽 위 좌표. 가까운 곳부터 찾고, 못 찾으면 None.

    lab · busy 는 1/step 로 줄인 것 (비교만 빠르게). 조각은 어떤 박스(둘레 포함)와도 겹치지 않는다.
    띠의 평균 · 표준편차 차이(LAB)가 크면 덮은 자리가 눈에 띄므로 버린다 (배추 자리에 바닥 조각 등)."""
    H, W = busy.shape
    x0, y0, x1, y1 = (v // step for v in box)
    bw, bh, f = x1 - x0, y1 - y0, max(1, f // step)
    if bw >= W or bh >= H or 2 * f >= min(bw, bh):
        return None
    want = _band(lab, x0, y0, x1, y1, f)
    wm, ws = want.mean(0), want.std(0)
    best, best_cost = None, 14.0                       # 이보다 다르면 덮은 자리가 눈에 띈다
    for radius in (3, 8, 1000):                        # 박스 크기의 3배 → 8배 → 사진 전체
        R = radius * max(bw, bh)
        for _ in range(tries):
            sx = rng.randint(max(0, x0 - R), min(W - bw, x0 + R))
            sy = rng.randint(max(0, y0 - R), min(H - bh, y0 + R))
            if busy[sy:sy + bh, sx:sx + bw].any():
                continue
            got = _band(lab, sx, sy, sx + bw, sy + bh, f)
            cost = float(np.abs(got.mean(0) - wm).sum() + 0.5 * np.abs(got.std(0) - ws).sum())
            if cost < best_cost:
                best, best_cost = (sx, sy), cost
        if best is not None:
            return best[0] * step, best[1] * step
    return None


def _erase_one(args):
    """사진 1장 → 정상 사진 최대 variants 장. 사진마다 seed 를 따로 써서 몇 개로 나눠 돌려도 결과가 같다"""
    yolo_dir, stem, out_img, out_lbl, variants = args
    rng = random.Random(f"{NORMAL_SEED}-{stem}")
    im = cv2.imread(str(yolo_dir / "images" / "train" / f"{stem}.jpg"))
    H, W = im.shape[:2]
    lab = cv2.cvtColor(cv2.resize(im, (W // 4, H // 4), interpolation=cv2.INTER_AREA), cv2.COLOR_BGR2LAB).astype(np.float32)
    boxes, busy = [], np.zeros((H, W), bool)
    for r in read_labels(yolo_dir / "labels" / "train" / f"{stem}.txt"):
        cx, cy, w, h = float(r[1]) * W, float(r[2]) * H, float(r[3]) * W, float(r[4]) * H
        m = max(16, NORMAL_MARGIN * max(w, h))
        x0, y0 = int(max(0, cx - w / 2 - m)), int(max(0, cy - h / 2 - m))
        x1, y1 = int(min(W, cx + w / 2 + m)), int(min(H, cy + h / 2 + m))
        boxes.append((x0, y0, x1, y1, int(m / 2)))
        busy[y0:y1, x0:x1] = True
    boxes.sort(key=lambda b: -(b[2] - b[0]) * (b[3] - b[1]))   # 큰 것부터 (자리 찾기가 어려운 것 먼저)
    small_busy = cv2.resize(busy.astype(np.uint8), (W // 4, H // 4), interpolation=cv2.INTER_NEAREST) > 0
    small_busy = cv2.dilate(small_busy.astype(np.uint8), np.ones((3, 3), np.uint8)) > 0   # 줄이면서 생기는 오차만큼 넓힘
    made = 0
    for v in range(variants):
        out, ok = im.astype(np.float32), True
        for x0, y0, x1, y1, f in boxes:
            got = _best_patch(lab, small_busy, (x0, y0, x1, y1), max(2, f), rng)
            if got is None:
                ok = False
                break
            sx, sy = got
            bw, bh = x1 - x0, y1 - y0
            patch = im[sy:sy + bh, sx:sx + bw].astype(np.float32)
            a = _feather(bh, bw, max(2, f))[..., None]
            out[y0:y1, x0:x1] = out[y0:y1, x0:x1] * (1 - a) + patch * a
        if not ok:
            continue
        cv2.imwrite(str(out_img / f"{stem}_normal{v}.jpg"), np.clip(out, 0, 255).astype(np.uint8), [cv2.IMWRITE_JPEG_QUALITY, 95])
        (out_lbl / f"{stem}_normal{v}.txt").write_text("", encoding="utf-8")
        made += 1
    return made


def erase_objects(yolo_dir, stems, out_dir, variants=4, workers=4):
    """stems(배추가 있는 Train 사진)마다 이물을 깨끗한 배추 조각으로 덮은 정상 사진을 variants 장씩 만든다 (빈 라벨).

    덮을 조각은 같은 사진에서 어떤 박스(둘레 포함)와도 겹치지 않고, 둘레 색이 덮을 자리와 가장 비슷한 곳을 고른다 (_best_patch).
    조각을 못 찾은 장은 건너뛴다. 이미 있으면 그대로 쓴다. 반환 [사진 경로]"""
    from multiprocessing import Pool
    out_img, out_lbl = out_dir / "images" / "train", out_dir / "labels" / "train"
    done = out_dir / f"done_{len(stems)}x{variants}_seed{NORMAL_SEED}.txt"
    if done.is_file():
        return sorted(out_img.glob("*.jpg"))
    out_img.mkdir(parents=True, exist_ok=True)
    out_lbl.mkdir(parents=True, exist_ok=True)
    jobs = [(Path(yolo_dir), stem, out_img, out_lbl, variants) for stem in sorted(stems)]
    with Pool(workers, initializer=_one_thread) as pool:
        made = sum(pool.map(_erase_one, jobs, chunksize=4))
    done.write_text(f"made {made} of {len(stems) * variants}\n", encoding="utf-8")
    print(f" 정상 사진 합성 완료: 사진 {len(stems)}장 × {variants} → {made}장 (덮을 조각을 못 찾은 {len(stems) * variants - made}장은 건너뜀)")
    return sorted(out_img.glob("*.jpg"))


# ── 변형 반점 붙이기 (scripts/11_train_v5.py make_synth2 에서 옮김, 2026-12-17) ──
# 사진 1장 단위 함수로 나눠 많이 만들 때 여러 프로세스로 돌린다. 차례대로 부르면 옮기기 전과 같은 사진이 나온다.
def spot_variant(patch, rng, size_px):
    """반점 하나를 다른 개체처럼: 크기 · 찌그러뜨림 · 회전 · 색 · 번짐. 반환 (RGB, alpha 0~1, 박스 w, h, 중심 x, y) · 반점이 안 보이면 None"""
    ph, pw = patch.shape[:2]
    target = rng.uniform(*size_px) * 1.25                              # 둘레 포함 크기
    s = target / max(ph, pw)
    sx, sy = s * rng.uniform(0.75, 1.3), s * rng.uniform(0.75, 1.3)   # 가로세로 따로 → 모양 변형
    p = cv2.resize(patch, (max(6, round(pw * sx)), max(6, round(ph * sy))), interpolation=cv2.INTER_AREA)
    ph, pw = p.shape[:2]
    ang, shear = rng.uniform(0, 360), rng.uniform(-0.25, 0.25)
    M = cv2.getRotationMatrix2D((pw / 2, ph / 2), ang, 1.0)
    M[0, 1] += shear
    cos, sin = abs(M[0, 0]), abs(M[0, 1])
    nw, nh = int(ph * sin + pw * cos) + 2, int(ph * cos + pw * sin) + 2
    M[0, 2] += nw / 2 - pw / 2
    M[1, 2] += nh / 2 - ph / 2
    p = cv2.warpAffine(p, M, (nw, nh), flags=cv2.INTER_LINEAR, borderMode=cv2.BORDER_REFLECT)
    # 반점 픽셀만 붙인다 (네모 · 원판 자국 방지): 패치 둘레(배추) 밝기보다 어두운 픽셀 = 반점, 경계는 살짝만 부드럽게
    L = cv2.cvtColor(p, cv2.COLOR_RGB2LAB)[..., 0].astype(np.float32)
    ring = np.concatenate([L[:2].ravel(), L[-2:].ravel(), L[:, :2].ravel(), L[:, -2:].ravel()])
    a = np.clip((np.median(ring) - L - 10) / 25, 0, 1)
    core = np.zeros((nh, nw), np.float32)
    cv2.ellipse(core, (nw // 2, nh // 2), (max(2, int(nw * 0.45)), max(2, int(nh * 0.45))), 0, 0, 360, 1.0, -1)
    a = cv2.GaussianBlur(a * core, (0, 0), 0.6)
    hsv = cv2.cvtColor(p, cv2.COLOR_RGB2HSV).astype(np.float32)
    hsv[..., 0] = (hsv[..., 0] + rng.uniform(-4, 4)) % 180             # 갈색 범위 안에서 색조
    hsv[..., 1] *= rng.uniform(0.8, 1.3)
    hsv[..., 2] *= rng.uniform(0.7, 1.05)                              # 진하게 쪽으로 (Val 반점은 진한 갈색)
    p = cv2.cvtColor(np.clip(hsv, 0, 255).astype(np.uint8), cv2.COLOR_HSV2RGB)
    if rng.random() < 0.25:
        p = cv2.GaussianBlur(p, (0, 0), rng.uniform(0.3, 0.7))         # 가끔 초점 흐림
    ys, xs = np.where(a > 0.3)
    if len(xs) < 6:
        return None   # 둘레보다 어두운 픽셀이 거의 없음 → 다른 원천으로
    cx, cy = (xs.max() + xs.min()) / 2, (ys.max() + ys.min()) / 2
    return p, a, float(xs.max() - xs.min() + 3), float(ys.max() - ys.min() + 3), cx, cy


def paste_spots(lp, rep_no, srcs, rng, nrng, yolo_dir, out_img, out_lbl, per_image, size_px):
    """갈변 없는 Train 사진(라벨 lp) 1장의 배추 위에 반점 per_image 개를 붙여 <stem>_r5sp<rep_no> 로 저장. 반환 붙인 수"""
    from PIL import Image
    im = np.asarray(Image.open(Path(yolo_dir) / "images" / "train" / f"{lp.stem}.jpg").convert("RGB")).astype(np.float32)
    H, W = im.shape[:2]
    sat = cv2.cvtColor(im.astype(np.uint8), cv2.COLOR_RGB2HSV)[..., 1]
    rows = read_labels(lp)
    taken = [(float(r[1]) * W, float(r[2]) * H, float(r[3]) * W / 2 + 40, float(r[4]) * H / 2 + 40) for r in rows]
    new, pasted = [], 0
    for _ in range(per_image):
        v = None
        while v is None:
            v = spot_variant(srcs[int(nrng.integers(len(srcs)))][0], rng, size_px)
        p, a, bw, bh, ox, oy = v
        ph, pw = p.shape[:2]
        for _try in range(200):
            x, y = rng.randint(int(W * 0.05), int(W * 0.95) - pw), rng.randint(int(H * 0.05), int(H * 0.95) - ph)
            mx, my = x + pw / 2, y + ph / 2
            if sat[max(0, int(my) - 60):int(my) + 60, max(0, int(mx) - 60):int(mx) + 60].mean() < 60:   # 배추 위만
                continue
            if any(abs(mx - tx) < tw + pw / 2 and abs(my - ty) < th + ph / 2 for tx, ty, tw, th in taken):
                continue
            im[y:y + ph, x:x + pw] = im[y:y + ph, x:x + pw] * (1 - a[..., None]) + p.astype(np.float32) * a[..., None]
            new.append(f"5 {(x + ox) / W:.6f} {(y + oy) / H:.6f} {bw / W:.6f} {bh / H:.6f}")   # 박스 = 실제로 붙은 반점 픽셀
            taken.append((mx, my, pw / 2 + 40, ph / 2 + 40))
            pasted += 1
            break
    Image.fromarray(np.clip(im, 0, 255).astype(np.uint8)).save(Path(out_img) / f"{lp.stem}_r5sp{rep_no}.jpg", quality=95)
    (Path(out_lbl) / f"{lp.stem}_r5sp{rep_no}.txt").write_text("\n".join([" ".join(r) for r in rows] + new) + "\n", encoding="utf-8")
    return pasted


_POOL_STATE = {}


def _one_thread():
    """프로세스 여러 개로 나눠 돌릴 때 OpenCV 가 프로세스마다 CPU 를 모두 쓰려고 해서 서로 느려지는 것을 막는다"""
    cv2.setNumThreads(1)


def _spot_init(srcs, cfg):
    _one_thread()
    _POOL_STATE.update(srcs=srcs, cfg=cfg)


def _spot_job(job):
    i, lp, rep_no, seed = job
    rng, nrng = random.Random(f"{seed}-{i}"), np.random.default_rng([seed, i])
    return paste_spots(lp, rep_no, _POOL_STATE["srcs"], rng, nrng, **_POOL_STATE["cfg"])


def paste_spots_parallel(picks, srcs, seed, workers, **cfg):
    """picks [(라벨 경로, 번호)] 를 여러 프로세스로. 사진마다 난수(seed, 순번)를 따로 써서 프로세스 수와 관계없이 같은 결과"""
    from multiprocessing import Pool
    jobs = [(i, lp, rep_no, seed) for i, (lp, rep_no) in enumerate(picks)]
    with Pool(workers, initializer=_spot_init, initargs=(srcs, cfg)) as pool:
        return sum(pool.imap(_spot_job, jobs, chunksize=8))


def _obj_init(objs, others):
    _one_thread()
    _POOL_STATE.update(objs=objs, others=others)


def _obj_job(job):
    src, out_img, out_lbl = job
    return _paste_objects_one(src, _POOL_STATE["objs"], _POOL_STATE["others"], random.Random(f"{OBJ_SEED}-{src.stem}"), out_img, out_lbl)


def spot_sources(yolo_dir, max_px=200):
    """Train 갈변 중 긴 변 max_px 미만인 것을 박스보다 25% 넓게 자른 RGB 패치 (make_synth2 와 같은 원천). 반환 [(패치, 긴 변)]"""
    from PIL import Image
    yolo_dir, srcs = Path(yolo_dir), []
    for lp in sorted((yolo_dir / "labels" / "train").glob("*.txt")):
        rows = [r for r in read_labels(lp) if r[0] == "5"]
        if not rows:
            continue
        im = np.asarray(Image.open(yolo_dir / "images" / "train" / f"{lp.stem}.jpg").convert("RGB"))
        H, W = im.shape[:2]
        for r in rows:
            cx, cy, w, h = float(r[1]) * W, float(r[2]) * H, float(r[3]) * W, float(r[4]) * H
            if max(w, h) >= max_px:
                continue
            x0, y0 = int(max(0, cx - w * 0.625)), int(max(0, cy - h * 0.625))
            x1, y1 = int(min(W, cx + w * 0.625)), int(min(H, cy + h * 0.625))
            srcs.append((im[y0:y1, x0:x1].copy(), max(w, h)))
    return srcs
