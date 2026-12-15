"""kimchi_v6 학습 — v5 의 학습 조건 · 데이터 변경 도구를 그대로 쓰고 데이터만 v6 Train 659장으로 바꾼다.

    .venv/bin/python scripts/18_build_kimchi_v6.py                 # data/yolo_v6 준비 (한 번)
    .venv/bin/python scripts/22_train_v6.py --run exp066            # 실험 학습 (여러 개: --run exp066 exp067)
    .venv/bin/python scripts/21_eval_val_classes.py exp066_v6_s_imgsz2240_aug_seed123
    .venv/bin/python scripts/22_train_v6.py --refit exp069          # 최종 조건 확정 뒤 Train+Val 재학습 (한 번)

실험 (기준서 docs/project/kimchi_v6_split.md 7장)
  exp066 · 067 · 068 · 077 · 078 : B (YOLO11s · imgsz 2240 · batch 2 · 증강, exp050 과 같은 조건), seed 123 · 7 · 42 · 1 · 2
  exp072 · 073 · 074 · 075 · 076 : B + 변형 반점 합성 (합성 원천 = v6 Train), seed 123 · 7 · 42 · 1 · 2
  exp069 · 070 · 071             : P2 검출층 + 변형 반점 합성, seed 123 · 7 · 42
  같은 조건 · 같은 seed 의 v5 실행(B: exp018 · 016 · 015 · 049 · 050, P2: exp063 · 062 · 061)과 짝지어 데이터 변경 효과를 본다 (Val 동일).
새 실험은 RUNS 에 항목을 추가한다 (번호 exp079 부터, 실행 이름에 _v6_ 포함).

Weight → models/history/kimchi_v6/<실행>.pt · 조건 기록 → reports/06_browning/<실행>_training_condition.md
Test(81장) · Bridge(56장)는 읽지 않는다.
"""
import argparse
import importlib.util
import os
import sys
from pathlib import Path
from types import SimpleNamespace

import pandas as pd
import yaml

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))
os.chdir(PROJECT_ROOT)

from src import registry  # noqa: E402
from src.train_detector import (  # noqa: E402
    best_epoch_metrics, check_training, copy_weight, rel, sha256_short, train_detector, write_condition_report,
)

_spec = importlib.util.spec_from_file_location("train_v5", PROJECT_ROOT / "scripts" / "11_train_v5.py")
v5 = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(v5)

DATASET_VERSION = "kimchi_v6"
COUNTS = {"train": 659, "val": 104}
YOLO_DIR = PROJECT_ROOT / "data" / "yolo_v6"
DATA_YAML = PROJECT_ROOT / "configs" / "dataset_v6.yaml"
MAN = PROJECT_ROOT / "manifests"
REPORT_DIR = PROJECT_ROOT / "reports" / "06_browning"
# v5 의 데이터 변경 도구(make_synth2 · r4_data_yaml)가 v6 Train 을 원천으로 쓰게 한다. 생성물은 data/yolo_v6_aug (Git 제외)
v5.paths = SimpleNamespace(yolo_dir=YOLO_DIR, dataset_yaml=DATA_YAML, manifest_dir=MAN)
v5.R4_DIR = PROJECT_ROOT / "data" / "yolo_v6_aug"

_SEEDS = [(123, "_seed123", "exp018_v5", "exp063_v5"), (7, "_seed7", "exp016_v5", "exp062_v5"), (42, "", "exp015_v5", "exp061_v5")]
RUNS = {}
for _j, (_seed, _sfx, _pair_b, _pair_p2) in enumerate(_SEEDS):
    RUNS[f"exp{66 + _j:03d}"] = {
        "change": {**v5._B, "seed": _seed}, "data": None, "run_name": f"exp{66 + _j:03d}_v6_s_imgsz2240_aug{_sfx}",
        "title": f"kimchi_v6 exp{66 + _j:03d} (B)", "compare": f"{_pair_b} (v5 Train, 같은 조건 · 같은 seed)",
        "note": f"B 조건(exp050 과 같음)을 v6 Train 으로 학습. seed {_seed}."}
    RUNS[f"exp{69 + _j:03d}"] = {
        "change": {**v5._P2, "seed": _seed}, "data": {"synth2": True}, "run_name": f"exp{69 + _j:03d}_v6_p2_cp2{_sfx}",
        "title": f"kimchi_v6 exp{69 + _j:03d} (P2 + 변형 반점 합성)", "compare": f"{_pair_p2} (v5 Train, 같은 조건 · 같은 seed)",
        "note": f"P2 검출층 + 변형 반점 합성. 합성 원천은 v6 Train 갈변(긴 변 {v5.SYNTH2_SRC_MAX_PX}px 미만). seed {_seed}."}
