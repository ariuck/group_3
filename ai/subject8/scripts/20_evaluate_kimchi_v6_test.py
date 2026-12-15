"""kimchi_v6 새 Test 평가 전용 스크립트.

기존 v5 Test 평가와 분리하여 v6 Test(87장)만 평가한다.
모델 선택/튜닝에는 Val만 사용하고, Test 결과를 본 뒤 모델을 다시 고르지 않는다.

실행:
    python scripts/20_evaluate_kimchi_v6_test.py --model exp050_v5_s_imgsz2240_aug_seed2 --confirm-v6-test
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

from src import registry  # noqa: E402
from src.evaluate_detector import evaluate_detector  # noqa: E402
from src.train_detector import rel, sha256_short  # noqa: E402

DATA_YAML = PROJECT_ROOT / "configs" / "dataset_v6.yaml"
OUT_DIR = PROJECT_ROOT / "reports" / "07_kimchi_v6_test"
FIG_DIR = PROJECT_ROOT / "reports" / "figures" / "kimchi_v6_test"


def main():
    ap = argparse.ArgumentParser(description="kimchi_v6 Test 평가 (87장)")
    ap.add_argument("--model", default="exp050_v5_s_imgsz2240_aug_seed2",
                    help="registry에 등록된 실행명 또는 .pt 경로")
    ap.add_argument("--confirm-v6-test", action="store_true",
                    help="v6 Test를 평가용으로 사용한다는 확인")
    args = ap.parse_args()

    if not args.confirm_v6_test:
        sys.exit("평가를 진행하려면 --confirm-v6-test 를 명시하세요.")
    if not DATA_YAML.is_file():
        sys.exit(f"Dataset YAML이 없습니다: {rel(DATA_YAML)}")
    if not (PROJECT_ROOT / "data" / "yolo_v6" / "images" / "test").is_dir():
        sys.exit("v6 Test 이미지가 없습니다. 먼저 v6 데이터셋을 복원하세요.")

    OUT_DIR.mkdir(parents=True, exist_ok=True)
    metrics_path = OUT_DIR / "test_metrics.csv"
    class_path = OUT_DIR / "test_class_metrics.csv"
    if metrics_path.exists() or class_path.exists():
        sys.exit(f"{rel(OUT_DIR)} 에 평가 결과가 이미 있습니다. 기존 결과를 덮어쓰지 않습니다.")

    weight, run = registry.resolve(args.model)
    train_args = registry.run_args(run)
    print("=" * 70)
    print(f"[kimchi_v6] Test 평가 · {run}")
    print(f"Weight: {rel(weight)}")
    print(f"SHA256: {sha256_short(weight)}")
    print(f"Dataset: {rel(DATA_YAML)} · imgsz={train_args['imgsz']}")
    print("=" * 70)

    result = evaluate_detector(
        weight, DATA_YAML, split="test",
        imgsz=train_args["imgsz"], batch=max(1, train_args["batch"]),
        project=PROJECT_ROOT / "runs" / "eval",
        name=f"kimchi_v6_test_{run}",
        allow_test=True,
    )

    with metrics_path.open("w", encoding="utf-8", newline="") as f:
        writer = csv.writer(f)
        writer.writerow(["model_version", "weight", "weight_sha256", "dataset_version", "split",
                         "imgsz", "batch", "images", "instances", "precision", "recall", "map50", "map50_95"])
        writer.writerow([run, rel(weight), sha256_short(weight), "kimchi_v6", "test",
                         train_args["imgsz"], train_args["batch"], result["images"], result["instances"],
                         result["precision"], result["recall"], result["map50"], result["map50_95"]])

    with class_path.open("w", encoding="utf-8-sig", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=list(result["per_class"][0]))
        writer.writeheader()
        writer.writerows(result["per_class"])

    FIG_DIR.mkdir(parents=True, exist_ok=True)
    for src, dst in (
        ("confusion_matrix.png", "test_confusion_matrix.png"),
        ("confusion_matrix_normalized.png", "test_confusion_matrix_normalized.png"),
        ("BoxPR_curve.png", "test_pr_curve.png"),
    ):
        source = result["save_dir"] / src
        if source.is_file():
            import shutil
            shutil.copy2(source, FIG_DIR / dst)

    print(f"\nTest {result['images']}장 · 정답 BBox {result['instances']}개")
    print(f"P {result['precision']:.3f} | R {result['recall']:.3f} | "
          f"mAP50 {result['map50']:.3f} | mAP50-95 {result['map50_95']:.3f}")
    print("Class별:")
    for row in result["per_class"]:
        print(f"  {row['class_id']} {row['class_name']:<22} "
              f"instances={row['instances']:>4} mAP50-95={row['map50_95']}")
    print(f"저장: {rel(OUT_DIR)} · {rel(FIG_DIR)}")


if __name__ == "__main__":
    main()
