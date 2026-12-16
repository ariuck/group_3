"""6라운드(갈변) — 타일 추론으로 Validation 104장을 다시 채점한다 (학습 없음, 보관된 Weight 그대로).

사진(4848×2704)을 통째로 imgsz 2240 에 넣으면 갈변 반점(원본 20~31px)이 모델 입력에서 9~14px 로 줄어든다.
사진을 격자(기본 2×2)로 겹치게 잘라 같은 imgsz 로 추론하면 반점이 약 1.8배 크게 보인다.
전체 사진 추론과 타일 추론을 합쳐(Class 별 NMS) 채점하고, 세 방식을 같은 채점 코드로 비교한다.

    full      전체 사진만. model.val() 과 거의 같아야 한다 (이 스크립트 채점 코드의 검증용)
    tile_b    전체 사진 + 타일에서 나온 갈변(Class 5)만 더함. 다른 Class 는 full 과 같다
    tile_all  전체 사진 + 타일의 모든 Class

    .venv/bin/python scripts/23_eval_tiles_v6.py exp050_v5_s_imgsz2240_aug_seed2 exp072_v6_cp2_seed123
    .venv/bin/python scripts/23_eval_tiles_v6.py exp050_v5_s_imgsz2240_aug_seed2 --modes full --device cpu   # 채점 코드 검증
    옵션: --grid 2 (격자 n×n) · --overlap 0.15 (타일 겹침 비율) · --limit N (앞 N장만, 빠른 확인) · --device 0|cpu

결과 (같은 실행 · 방식 · 격자는 새 값으로 바꾼다):
    reports/06_browning/val_tile_metrics.csv   실행 × 방식 × Class 지표 + 사진 1장당 추론 시간(ms)
Frozen Test · Bridge Holdout 은 읽지 않는다 (data/yolo/images/val 만).
"""
import argparse
import csv
import os
import sys
import time
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))
os.chdir(PROJECT_ROOT)

import cv2  # noqa: E402
import numpy as np  # noqa: E402
import torch  # noqa: E402
import yaml  # noqa: E402
from torchvision.ops import batched_nms  # noqa: E402
from ultralytics import YOLO  # noqa: E402
from ultralytics.utils.metrics import ap_per_class, box_iou  # noqa: E402

from src import registry  # noqa: E402

DATA_YAML = PROJECT_ROOT / "configs" / "dataset.yaml"
OUT_CSV = PROJECT_ROOT / "reports" / "06_browning" / "val_tile_metrics.csv"
FIELDS = ["run", "mode", "grid", "overlap", "imgsz", "images", "class_id", "class_name", "instances",
          "precision", "recall", "map50", "map50_95", "ms_per_image"]
BROWNING = 5
IOUV = np.linspace(0.5, 0.95, 10)
# model.val() 과 같은 추론 설정 (낮은 확신도까지 모두 받아 PR 곡선을 그린다)
CONF, NMS_IOU, MAX_DET = 0.001, 0.7, 300
MERGE_IOU = 0.6   # 전체 사진 · 타일 결과를 합칠 때 같은 물체로 보는 IoU


def val_split():
    cfg = yaml.safe_load(DATA_YAML.read_text(encoding="utf-8"))
    root = PROJECT_ROOT / cfg["path"]
    imgs = sorted((root / cfg["val"]).glob("*.jpg"))
    names = cfg["names"]
    return imgs, root / cfg["val"].replace("images", "labels"), {int(k): v for k, v in names.items()}


def read_gt(lbl_dir, img_path, w, h):
    f = lbl_dir / f"{img_path.stem}.txt"
    rows = [r.split() for r in f.read_text(encoding="utf-8").splitlines() if r.strip()] if f.is_file() else []
    if not rows:
        return np.zeros((0, 4), np.float32), np.zeros(0, int)
    a = np.array(rows, np.float32)
    cx, cy, bw, bh = a[:, 1] * w, a[:, 2] * h, a[:, 3] * w, a[:, 4] * h
    return np.stack([cx - bw / 2, cy - bh / 2, cx + bw / 2, cy + bh / 2], 1), a[:, 0].astype(int)


