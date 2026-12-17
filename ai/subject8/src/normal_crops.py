"""정상 김치 사진 만들기 — 이물이 없는 배추 부분만 오려 원본 크기(4848×2704) 한 장으로 잇는다.

이유: 900장에는 정상 사진이 0장이다. 원본 배율 그대로 1616×1352 조각 6개(3×2)를 이어, 이물이 없는 사진의 배율이 실제와 같게 한다.
빼는 것: 박스와 겹치는 조각 · 배추가 적은 조각 · kimchi_v3 개정 때 작은 갈변 반점 라벨을 지운 사진(라벨 없는 반점이 정상으로 들어가지 않게).
"""
import random
from pathlib import Path

import cv2
import numpy as np

W, H, CW, CH = 4848, 2704, 1616, 1352
MARGIN = 30           # 박스와 띄우는 거리 (px)
CABBAGE_SAT = 60      # 배추 판정 채도 (make_synth2 와 같은 기준)
MIN_CABBAGE = 0.7     # 조각에서 배추 픽셀이 차지하는 최소 비율
SPECK_MAX_PX = 100


def read_boxes(path, cls=None):
    """YOLO 라벨 → 원본 px (x0, y0, x1, y1) 목록"""
    out = []
    for r in (line.split() for line in Path(path).read_text(encoding="utf-8").splitlines()):
        if len(r) == 5 and (cls is None or r[0] == cls):
            x, y, w, h = float(r[1]) * W, float(r[2]) * H, float(r[3]) * W, float(r[4]) * H
            out.append((x - w / 2, y - h / 2, x + w / 2, y + h / 2))
    return out


def overlaps(a, b, margin=0):
    return a[0] < b[2] + margin and a[2] > b[0] - margin and a[1] < b[3] + margin and a[3] > b[1] - margin


def removed_speck_stems(label_dir, old_label_dir):
    """예전(교과 7) 라벨에는 작은 갈변이 있는데 지금 라벨에는 없는 사진"""
    old = {p.stem: p for p in Path(old_label_dir).rglob("*.txt") if p.name != "classes.txt"}
    if not old:
        raise FileNotFoundError(f"교과 7 최종 라벨이 없습니다: {old_label_dir}")
    out = set()
    for p in Path(label_dir).glob("*.txt"):
        cur = read_boxes(p, "5")
        for b in read_boxes(old[p.stem], "5") if p.stem in old else []:
            if max(b[2] - b[0], b[3] - b[1]) < SPECK_MAX_PX and not any(overlaps(b, c) for c in cur):
                out.add(p.stem)
    return out


def find_crops(image_dir, label_dir, old_label_dir, per_photo=1, seed=0):
    """사진마다 이물이 없는 배추 조각 위치를 찾는다 → [(사진 경로, x, y)]"""
    rng, skip, out = random.Random(seed), removed_speck_stems(label_dir, old_label_dir), []
    for lp in sorted(Path(label_dir).glob("*.txt")):
        if lp.stem in skip:
            continue
        boxes = read_boxes(lp)
        spots = [(x, y) for x in range(0, W - CW + 1, 202) for y in range(0, H - CH + 1, 169)
                 if not any(overlaps((x, y, x + CW, y + CH), b, MARGIN) for b in boxes)]
        if not spots:
            continue
        ip = Path(image_dir) / f"{lp.stem}.jpg"
        small = cv2.imread(str(ip), cv2.IMREAD_REDUCED_COLOR_4)
        if small is None or small.shape[:2] != (H // 4, W // 4):
            raise ValueError(f"사진을 읽을 수 없거나 크기가 다릅니다: {ip}")
        cab = cv2.cvtColor(small, cv2.COLOR_BGR2HSV)[..., 1] > CABBAGE_SAT
        rng.shuffle(spots)
        got = []
        for x, y in spots:
            if len(got) >= per_photo:
                break
            if cab[y // 4:(y + CH) // 4, x // 4:(x + CW) // 4].mean() >= MIN_CABBAGE and \
                    not any(overlaps((x, y, x + CW, y + CH), (a, b, a + CW, b + CH)) for a, b in got):
                got.append((x, y))
        out += [(ip, x, y) for x, y in got]
    return out


def build_normal(image_dir, label_dir, old_label_dir, out_dir, n_images=None, per_photo=1, seed=0):
    """정상 사진을 out_dir/images · labels(빈 TXT) 에 만든다. 같은 입력 · seed 면 같은 결과. 이미 있으면 그대로 쓴다."""
    out_img, out_lbl = Path(out_dir) / "images", Path(out_dir) / "labels"
    done = Path(out_dir) / f"done_{n_images}x{per_photo}_seed{seed}.txt"
    if done.is_file():
        return sorted(out_img.glob("*.jpg"))
    crops = find_crops(image_dir, label_dir, old_label_dir, per_photo, seed)
    random.Random(seed).shuffle(crops)
    n = len(crops) // 6 if n_images is None else n_images
    if n == 0 or len(crops) < n * 6:
        raise RuntimeError(f"정상 조각이 모자랍니다: {len(crops)}개 (필요 {max(n, 1) * 6}개)")
    out_img.mkdir(parents=True, exist_ok=True)
    out_lbl.mkdir(parents=True, exist_ok=True)
    for i in range(n):
        canvas = np.zeros((H, W, 3), np.uint8)
        for j, (ip, x, y) in enumerate(crops[i * 6:i * 6 + 6]):
            cx, cy = (j % 3) * CW, (j // 3) * CH
            canvas[cy:cy + CH, cx:cx + CW] = cv2.imread(str(ip))[y:y + CH, x:x + CW]
        cv2.imwrite(str(out_img / f"normal_{i:03d}.jpg"), canvas, [cv2.IMWRITE_JPEG_QUALITY, 95])
        (out_lbl / f"normal_{i:03d}.txt").write_text("", encoding="utf-8")
    done.write_text("\n".join(f"{i // 6:03d},{i % 6},{ip.stem},{x},{y}" for i, (ip, x, y) in enumerate(crops[:n * 6])) + "\n", encoding="utf-8")
    print(f" 정상 사진 {n}장 (조각 {n * 6}개 / 찾은 조각 {len(crops)}개) → {out_dir}")
    return sorted(out_img.glob("*.jpg"))
