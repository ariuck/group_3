"""라벨이 빠졌을 수 있는 이물 찾기 — 모델이 높은 신뢰도로 찾았는데 어떤 라벨 박스와도 겹치지 않는 박스를 후보로 모은다.

    .venv/bin/python scripts/31_find_missing_labels_v6.py --split train [--model soup3_v6_cp3_seed123] [--conf 0.4] [--device cpu]
    .venv/bin/python scripts/31_find_missing_labels_v6.py --apply                # 확인한 추가분(아래 ADDITIONS)을 Train 라벨에 넣기

결과: reports/06_browning/missing_label_candidates_<split>.csv (후보 1줄 = 박스 1개) · 같은 이름 .jpg (후보 확대 모음)
후보는 모델의 추측이다. 사진으로 확인한 것만 reports/06_browning/label_additions_v6_train.csv 에 적고 --apply 로 넣는다.
--apply 는 Train 라벨만 바꾼다 (Val 을 바꾸면 지난 실험과 비교할 수 없다). 원본은 data/label_fixes/kimchi_v6/before/ 에 한 번만 보관하고,
이미 들어간 박스는 다시 넣지 않는다. 바뀐 사진으로 만든 정상 김치 사진(data/yolo_v6_normal)은 지운다 (그 이물이 남아 있으므로).
Train · Val 만 읽는다. Frozen Test · Bridge Holdout 은 읽지 않는다.
"""
import argparse
import csv
import os
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))
os.chdir(PROJECT_ROOT)

import cv2  # noqa: E402
import numpy as np  # noqa: E402
import torch  # noqa: E402
from ultralytics.utils.metrics import box_iou  # noqa: E402

from src.ensemble import EnsembleDetector  # noqa: E402
from src.registry import find_weight  # noqa: E402

YOLO_DIR = PROJECT_ROOT / "data" / "yolo_v6"
OUT_DIR = PROJECT_ROOT / "reports" / "06_browning"
FREE_IOU = 0.1   # 이보다 덜 겹치면 "라벨 없는 자리"
ADDITIONS = OUT_DIR / "label_additions_v6_train.csv"
BACKUP = PROJECT_ROOT / "data" / "label_fixes" / "kimchi_v6" / "before"
NORMAL_DIR = PROJECT_ROOT / "data" / "yolo_v6_normal"


def apply_additions():
    import shutil
    rows = list(csv.DictReader(ADDITIONS.open(encoding="utf-8-sig")))
    added = 0
    for img in sorted({r["image"] for r in rows}):
        stem = Path(img).stem
        lp = YOLO_DIR / "labels" / "train" / f"{stem}.txt"
        if not lp.is_file():
            raise FileNotFoundError(f"Train 라벨이 없습니다: {lp} (Val · Test 라벨은 바꾸지 않습니다)")
        BACKUP.mkdir(parents=True, exist_ok=True)
        if not (BACKUP / lp.name).exists():
            shutil.copy2(lp, BACKUP / lp.name)
        h, w = cv2.imread(str(YOLO_DIR / "images" / "train" / img)).shape[:2]
        lines = [ln for ln in lp.read_text(encoding="utf-8").splitlines() if ln.strip()]
        for r in (r for r in rows if r["image"] == img):
            x0, y0, x1, y1 = (float(r[k]) for k in ("x0", "y0", "x1", "y1"))
            line = f"{int(r['class_id'])} {(x0 + x1) / 2 / w:.6f} {(y0 + y1) / 2 / h:.6f} {(x1 - x0) / w:.6f} {(y1 - y0) / h:.6f}"
            if line not in lines:
                lines.append(line)
                added += 1
        lp.write_text("\n".join(lines) + "\n", encoding="utf-8")
        for f in list((NORMAL_DIR / "images" / "train").glob(f"{stem}_normal*.jpg")) + list((NORMAL_DIR / "labels" / "train").glob(f"{stem}_normal*.txt")):
            f.unlink()
    print(f"Train 라벨에 박스 {added}개 추가 (사진 {len({r['image'] for r in rows})}장, 원본 보관 {BACKUP.relative_to(PROJECT_ROOT)})")


