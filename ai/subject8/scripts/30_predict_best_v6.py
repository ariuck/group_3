"""최고 성능 조합(여러 모델 × 네 방향 뒤집기 → WBF, 갈변은 전담 모델)으로 사진을 검사한다. 설정은 configs/best_model_v10_2.yaml (최종 모델).

    .venv/bin/python scripts/30_predict_best_v6.py [--config configs/best_model_v10_2.yaml] predict 사진1.jpg 사진2.jpg
    .venv/bin/python scripts/30_predict_best_v6.py check-val     # kimchi_v10 Val 104장으로 채점 · Class 별 판정 기준 확인
    .venv/bin/python scripts/30_predict_best_v6.py --config configs/best_model_v6.yaml --data v6 check-val     # 갈변 교체 전 조합 · 이전 라벨

갈변 전담 모델이 없는 설정(best_model_v6.yaml)은 29_fuse_models_v6.py eval --flip 과 같은 점수가 나와야 한다 (좌표만 원본 크기).
    .venv/bin/python scripts/30_predict_best_v6.py check-test    # 최종 모델로 Test 81장을 딱 한 번 채점 (결과 파일이 있으면 멈춤)

check-test 말고는 Test 를 읽지 않는다. Bridge Holdout 은 읽지 않는다.
"""
import argparse
import contextlib
import json
import os
import pickle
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

DEFAULT_CONFIG = "configs/best_model_v10_2.yaml"
TEST_RESULT = PROJECT_ROOT / "reports/final_test_v10.txt"
VAL_DIR = PROJECT_ROOT / "data" / "yolo_v10"


def read_labels(path: Path, w: int, h: int):
    rows = [list(map(float, ln.split())) for ln in path.read_text(encoding="utf-8").splitlines() if ln.strip()] if path.is_file() else []
    a = np.array(rows, np.float32).reshape(-1, 5)
    box = np.stack([(a[:, 1] - a[:, 3] / 2) * w, (a[:, 2] - a[:, 4] / 2) * h, (a[:, 1] + a[:, 3] / 2) * w, (a[:, 2] + a[:, 4] / 2) * h], 1)
    return box, a[:, 0].astype(int)


def look(det: EnsembleDetector, split: str = "val"):
    images = sorted((VAL_DIR / "images" / split).glob("*.jpg"))
    if not images:
        sys.exit(f"{VAL_DIR.relative_to(PROJECT_ROOT)} 가 없습니다. v10 은 scripts/50_build_kimchi_v10.py 를 먼저 실행하세요.")
    raw, seconds = [], 0.0
    for f in images:
        im = cv2.imread(str(f))
        t0 = time.perf_counter()
        box, cf, cl = det.predict_raw(im)
        seconds += time.perf_counter() - t0
        raw.append((f.stem, box, cf, cl, *read_labels(VAL_DIR / "labels" / split / f"{f.stem}.txt", im.shape[1], im.shape[0])))
    print(f"모델 {len(det.models)}개 × 뒤집기 {len(det.flips)} · {seconds / len(images):.2f} 초/장")
    return raw


