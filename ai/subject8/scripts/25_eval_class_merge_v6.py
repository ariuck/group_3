"""6라운드(갈변) — 두 모델을 Class 별로 나눠 쓴 결과를 Validation 104장으로 채점한다 (학습 없음, 보관된 Weight 그대로).

B 모델은 잎/종이 등 5개 Class 가, B + 변형 반점 합성 모델은 갈변이 강하다
(v6 seed 5개 평균 mAP50-95: 잎/종이 0.882 / 0.828, 갈변 0.132 / 0.300).
mAP 는 Class 마다 따로 매겨 평균하므로, Class 마다 강한 모델의 검출만 쓰면 두 모델의 장점을 함께 얻는다.

    b          B 모델만 (채점 코드 검증용, 21_eval_val_classes.py 와 거의 같아야 한다)
    c          갈변 모델만
    mix        갈변(Class 5) = 갈변 모델, 나머지 Class = B 모델
    mix_tile   mix + 갈변 모델 타일 추론(2×2)의 갈변 (23_eval_tiles_v6.py 의 tile_b 와 같은 합치기)

    .venv/bin/python scripts/25_eval_class_merge_v6.py                      # 같은 seed 짝 5개 (아래 PAIRS)
    .venv/bin/python scripts/25_eval_class_merge_v6.py exp066_v6_s_imgsz2240_aug_seed123:exp072_v6_cp2_seed123
    옵션: --modes b c mix mix_tile · --grid 2 · --overlap 0.15 · --limit N · --device 0|cpu

결과 (같은 짝 · 방식은 새 값으로 바꾼다):
    reports/06_browning/val_merge_metrics.csv   짝 × 방식 × Class 지표 + 사진 1장당 추론 시간(ms, 두 모델 합)
Frozen Test · Bridge Holdout 은 읽지 않는다 (Val 104장만).
"""
import argparse
import csv
import importlib.util
import sys
import time
from pathlib import Path

import cv2
import numpy as np
import torch
from ultralytics import YOLO

PROJECT_ROOT = Path(__file__).resolve().parents[1]
_spec = importlib.util.spec_from_file_location("eval_tiles_v6", PROJECT_ROOT / "scripts" / "23_eval_tiles_v6.py")
t23 = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(t23)  # 채점 코드(match · score · merge · tiles)를 그대로 쓴다

from src import registry  # noqa: E402

OUT_CSV = PROJECT_ROOT / "reports" / "06_browning" / "val_merge_metrics.csv"
FIELDS = ["b_run", "c_run", "mode", "images", "class_id", "class_name", "instances",
          "precision", "recall", "map50", "map50_95", "ms_per_image"]
B5 = t23.BROWNING
IMGSZ = 2240
# 같은 seed 의 (B, B + 변형 반점 합성) 짝
PAIRS = [("exp066_v6_s_imgsz2240_aug_seed123", "exp072_v6_cp2_seed123"),
         ("exp067_v6_s_imgsz2240_aug_seed7", "exp073_v6_cp2_seed7"),
         ("exp068_v6_s_imgsz2240_aug", "exp074_v6_cp2"),
         ("exp077_v6_s_imgsz2240_aug_seed1", "exp075_v6_cp2_seed1"),
         ("exp078_v6_s_imgsz2240_aug_seed2", "exp076_v6_cp2_seed2")]


def pick(p, keep):
    b, c, cl = p
    m = keep(cl)
    return b[m], c[m], cl[m]