def labels(path, w, h):
    rows = [list(map(float, ln.split())) for ln in path.read_text(encoding="utf-8").splitlines() if ln.strip()]
    a = np.array(rows, np.float32).reshape(-1, 5)
    return np.stack([(a[:, 1] - a[:, 3] / 2) * w, (a[:, 2] - a[:, 4] / 2) * h, (a[:, 1] + a[:, 3] / 2) * w, (a[:, 2] + a[:, 4] / 2) * h], 1), a[:, 0].astype(int)


def main():
    ap = argparse.ArgumentParser(description="라벨이 빠졌을 수 있는 이물 후보 찾기")
    ap.add_argument("--split", choices=["train", "val"])
    ap.add_argument("--apply", action="store_true", help=f"{ADDITIONS.name} 의 박스를 Train 라벨에 넣는다")
    ap.add_argument("--model", default="soup3_v6_cp3_seed123")
    ap.add_argument("--conf", type=float, default=0.4)
    ap.add_argument("--device", default=None)
    args = ap.parse_args()
    if args.apply:
        apply_additions()
        return
    if not args.split:
        ap.error("--split 또는 --apply 가 필요합니다.")
    det = EnsembleDetector([find_weight(args.model)], flips=["none"], device=args.device)
    images = sorted((YOLO_DIR / "images" / args.split).glob("*.jpg"))
    rows, crops = [], []
    for n, f in enumerate(images, 1):
        im = cv2.imread(str(f))
        H, W = im.shape[:2]
        box, conf, cls = det.predict_raw(im)
        keep = conf >= args.conf
        box, conf, cls = box[keep], conf[keep], cls[keep]
        gb, gl = labels(YOLO_DIR / "labels" / args.split / f"{f.stem}.txt", W, H)
        iou = box_iou(torch.as_tensor(box), torch.as_tensor(gb)).numpy() if len(box) and len(gb) else np.zeros((len(box), len(gb)))
        for i in np.flatnonzero(iou.max(1, initial=0) < FREE_IOU):
            x0, y0, x1, y1 = box[i]
            rows.append({"split": args.split, "image": f.name, "class_id": int(cls[i]), "class_name": det.names[int(cls[i])],
                         "confidence": round(float(conf[i]), 3), "x0": round(float(x0)), "y0": round(float(y0)), "x1": round(float(x1)), "y1": round(float(y1))})
            m = int(max(40, 0.6 * max(x1 - x0, y1 - y0)))
            c = im[max(0, int(y0) - m):int(y1) + m, max(0, int(x0) - m):int(x1) + m].copy()
            cv2.rectangle(c, (int(x0) - max(0, int(x0) - m), int(y0) - max(0, int(y0) - m)),
                          (int(x1) - max(0, int(x0) - m), int(y1) - max(0, int(y0) - m)), (0, 0, 255), 2)
            c = cv2.resize(c, (240, 240))
            cv2.putText(c, f"#{len(rows)} {det.names[int(cls[i])][:12]} {conf[i]:.2f}", (4, 18), cv2.FONT_HERSHEY_SIMPLEX, 0.5, (0, 0, 255), 2)
            crops.append(c)
        if n % 50 == 0:
            print(f" {n}/{len(images)}장 · 후보 {len(rows)}개", flush=True)
    out = OUT_DIR / f"missing_label_candidates_{args.split}.csv"
    with out.open("w", encoding="utf-8-sig", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=["split", "image", "class_id", "class_name", "confidence", "x0", "y0", "x1", "y1"])
        w.writeheader()
        w.writerows(rows)
    if crops:
        crops += [np.zeros_like(crops[0])] * (-len(crops) % 8)
        sheet = np.vstack([np.hstack(crops[i:i + 8]) for i in range(0, len(crops), 8)])
        cv2.imwrite(str(out.with_suffix(".jpg")), sheet, [cv2.IMWRITE_JPEG_QUALITY, 85])
    print(f"{args.split} {len(images)}장 · 후보 {len(rows)}개 (conf ≥ {args.conf}, 라벨과 IoU < {FREE_IOU}) → {out.relative_to(PROJECT_ROOT)}")


if __name__ == "__main__":
    main()