# 변형 반점 합성만 (P2 없음): v5 exp057(seed 7)에서 갈변 0.126 → 0.240, 다른 클래스 유지
for _j, (_seed, _sfx, _pair) in enumerate([(123, "_seed123", "v5 같은 seed 실행 없음"), (7, "_seed7", "exp057_v5_r5_cp2_seed7"),
                                           (42, "", "v5 같은 seed 실행 없음"), (1, "_seed1", "v5 같은 seed 실행 없음"),
                                           (2, "_seed2", "v5 같은 seed 실행 없음")]):
    RUNS[f"exp{72 + _j:03d}"] = {
        "change": {**v5._B, "seed": _seed}, "data": {"synth2": True}, "run_name": f"exp{72 + _j:03d}_v6_cp2{_sfx}",
        "title": f"kimchi_v6 exp{72 + _j:03d} (B + 변형 반점 합성)", "compare": f"{_pair} · 같은 seed 의 v6 B",
        "note": f"B + 변형 반점 합성 (P2 없음). 합성 원천은 v6 Train 갈변(긴 변 {v5.SYNTH2_SRC_MAX_PX}px 미만). seed {_seed}."}
# B seed 1 · 2 (v5 는 seed 5개: exp049 · exp050)
for _j, (_seed, _sfx, _pair) in enumerate([(1, "_seed1", "exp049_v5_s_imgsz2240_aug_seed1"), (2, "_seed2", "exp050_v5_s_imgsz2240_aug_seed2")]):
    RUNS[f"exp{77 + _j:03d}"] = {
        "change": {**v5._B, "seed": _seed}, "data": None, "run_name": f"exp{77 + _j:03d}_v6_s_imgsz2240_aug{_sfx}",
        "title": f"kimchi_v6 exp{77 + _j:03d} (B)", "compare": f"{_pair} (v5 Train, 같은 조건 · 같은 seed)",
        "note": f"B 조건(exp050 과 같음)을 v6 Train 으로 학습. seed {_seed}."}


def precheck():
    """data/yolo_v6 의 train · val 이 manifests/<split>_v6.csv 와 정확히 같은지 확인한다."""
    for split in ("train", "val"):
        man = pd.read_csv(MAN / f"{split}_v6.csv", encoding="utf-8-sig")
        want = {Path(n).stem for n in man["이미지 파일명"]}
        have_img = {p.stem for p in (YOLO_DIR / "images" / split).glob("*.jpg")}
        have_lbl = {p.stem for p in (YOLO_DIR / "labels" / split).glob("*.txt")}
        if want != have_img or want != have_lbl:
            raise RuntimeError(f"{rel(YOLO_DIR)}/{split} 가 manifests/{split}_v6.csv 와 다릅니다. scripts/18_build_kimchi_v6.py 로 다시 만드세요.")
        if set(man.dataset_version) != {DATASET_VERSION} or len(man) != COUNTS[split]:
            raise RuntimeError(f"manifests/{split}_v6.csv: version {set(man.dataset_version)} · {len(man)}장 (기대 {COUNTS[split]})")


def refit_yaml(spec, run_name):
    """Train + Val 학습 목록. 데이터 변경(합성)이 있으면 같은 합성을 포함한다. val 칸은 형식상 images/val (지표는 참고하지 않음)."""
    lst = v5.R4_DIR / f"train_{run_name}.txt"
    if spec["data"]:
        v5.r4_data_yaml(run_name, spec["data"])
        files = lst.read_text(encoding="utf-8").split()
    else:
        files = [str(p.resolve()) for p in sorted((YOLO_DIR / "images" / "train").glob("*.jpg"))]
    files += [str(p.resolve()) for p in sorted((YOLO_DIR / "images" / "val").glob("*.jpg"))]
    v5.R4_DIR.mkdir(parents=True, exist_ok=True)
    lst.write_text("\n".join(files) + "\n", encoding="utf-8")
    cfg = yaml.safe_load(DATA_YAML.read_text(encoding="utf-8"))
    cfg.update({"path": str(YOLO_DIR.resolve()), "train": str(lst.resolve()), "val": "images/val"})
    cfg.pop("test", None)
    out = v5.R4_DIR / f"{run_name}.yaml"
    out.write_text(yaml.safe_dump(cfg, allow_unicode=True, sort_keys=False), encoding="utf-8")
    print(f" Train+Val 학습 목록 {len(files)}줄 → {rel(lst)}")
    return out


