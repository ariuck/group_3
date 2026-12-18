"""kimchi_v6 개선 실험 (exp072+): YOLO11s-P2 + COCO 백본·시프트 넥 이식 + v6 변형 반점 합성(synth2).

설계 근거 (v5 exp063 · exp066 진단 결과 반영):
  - exp063 (COCO 0~16만 이식, 17~29 랜덤): P2 갈변은 0.107 -> 0.237로 급상승했으나,
    번호가 밀린 P4/P5 넥(23·25·26·28)이 랜덤 초기화되어 타 클래스 하락(전체 0.725).
  - exp066 (exp050 96.7% 이식, P3~P5 Detect 포함): 전체는 0.743으로 회복했으나,
    이미 수렴한 P3~P5 Detect 헤드가 신규 P2 헤드의 gradient를 빼앗아 갈변 정체(0.103).
  - 해결책 (exp072):
    1) COCO yolo11s.pt에서 백본(0~10) + FPN(11~16) + 시프트된 PAN P4/P5 넥(17->23, 19->25, 20->26, 22->28)까지 이식 (~85%)
    2) 4개 Detect 헤드(P2/P3/P4/P5)는 모두 동등하게 새로 초기화 + lr0=0.001 + epochs=60으로 공정 경쟁
    3) kimchi_v6 Train 659장(실제 소형 갈변 27개, v5 대비 3.4배) + v6 기반 synth2 변형 합성 적용

Val 104장만 검증에 사용하며 Test(81장) · Bridge(56장)는 절대 읽지 않는다.
"""
import argparse
import importlib.util
import os
import sys
from pathlib import Path

import torch
import yaml
from ultralytics import YOLO
from ultralytics.nn.tasks import DetectionModel

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))
os.chdir(PROJECT_ROOT)

from src import registry  # noqa: E402
from src.train_detector import best_epoch_metrics, check_training, copy_weight, rel, sha256_short, train_detector  # noqa: E402

_spec = importlib.util.spec_from_file_location("train_v6", PROJECT_ROOT / "scripts" / "22_train_v6.py")
v6 = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(v6)


def build_coco_shifted_p2_checkpoint(coco_pt: str, p2_yaml: Path, data_yaml: Path, out_pt: Path) -> tuple[int, int, int, int]:
    """COCO yolo11s.pt에서 백본(0~16) + 시프트된 P4/P5 넥(17->23, 19->25, 20->26, 22->28)만 이식.
    Detect(29) 4개 헤드(P2~P5)는 모두 동등하게 새로 초기화한다.
    """
    src_sd = YOLO(coco_pt).model.float().state_dict()
    ds_cfg = yaml.safe_load(data_yaml.read_text(encoding="utf-8"))
    names = {int(k): v for k, v in ds_cfg["names"].items()}

    dst_model = DetectionModel(str(p2_yaml), nc=len(names), verbose=False)
    dst_model.names = names
    dst_sd = dst_model.state_dict()

    layer_map = {17: 23, 19: 25, 20: 26, 22: 28}
    matched_tensors = 0
    matched_params = 0
    total_params = sum(v.numel() for v in dst_sd.values())

    new_sd = dict(dst_sd)
    for k, v in src_sd.items():
        parts = k.split(".")
        if parts[0] != "model":
            continue
        idx = int(parts[1])
        target_k = None
        if idx <= 16:
            target_k = k
        elif idx in layer_map:
            parts[1] = str(layer_map[idx])
            target_k = ".".join(parts)
        if target_k and target_k in new_sd and new_sd[target_k].shape == v.shape:
            new_sd[target_k] = v.clone()
            matched_tensors += 1
            matched_params += v.numel()

    dst_model.load_state_dict(new_sd, strict=True)
    out_pt.parent.mkdir(parents=True, exist_ok=True)
    torch.save({"model": dst_model.half()}, out_pt)
    return matched_tensors, len(dst_sd), matched_params, total_params


def main():
    ap = argparse.ArgumentParser(description="kimchi_v6 P2 + COCO 시프트 넥 이식 학습")
    ap.add_argument("--name", default="exp072_v6_p2_cocoshift_cp2_seed123")
    ap.add_argument("--init-weight", default="", help="이미 학습된 P2 체크포인트에서 이어서 파인튜닝할 때 지정")
    ap.add_argument("--epochs", type=int, default=60)
    ap.add_argument("--imgsz", type=int, default=2240)
    ap.add_argument("--batch", type=int, default=1)
    ap.add_argument("--lr0", type=float, default=0.001)
    ap.add_argument("--cos-lr", action="store_true")
    ap.add_argument("--close-mosaic", type=int, default=10)
    ap.add_argument("--seed", type=int, default=123)
    ap.add_argument("--workers", type=int, default=4)
    ap.add_argument("--no-synth2", action="store_true")
    args = ap.parse_args()

    v6.precheck()
    if args.init_weight:
        init_pt = PROJECT_ROOT / args.init_weight
        print("=" * 65)
        print(f" [Subject 08] kimchi_v6 P2 추가 파인튜닝: {args.name}")
        print(f"  초기 가중치: {rel(init_pt)} / lr0={args.lr0} / cos_lr={args.cos_lr} / close_mosaic={args.close_mosaic} / epochs={args.epochs}")
        print("=" * 65)
    else:
        p2_yaml = PROJECT_ROOT / "configs" / "yolo11s-p2.yaml"
        init_pt = v6.v5.R4_DIR / "init_p2_coco_shift.pt"
        mt, tt, mp, tp = build_coco_shifted_p2_checkpoint("yolo11s.pt", p2_yaml, v6.DATA_YAML, init_pt)

        print("=" * 65)
        print(f" [Subject 08] kimchi_v6 P2 COCO 시프트 넥 이식: {args.name}")
        print(f"  이식 텐서: {mt}/{tt}, 이식 파라미터: {mp:,}/{tp:,} ({mp / tp * 100:.1f}%)")
        print(f"  Detect 헤드(P2~P5): 4개 모두 동등 신규 초기화 / lr0={args.lr0} / epochs={args.epochs}")
        print("=" * 65)

    data_opts = {} if args.no_synth2 else {"synth2": True}
    data_yaml = v6.v5.r4_data_yaml(args.name, data_opts)

    result = train_detector(
        model_name=str(init_pt),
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
        close_mosaic=args.close_mosaic,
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
