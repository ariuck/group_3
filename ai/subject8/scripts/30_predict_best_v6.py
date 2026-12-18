"""최고 성능 조합(여러 모델 × 네 방향 뒤집기 → WBF, 갈변은 전담 모델)으로 사진을 검사한다. 설정은 configs/best_model_v8.yaml.

    .venv/bin/python scripts/30_predict_best_v6.py [--config configs/best_model_v8.yaml] predict 사진1.jpg 사진2.jpg
    .venv/bin/python scripts/30_predict_best_v6.py check-val     # kimchi_v8 Val 104장으로 채점 · Class 별 판정 기준 확인
    .venv/bin/python scripts/30_predict_best_v6.py --config configs/best_model_v6.yaml --data v6 check-val     # 갈변 교체 전 조합 · 이전 라벨

갈변 전담 모델이 없는 설정(best_model_v6.yaml)은 29_fuse_models_v6.py eval --flip 과 같은 점수가 나와야 한다 (좌표만 원본 크기).
Frozen Test · Bridge Holdout 은 읽지 않는다.
"""
import argparse
import json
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
from ultralytics.engine.validator import BaseValidator  # noqa: E402
from ultralytics.utils.metrics import ap_per_class, box_iou  # noqa: E402

from src.ensemble import EnsembleDetector  # noqa: E402

DEFAULT_CONFIG = "configs/best_model_v8.yaml"
VAL_DIR = PROJECT_ROOT / "data" / "yolo_v8"   # --data v6 이면 data/yolo_v6


def read_labels(path: Path, w: int, h: int):
    rows = [list(map(float, ln.split())) for ln in path.read_text(encoding="utf-8").splitlines() if ln.strip()] if path.is_file() else []
    a = np.array(rows, np.float32).reshape(-1, 5)
    box = np.stack([(a[:, 1] - a[:, 3] / 2) * w, (a[:, 2] - a[:, 4] / 2) * h, (a[:, 1] + a[:, 3] / 2) * w, (a[:, 2] + a[:, 4] / 2) * h], 1)
    return box, a[:, 0].astype(int)


def check_val(det: EnsembleDetector):
    images = sorted((VAL_DIR / "images" / "val").glob("*.jpg"))
    if not images:
        sys.exit(f"{VAL_DIR.relative_to(PROJECT_ROOT)} 가 없습니다. v8 은 scripts/35_build_kimchi_v7.py · 39_build_kimchi_v8.py 를 먼저 실행하세요.")
    iouv = torch.linspace(0.5, 0.95, 10)
    matcher = type("M", (), {"iouv": iouv})()
    tp, conf, cls, gts, per_image, seconds = [], [], [], [], [], 0.0
    for f in images:
        im = cv2.imread(str(f))
        t0 = time.perf_counter()
        box, cf, cl = det.predict_raw(im)
        seconds += time.perf_counter() - t0
        gb, gl = read_labels(VAL_DIR / "labels" / "val" / f"{f.stem}.txt", im.shape[1], im.shape[0])
        hit = np.zeros((len(box), 10), bool)
        if len(box) and len(gl):
            hit = BaseValidator.match_predictions(matcher, torch.as_tensor(cl), torch.as_tensor(gl), box_iou(torch.as_tensor(gb), torch.as_tensor(box))).numpy()
        tp.append(hit); conf.append(cf); cls.append(cl); gts.append(gl); per_image.append((box, cf, cl, gb, gl))  # noqa: E702
    p, r, _, ap, ids = ap_per_class(np.concatenate(tp), np.concatenate(conf), np.concatenate(cls), np.concatenate(gts))[2:7]
    print(f"Val {len(images)}장 · 모델 {len(det.models)}개 × 뒤집기 {len(det.flips)} · {seconds / len(images):.2f} 초/장")
    print(f" 전체 mAP50-95 {ap.mean():.4f} · mAP50 {ap[:, 0].mean():.4f}")
    for i, c in enumerate(ids):
        print(f"  {det.names[int(c)]:22s} mAP50-95 {ap[i].mean():.4f}")
    # 판정 기준을 적용했을 때 Class 별: 찾은 박스(IoU 0.5) · 찾은 사진 · 그 Class 가 없는데 표시된 사진
    print(" 판정 기준 적용 (Class 별 기준 = class_conf, 없으면 conf)")
    for c in ids:
        c, th = int(c), det.threshold(int(c))
        found = total = img_hit = img_has = false_img = 0
        for box, cf, cl, gb, gl in per_image:
            keep = (cl == c) & (cf >= th)
            g = gb[gl == c]
            total += len(g)
            if len(g):
                img_has += 1
                if keep.any():
                    iou = box_iou(torch.as_tensor(g), torch.as_tensor(box[keep])).numpy()
                    found += int((iou.max(1) >= 0.5).sum())
                    img_hit += int((iou.max(1) >= 0.1).any())
            elif keep.any():
                false_img += 1
        print(f"  {det.names[c]:22s} 기준 {th:.2f} · 박스 {found}/{total} · 사진 {img_hit}/{img_has} · 없는데 표시된 사진 {false_img}/{len(images) - img_has}")


def main():
    ap = argparse.ArgumentParser(description="최고 성능 조합으로 검사")
    ap.add_argument("--config", default=DEFAULT_CONFIG)
    ap.add_argument("--data", choices=["v6", "v8"], default="v8", help="check-val 에 쓸 Val 라벨")
    sub = ap.add_subparsers(dest="cmd", required=True)
    pr = sub.add_parser("predict", help="사진 검사 → JSON")
    pr.add_argument("images", nargs="+")
    sub.add_parser("check-val", help="Val 104장 채점")
    args = ap.parse_args()
    global VAL_DIR
    VAL_DIR = PROJECT_ROOT / "data" / f"yolo_{args.data}"
    det = EnsembleDetector.from_config(args.config)
    if args.cmd == "check-val":
        check_val(det)
        return
    for path in args.images:
        im = cv2.imread(path)
        if im is None:
            print(json.dumps({"image": path, "error": "사진을 읽지 못했습니다"}, ensure_ascii=False))
            continue
        print(json.dumps({"image": path, "detections": det.predict(im)}, ensure_ascii=False))


if __name__ == "__main__":
    main()