def tiles(w, h, grid, overlap):
    """격자 n×n 타일 (x0, y0, x1, y1). 타일 크기 = 1/n + 겹침, 사진 끝에 맞춰 고르게 배치"""
    tw, th = min(w, round(w / grid * (1 + overlap))), min(h, round(h / grid * (1 + overlap)))
    xs = np.linspace(0, w - tw, grid).round().astype(int)
    ys = np.linspace(0, h - th, grid).round().astype(int)
    return [(x, y, x + tw, y + th) for y in ys for x in xs]


def predict(model, img, imgsz, device):
    r = model.predict(img, imgsz=imgsz, conf=CONF, iou=NMS_IOU, max_det=MAX_DET, device=device, verbose=False)[0]
    b = r.boxes
    return b.xyxy.cpu().numpy(), b.conf.cpu().numpy(), b.cls.cpu().numpy().astype(int)


def merge(parts):
    """여러 추론 결과를 Class 별 NMS 로 합치고 확신도 순 MAX_DET 개만"""
    boxes = np.concatenate([p[0] for p in parts]) if parts else np.zeros((0, 4), np.float32)
    if len(boxes) == 0:
        return boxes, np.zeros(0), np.zeros(0, int)
    conf, cls = np.concatenate([p[1] for p in parts]), np.concatenate([p[2] for p in parts])
    keep = batched_nms(torch.from_numpy(boxes).float(), torch.from_numpy(conf).float(), torch.from_numpy(cls), MERGE_IOU)
    keep = keep[:MAX_DET].numpy()
    return boxes[keep], conf[keep], cls[keep]


def match(pred_box, pred_cls, gt_box, gt_cls):
    """Ultralytics DetectionValidator.match_predictions 와 같은 방식 (IoU 큰 순으로 1:1)"""
    correct = np.zeros((len(pred_box), len(IOUV)), bool)
    if len(pred_box) == 0 or len(gt_box) == 0:
        return correct
    iou = box_iou(torch.from_numpy(gt_box).float(), torch.from_numpy(pred_box).float()).numpy()
    iou = iou * (gt_cls[:, None] == pred_cls[None, :])
    for i, t in enumerate(IOUV):
        g, p = np.nonzero(iou >= t)
        if len(g):
            m = np.stack([g, p, iou[g, p]], 1)
            if len(m) > 1:
                m = m[m[:, 2].argsort()[::-1]]
                m = m[np.unique(m[:, 1], return_index=True)[1]]
                m = m[np.unique(m[:, 0], return_index=True)[1]]
            correct[m[:, 1].astype(int), i] = True
    return correct


def score(stats, names):
    """모은 (correct, conf, pred_cls, gt_cls) → Class 별 · 전체 지표 (Ultralytics ap_per_class)"""
    tp = np.concatenate([s[0] for s in stats])
    conf, pcls = np.concatenate([s[1] for s in stats]), np.concatenate([s[2] for s in stats])
    tcls = np.concatenate([s[3] for s in stats])
    _, _, p, r, _, ap, ucls, *_ = ap_per_class(tp, conf, pcls, tcls, names=names)
    rows = [{"class_id": "all", "class_name": "all", "instances": len(tcls), "precision": p.mean(), "recall": r.mean(),
             "map50": ap[:, 0].mean(), "map50_95": ap.mean()}]
    for i, c in enumerate(ucls):
        rows.append({"class_id": int(c), "class_name": names[int(c)], "instances": int((tcls == c).sum()),
                     "precision": p[i], "recall": r[i], "map50": ap[i, 0], "map50_95": ap[i].mean()})
    return rows


