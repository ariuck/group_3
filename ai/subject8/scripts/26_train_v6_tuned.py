"""kimchi_v6 B + 변형 반점 합성(synth2) 하이퍼파라미터 개선 실험 (손상우 구간 exp164+).

공식 v6 기준(22_train_v6.py)의 precheck · synth2(150장 × 3개, seed=0) · Val 104장 검증을 그대로 사용하되,
22_train_v6.py 등록표를 직접 수정하지 않고 독립 스크립트로 하이퍼파라미터(scale · close_mosaic · cos_lr · cls 등)를 검증한다.
Test(81장) · Bridge(56장)는 절대 읽지 않는다.
"""
import argparse
import importlib.util
import os
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))
os.chdir(PROJECT_ROOT)

from src.train_detector import best_epoch_metrics, check_training, copy_weight, rel, sha256_short, train_detector  # noqa: E402

_spec = importlib.util.spec_from_file_location("train_v6", PROJECT_ROOT / "scripts" / "22_train_v6.py")
v6 = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(v6)


def main():
    ap = argparse.ArgumentParser(description="kimchi_v6 B + synth2 하이퍼파라미터 개선 학습")
    ap.add_argument("--name", required=True, help="실행 이름 (예: exp164_v6_cp2_scale025_cos_seed42)")
    ap.add_argument("--model", default="yolo11s.pt")
    ap.add_argument("--epochs", type=int, default=50)
    ap.add_argument("--imgsz", type=int, default=2240)
    ap.add_argument("--batch", type=int, default=2)
    ap.add_argument("--lr0", type=float, default=0.001)
    ap.add_argument("--scale", type=float, default=0.25, help="랜덤 스케일 축소/확대 폭 (기본 0.5 -> 소형 반점 보호 0.25)")
    ap.add_argument("--close-mosaic", type=int, default=15)
    ap.add_argument("--cos-lr", action="store_true")
    ap.add_argument("--cls", type=float, default=0.5, help="분류 손실 가중치 (기본 0.5)")
    ap.add_argument("--seed", type=int, default=42)
    ap.add_argument("--workers", type=int, default=4)
    ap.add_argument("--no-synth2", action="store_true")
    args = ap.parse_args()

    v6.precheck()
    data_opts = {} if args.no_synth2 else {"synth2": True}
    data_yaml = v6.v5.r4_data_yaml(args.name, data_opts)

    print("=" * 65)
    print(f" [Subject 08] kimchi_v6 튜닝 실험: {args.name}")
    print(f"  model={args.model} imgsz={args.imgsz} batch={args.batch} epochs={args.epochs} seed={args.seed}")
    print(f"  lr0={args.lr0} cos_lr={args.cos_lr} scale={args.scale} close_mosaic={args.close_mosaic} cls={args.cls}")
    print("=" * 65)

    result = train_detector(
        model_name=args.model,
        data_yaml=str(data_yaml),
        epochs=args.epochs,
        imgsz=args.imgsz,
        batch=args.batch,
        seed=args.seed,
        project=str(PROJECT_ROOT / "runs"),
        name=args.name,
        optimizer="AdamW",
        lr0=args.lr0,
        cos_lr=args.cos_lr,
        scale=args.scale,
        close_mosaic=args.close_mosaic,
        cls=args.cls,
        workers=args.workers,
        patience=args.epochs,
        flipud=0.5,
        hsv_v=0.6,
    )

    checks = check_training(result)
    weight = PROJECT_ROOT / "models" / "history" / "kimchi_v6" / f"{args.name}.pt"
    if all(passed for passed, _ in checks.values()) and not weight.exists():
        copy_weight(result["best"], weight)
        print(f" Weight 보관: {rel(weight)} (sha256 {sha256_short(weight)})")

    ref = best_epoch_metrics(result["results_csv"])
    if ref:
        print(f" Best Epoch {ref['epoch']}: P={ref['precision']:.4f} R={ref['recall']:.4f} "
              f"mAP50={ref['map50']:.4f} mAP50-95={ref['map50_95']:.4f}")
    print(f" 소요 시간: {result['seconds'] // 60}분 {result['seconds'] % 60}초")


if __name__ == "__main__":
    main()