def train_one(key, refit=False):
    spec = RUNS[key]
    cond = dict(v5.tb.BASELINE, **spec["change"])
    run_name = spec["run_name"] + ("_refit" if refit else "")
    weight = registry.weight_path(run_name)
    if weight.exists():
        raise FileExistsError(f"이미 보관된 Weight 가 있습니다: {weight}")
    if refit and not registry.weight_path(spec["run_name"]).is_file():
        raise FileNotFoundError(f"재학습 전에 {spec['run_name']} 실험 학습 · Val 비교가 끝나 있어야 합니다.")
    print("=" * 65)
    print(f" [kimchi_v6] {run_name}")
    print(" 조건: " + ", ".join(f"{k}={v}" for k, v in cond.items()))
    if refit:
        data_yaml = refit_yaml(spec, run_name)
    else:
        data_yaml = v5.r4_data_yaml(run_name, spec["data"]) if spec["data"] else DATA_YAML
    result = train_detector(data_yaml=str(data_yaml), project=str(PROJECT_ROOT / "runs"), name=run_name, **cond)
    checks = check_training(result)
    ok = all(passed for passed, _ in checks.values())
    if ok:
        # 재학습은 Val 도 학습에 들어가 best 선택이 의미 없으므로 마지막 epoch Weight 를 쓴다
        copy_weight(result["last"] if refit else result["best"], weight)
        checks["Weight 별도 보관"] = (weight.is_file(), f"`{rel(weight)}` (sha256 {sha256_short(weight)})")
    notes = ["Test(81장) · Bridge(56장)는 학습 · 검증에 쓰지 않았다. 학습 전 data/yolo_v6 train · val 이 manifests/*_v6.csv 와 같은지 확인했다.",
             "분할 기준: docs/project/kimchi_v6_split.md", f"비교 대상: {spec['compare']}.", spec["note"]]
    if refit:
        notes.insert(0, f"최종 재학습: {spec['run_name']} 과 같은 조건으로 Train 659 + Val 104장 학습. 보관 Weight = last.pt. "
                        "학습 중 Val 지표는 Val 을 학습한 뒤의 값이라 성능 판단에 쓰지 않는다.")
    if spec["data"] and spec["data"].get("synth2"):
        notes.append(f"변형 반점 합성 {v5.SYNTH2_IMAGES}장 × {v5.SYNTH2_PER_IMAGE}개 (seed {v5.SYNTH2_SEED}, `{rel(v5.R4_DIR)}/synth2`, Git 제외).")
    if cond.get("transfer"):
        notes.append(f"모델 구조: `{rel(Path(cond['model_name']))}` (YOLO11s + P2 검출층), COCO `{cond['transfer']}` 에서 이름 · 모양이 같은 층만 이어받음.")
    ref = best_epoch_metrics(result["results_csv"])
    if ref and not refit:
        notes.append(f"참고: best epoch {ref['epoch']} 학습 중 Validation P {ref['precision']:.3f} · R {ref['recall']:.3f} · "
                     f"mAP50 {ref['map50']:.3f} · mAP50-95 {ref['map50_95']:.3f}")
    REPORT_DIR.mkdir(parents=True, exist_ok=True)
    train_desc = (f"`manifests/train_v6.csv` {COUNTS['train']}장 + `manifests/val_v6.csv` {COUNTS['val']}장 (재학습)" if refit else
                  f"`manifests/train_v6.csv` {COUNTS['train']}장 (sha256 {sha256_short(MAN / 'train_v6.csv')}) / "
                  f"`manifests/val_v6.csv` {COUNTS['val']}장 (sha256 {sha256_short(MAN / 'val_v6.csv')})")
    write_condition_report(
        REPORT_DIR / f"{run_name}_training_condition.md", f"{spec['title']}{' 최종 재학습' if refit else ''} 학습 조건 (`{run_name}`)",
        {"Model": (f"YOLO11s-p2 (`{rel(Path(cond['model_name']))}`, COCO `{cond['transfer']}` 에서 맞는 층만)" if cond.get("transfer")
                   else f"YOLO{Path(cond['model_name']).stem[4:]} (`{cond['model_name']}`, COCO 사전학습)"),
         "Dataset Version": f"`{DATASET_VERSION}`", "Train / Val Manifest": train_desc, "Data 설정": f"`{rel(Path(data_yaml))}`",
         "Epoch": cond["epochs"], "Batch": cond["batch"], "Image Size": cond["imgsz"],
         "Seed": f"{cond['seed']} (deterministic=True)", "Optimizer": cond["optimizer"], "Learning Rate (lr0)": cond["lr0"],
         "Augmentation": v5._AUG_TEXT},
        result, checks, notes=notes)
    for k, (passed, detail) in checks.items():
        print(f" {'PASS' if passed else 'FAIL'}  {k}: {detail}")
    print(f" 걸린 시간: {result['seconds'] // 60}분 {result['seconds'] % 60}초")
    return ok


def main():
    ap = argparse.ArgumentParser(description="kimchi_v6 학습")
    g = ap.add_mutually_exclusive_group(required=True)
    g.add_argument("--run", nargs="+", choices=list(RUNS), help="실험 학습 (Train 659장)")
    g.add_argument("--refit", choices=list(RUNS), help="최종 조건 재학습 (Train 659 + Val 104장)")
    args = ap.parse_args()
    precheck()
    print(f" Dataset {DATASET_VERSION}: train {COUNTS['train']}장 / val {COUNTS['val']}장 (manifest 와 폴더 일치)")
    for key in ([args.refit] if args.refit else args.run):
        if not train_one(key, refit=bool(args.refit)):
            sys.exit(1)


if __name__ == "__main__":
    main()