def score(det: EnsembleDetector, raw, title: str):
    matcher = type("M", (), {"iouv": torch.linspace(0.5, 0.95, 10)})()
    tp, conf, cls, gts, per_image, images = [], [], [], [], [], raw
    for _, box, cf, cl, gb, gl in raw:
        hit = np.zeros((len(box), 10), bool)
        if len(box) and len(gl):
            hit = BaseValidator.match_predictions(matcher, torch.as_tensor(cl), torch.as_tensor(gl), box_iou(torch.as_tensor(gb), torch.as_tensor(box))).numpy()
        tp.append(hit); conf.append(cf); cls.append(cl); gts.append(gl); per_image.append((box, cf, cl, gb, gl))  # noqa: E702
    p, r, _, ap, ids = ap_per_class(np.concatenate(tp), np.concatenate(conf), np.concatenate(cls), np.concatenate(gts))[2:7]
    print(f"{title} {len(images)}장")
    print(f" 전체 mAP50-95 {ap.mean():.4f} · mAP50 {ap[:, 0].mean():.4f}")
    for i, c in enumerate(ids):
        print(f"  {det.names[int(c)]:22s} mAP50-95 {ap[i].mean():.4f} · mAP50 {ap[i, 0]:.4f}")
    # 판정 기준을 적용했을 때 Class 별: 찾은 박스(IoU 0.5) · 찾은 사진 · 그 Class 가 없는데 표시된 사진
    ok = [np.mean([bool(((cl == c) & (cf >= det.threshold(int(c)))).any()) == bool((gl == c).any()) for _, cf, cl, _, gl in per_image]) for c in ids]
    print(f" 사진 단위 정확도 (Class 평균) {np.mean(ok):.4f} · " + " · ".join(f"{det.names[int(c)]} {v:.3f}" for c, v in zip(ids, ok)))
    print(" 판정 기준 적용 (Class 별 기준 = class_conf, 없으면 conf)")
    for c in ids:
        c, th = int(c), det.threshold(int(c))
        found = total = img_hit = img_has = false_img = extra = 0
        for box, cf, cl, gb, gl in per_image:
            keep = (cl == c) & (cf >= th)
            g = gb[gl == c]
            extra += int((box_iou(torch.as_tensor(box[keep]), torch.as_tensor(g).double()).numpy().max(1) < 0.5).sum()) if len(g) and keep.any() else int(keep.sum())
            total += len(g)
            if len(g):
                img_has += 1
                if keep.any():
                    iou = box_iou(torch.as_tensor(g), torch.as_tensor(box[keep])).numpy()
                    found += int((iou.max(1) >= 0.5).sum())
                    img_hit += int((iou.max(1) >= 0.1).any())
            elif keep.any():
                false_img += 1
        print(f"  {det.names[c]:22s} 기준 {th:.2f} · 박스 {found}/{total} · 오검출 {extra} · 사진 {img_hit}/{img_has} · 없는데 표시된 사진 {false_img}/{len(images) - img_has}")


def main():
    ap = argparse.ArgumentParser(description="최고 성능 조합으로 검사")
    ap.add_argument("--config", default=DEFAULT_CONFIG)
    ap.add_argument("--data", default="v10", help="check-val 에 쓸 Val 라벨 (data/yolo_<data>)")
    sub = ap.add_subparsers(dest="cmd", required=True)
    pr = sub.add_parser("predict", help="사진 검사 → JSON")
    pr.add_argument("images", nargs="+")
    sub.add_parser("check-val", help="Val 104장 채점")
    sub.add_parser("check-test", help="Test 81장 최종 채점 (한 번만)")
    args = ap.parse_args()
    global VAL_DIR
    VAL_DIR = PROJECT_ROOT / "data" / f"yolo_{args.data}"
    if args.cmd == "check-test" and TEST_RESULT.exists():
        sys.exit(f"이미 채점했습니다: {TEST_RESULT.relative_to(PROJECT_ROOT)}")
    det = EnsembleDetector.from_config(args.config)
    if args.cmd == "check-val":
        score(det, look(det), "Val")
        return
    if args.cmd == "check-test":
        raw = look(det, "test")
        (PROJECT_ROOT / "data/yolo_v10_cache/final_test_v10.pkl").write_bytes(pickle.dumps(raw))   # 예측 원본 (Git 제외)
        with open(TEST_RESULT, "w", encoding="utf-8") as f, contextlib.redirect_stdout(f):
            print(f"최종 모델 {args.config} · kimchi_v10 Test · 한 번만 채점")
            score(det, raw, "Test 전체")
            print()
            score(det, [r for r in raw if not r[0].startswith("250410")], "독립 Test (Train 과 같은 촬영 묶음인 파/고추 6장 제외)")
        print(TEST_RESULT.read_text(encoding="utf-8"))
        return
    for path in args.images:
        im = cv2.imread(path)
        if im is None:
            print(json.dumps({"image": path, "error": "사진을 읽지 못했습니다"}, ensure_ascii=False))
            continue
        print(json.dumps({"image": path, "detections": det.predict(im)}, ensure_ascii=False))


if __name__ == "__main__":
    main()