def eval_pair(b_run, c_run, modes, grid, overlap, limit, device):
    mb, mc = YOLO(str(registry.find_weight(b_run))), YOLO(str(registry.find_weight(c_run)))
    imgs, lbl_dir, names = t23.val_split()
    imgs = imgs[:limit] if limit else imgs
    need_tiles = "mix_tile" in modes
    stats = {m: [] for m in modes}
    tb = tc = tt = 0.0
    for k, ip in enumerate(imgs, 1):
        img = cv2.imread(str(ip))
        h, w = img.shape[:2]
        gt_box, gt_cls = t23.read_gt(lbl_dir, ip, w, h)
        t0 = time.time()
        pb = t23.predict(mb, img, IMGSZ, device)
        t1 = time.time()
        pc = t23.predict(mc, img, IMGSZ, device)
        t2 = time.time()
        tb, tc = tb + t1 - t0, tc + t2 - t1
        tparts = []
        if need_tiles:
            for x0, y0, x1, y1 in t23.tiles(w, h, grid, overlap):
                b, c, cl = t23.predict(mc, img[y0:y1, x0:x1], IMGSZ, device)
                tparts.append(pick((b + np.array([x0, y0, x0, y0], np.float32), c, cl), lambda x: x == B5))
            tt += time.time() - t2
        rest, brown = pick(pb, lambda x: x != B5), pick(pc, lambda x: x == B5)
        for m in modes:
            if m == "b":
                p = pb
            elif m == "c":
                p = pc
            elif m == "mix":
                p = t23.merge([rest, brown])
            else:
                p = t23.merge([rest, brown] + tparts)
            stats[m].append((t23.match(p[0], p[2], gt_box, gt_cls), p[1], p[2], gt_cls))
        if k % 26 == 0 or k == len(imgs):
            print(f"  {c_run}: {k}/{len(imgs)}장", flush=True)
    ms = {"b": tb, "c": tc, "mix": tb + tc, "mix_tile": tb + tc + tt}
    return [{"b_run": b_run, "c_run": c_run, "mode": m, "images": len(imgs), **r, "ms_per_image": round(ms[m] / len(imgs) * 1000)}
            for m in modes for r in t23.score(stats[m], names)]


def main():
    ap = argparse.ArgumentParser(description="두 모델 Class 별 결합 Val 채점 (학습 없음)")
    ap.add_argument("pairs", nargs="*", help="B실행:갈변실행 (기본: 같은 seed 짝 5개)")
    ap.add_argument("--modes", nargs="+", default=["b", "c", "mix", "mix_tile"], choices=["b", "c", "mix", "mix_tile"])
    ap.add_argument("--grid", type=int, default=2)
    ap.add_argument("--overlap", type=float, default=0.15)
    ap.add_argument("--limit", type=int, default=0, help="앞 N장만 (빠른 확인용, 결과 파일에 images 로 남는다)")
    ap.add_argument("--device", default="0" if torch.cuda.is_available() else "cpu")
    a = ap.parse_args()
    pairs = [tuple(p.split(":")) for p in a.pairs] if a.pairs else PAIRS
    new = [r for b, c in pairs for r in eval_pair(b, c, a.modes, a.grid, a.overlap, a.limit, a.device)]
    key = lambda r: (r["b_run"], r["c_run"], r["mode"], str(r["images"]))  # noqa: E731
    keys = {key(r) for r in new}
    old = []
    if OUT_CSV.exists():
        with OUT_CSV.open(encoding="utf-8") as f:
            old = [r for r in csv.DictReader(f) if key(r) not in keys]
    OUT_CSV.parent.mkdir(parents=True, exist_ok=True)
    with OUT_CSV.open("w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=FIELDS)
        w.writeheader()
        w.writerows(old + [{k: (f"{v:.4f}" if isinstance(v, (float, np.floating)) else v) for k, v in r.items()} for r in new])

    def val(r_list, mode, cid, field="map50_95"):
        x = [r[field] for r in r_list if r["mode"] == mode and r["class_id"] == cid]
        return x[0] if x else float("nan")

    print(f"\n{'갈변 모델':<24} {'mode':<9} {'all':>6} {'잎':>6} {'갈변':>6} {'갈변R':>6} {'ms/장':>6}")
    for b, c in pairs:
        rs = [r for r in new if r["c_run"] == c]
        for m in a.modes:
            print(f"{c:<24} {m:<9} {val(rs, m, 'all'):>6.3f} {val(rs, m, 0):>6.3f} {val(rs, m, B5):>6.3f} "
                  f"{val(rs, m, B5, 'recall'):>6.3f} {val(rs, m, 'all', 'ms_per_image'):>6}")
    if len(pairs) > 1:
        print(f"\n평균 ({len(pairs)}짝)")
        for m in a.modes:
            mean = lambda cid, f="map50_95": np.mean([val([r for r in new if r["c_run"] == c], m, cid, f) for _, c in pairs])  # noqa: E731
            print(f"{'':<24} {m:<9} {mean('all'):>6.3f} {mean(0):>6.3f} {mean(B5):>6.3f} {mean(B5, 'recall'):>6.3f} "
                  f"{mean('all', 'ms_per_image'):>6.0f}")
    print(f"기록: {OUT_CSV.relative_to(PROJECT_ROOT)}")


if __name__ == "__main__":
    main()