def eval_run(run, modes, grid, overlap, limit, device, imgsz_opt):
    weight = registry.find_weight(run)
    args_yaml = PROJECT_ROOT / "runs" / run / "args.yaml"
    imgsz = imgsz_opt or (int(yaml.safe_load(args_yaml.read_text(encoding="utf-8"))["imgsz"]) if args_yaml.is_file() else 2240)
    model = YOLO(str(weight))
    imgs, lbl_dir, names = val_split()
    imgs = imgs[:limit] if limit else imgs
    need_tiles = any(m != "full" for m in modes)
    stats = {m: [] for m in modes}
    t_full = t_tile = 0.0
    for k, ip in enumerate(imgs, 1):
        img = cv2.imread(str(ip))
        h, w = img.shape[:2]
        gt_box, gt_cls = read_gt(lbl_dir, ip, w, h)
        t0 = time.time()
        full = predict(model, img, imgsz, device)
        t_full += time.time() - t0
        tparts = []
        if need_tiles:
            t0 = time.time()
            for x0, y0, x1, y1 in tiles(w, h, grid, overlap):
                b, c, cl = predict(model, img[y0:y1, x0:x1], imgsz, device)
                tparts.append((b + np.array([x0, y0, x0, y0], np.float32), c, cl))
            t_tile += time.time() - t0
        for m in modes:
            if m == "full":
                pb, pc, pcl = full
            elif m == "tile_b":
                pb, pc, pcl = merge([full] + [(b[cl == BROWNING], c[cl == BROWNING], cl[cl == BROWNING]) for b, c, cl in tparts])
            else:
                pb, pc, pcl = merge([full] + tparts)
            stats[m].append((match(pb, pcl, gt_box, gt_cls), pc, pcl, gt_cls))
        if k % 20 == 0 or k == len(imgs):
            print(f"  {run}: {k}/{len(imgs)}장", flush=True)
    rows = []
    for m in modes:
        ms = (t_full + (t_tile if m != "full" else 0)) / len(imgs) * 1000
        for r in score(stats[m], names):
            rows.append({"run": run, "mode": m, "grid": grid if m != "full" else "", "overlap": overlap if m != "full" else "",
                         "imgsz": imgsz, "images": len(imgs), **r, "ms_per_image": round(ms)})
    return rows


def main():
    ap = argparse.ArgumentParser(description="타일 추론 Val 채점 (학습 없음)")
    ap.add_argument("runs", nargs="+", help="보관된 Weight 의 실행 이름")
    ap.add_argument("--modes", nargs="+", default=["full", "tile_b", "tile_all"], choices=["full", "tile_b", "tile_all"])
    ap.add_argument("--grid", type=int, default=2)
    ap.add_argument("--overlap", type=float, default=0.15)
    ap.add_argument("--limit", type=int, default=0, help="앞 N장만 (빠른 확인용, 결과 파일에 images 로 남는다)")
    ap.add_argument("--imgsz", type=int, default=0, help="기본: 실행의 args.yaml imgsz (없으면 2240)")
    ap.add_argument("--device", default="0" if torch.cuda.is_available() else "cpu")
    a = ap.parse_args()
    new = [row for run in a.runs for row in eval_run(run, a.modes, a.grid, a.overlap, a.limit, a.device, a.imgsz)]
    key = lambda r: (r["run"], r["mode"], str(r["grid"]), str(r["overlap"]), str(r["images"]))  # noqa: E731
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
    print(f"\n{'run':<36} {'mode':<9} {'all':>6} {'갈변':>6} {'갈변R':>6} {'ms/장':>7}")
    for r in new:
        if r["class_id"] == "all":
            b = next((x for x in new if x["run"] == r["run"] and x["mode"] == r["mode"] and x["class_id"] == BROWNING), None)
            print(f"{r['run']:<36} {r['mode']:<9} {r['map50_95']:>6.3f} {(b['map50_95'] if b else 0):>6.3f} "
                  f"{(b['recall'] if b else 0):>6.3f} {r['ms_per_image']:>7}")
    print(f"기록: {OUT_CSV.relative_to(PROJECT_ROOT)}")


if __name__ == "__main__":
    main()
