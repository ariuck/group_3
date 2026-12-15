"""6라운드(갈변 개선) — 보관된 Weight 를 같은 Validation 104장에서 Class 별로 다시 채점한다.

학습 중 Val 은 전체 mAP 만 남기므로, 갈변(Class 5)과 나머지 Class 를 같은 코드 · 같은 조건으로 비교하려고 만든 스크립트다.
Frozen Test · Bridge Holdout 은 쓰지 않는다 (split="val" 고정).

    .venv/bin/python scripts/21_eval_val_classes.py exp018_v5_s_imgsz2240_aug_seed123 exp063_v5_r5_p2_cp2_seed123

결과 (실행마다 한 줄씩 덧붙이고, 같은 실행은 새 값으로 바꾼다):
    reports/06_browning/val_class_metrics.csv   실행 × Class 지표
    runs/eval/r6_<실행>/                         Ultralytics 평가 원본 (PR 곡선 · Confusion Matrix)
"""
import csv
import os
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))
os.chdir(PROJECT_ROOT)

import yaml  # noqa: E402

from src import registry  # noqa: E402
from src.evaluate_detector import evaluate_detector  # noqa: E402

DATA_YAML = PROJECT_ROOT / "configs" / "dataset.yaml"
OUT_CSV = PROJECT_ROOT / "reports" / "06_browning" / "val_class_metrics.csv"
FIELDS = ["run", "imgsz", "class_id", "class_name", "images", "instances", "precision", "recall", "map50", "map50_95"]


def eval_run(run_name):
    weight = registry.find_weight(run_name)
    args = yaml.safe_load((PROJECT_ROOT / "runs" / run_name / "args.yaml").read_text(encoding="utf-8"))
    imgsz = int(args["imgsz"])
    r = evaluate_detector(weight, DATA_YAML, "val", imgsz=imgsz, batch=1,
                          project=PROJECT_ROOT / "runs" / "eval", name=f"r6_{run_name}", rect=False)
    rows = [{"run": run_name, "imgsz": imgsz, "class_id": "all", "class_name": "all", "images": r["images"],
             "instances": r["instances"], "precision": r["precision"], "recall": r["recall"],
             "map50": r["map50"], "map50_95": r["map50_95"]}]
    rows += [{"run": run_name, "imgsz": imgsz, **{k: c[k] for k in FIELDS[2:]}} for c in r["per_class"] if c["note"] == ""]
    return rows


def main():
    runs = sys.argv[1:]
    if not runs:
        sys.exit(__doc__)
    old = []
    if OUT_CSV.exists():
        with OUT_CSV.open(encoding="utf-8") as f:
            old = [row for row in csv.DictReader(f) if row["run"] not in runs]
    new = [row for run in runs for row in eval_run(run)]
    OUT_CSV.parent.mkdir(parents=True, exist_ok=True)
    with OUT_CSV.open("w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=FIELDS)
        w.writeheader()
        w.writerows(old + new)
    print(f"{'run':<40} {'all':>7} {'갈변':>7} {'갈변R':>7}")
    for run in runs:
        rr = {row["class_id"]: row for row in new if row["run"] == run}
        print(f"{run:<40} {float(rr['all']['map50_95']):>7.3f} {float(rr[5]['map50_95']):>7.3f} {float(rr[5]['recall']):>7.3f}")
    print(f"기록: {OUT_CSV.relative_to(PROJECT_ROOT)}")


if __name__ == "__main__":
    main()
