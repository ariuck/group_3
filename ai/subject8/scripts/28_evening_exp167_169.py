"""exp167~169: 석범님 exp200~202 (cp3) 가중치에 exp110~114 우승 마무리(실제+합성50장, box=10, 10ep) 적용.

- Val 104장만 사용 (Test 81장 · Bridge 56장 미접촉)
- 22_train_v6.py 등록표 미수정
- 완료 후 21_eval_val_classes.py 공식 채점 + 29_fuse_models_v6.py 3모델 WBF 채점 + (--shutdown 시 180초 후 PC 자동 종료)
"""
import argparse
import importlib.util
import os
import shutil
import subprocess
import sys
from datetime import datetime
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))
os.chdir(PROJECT_ROOT)

from src.train_detector import best_epoch_metrics, check_training, copy_weight, rel, sha256_short, train_detector  # noqa: E402

_spec = importlib.util.spec_from_file_location("train_v6", PROJECT_ROOT / "scripts" / "22_train_v6.py")
v6 = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(v6)

PY = PROJECT_ROOT / ".venv" / "Scripts" / "python.exe"
LOG_PATH = PROJECT_ROOT / "logs" / "sonny_exp167_169.log"
V6_MODELS = PROJECT_ROOT / "models" / "history" / "kimchi_v6"


def log(msg: str):
    LOG_PATH.parent.mkdir(parents=True, exist_ok=True)
    line = f"[{datetime.now().strftime('%Y-%m-%d %H:%M:%S')}] {msg}"
    print(line, flush=True)
    with LOG_PATH.open("a", encoding="utf-8") as f:
        f.write(line + "\n")


def make_ftsyn50_yaml(run_name: str) -> Path:
    """v6 Train 659장 + v6 synth2 앞 50장 = 709장 yaml 생성 (exp105~114와 동일)."""
    import yaml
    v6.v5.R4_DIR.mkdir(parents=True, exist_ok=True)
    train_imgs = sorted((v6.YOLO_DIR / "images" / "train").glob("*.jpg"))
    synth_imgs = sorted(v6.v5.make_synth2())[:50]
    files = [str(p.resolve()) for p in train_imgs] + [str(p.resolve()) for p in synth_imgs]
    lst = v6.v5.R4_DIR / f"train_{run_name}.txt"
    lst.write_text("\n".join(files) + "\n", encoding="utf-8")
    cfg = yaml.safe_load(v6.DATA_YAML.read_text(encoding="utf-8"))
    cfg.update({"path": str(v6.YOLO_DIR.resolve()), "train": str(lst.resolve()), "val": "images/val"})
    cfg.pop("test", None)
    out = v6.v5.R4_DIR / f"{run_name}.yaml"
    out.write_text(yaml.safe_dump(cfg, allow_unicode=True, sort_keys=False), encoding="utf-8")
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--shutdown", action="store_true")
    args = ap.parse_args()

    v6.precheck()
    log("=== exp167~169 (exp200~202 + 실제/합성50 10ep box=10 마무리) 시작 ===")

    jobs = [
        ("exp167_v6_cp3_ftsyn50_box10_seed123", "exp200_v6_cp3_seed123.pt", 123),
        ("exp168_v6_cp3_ftsyn50_box10_seed7", "exp201_v6_cp3_seed7.pt", 7),
        ("exp169_v6_cp3_ftsyn50_box10_seed42", "exp202_v6_cp3.pt", 42),
    ]
    completed = []

    for run_name, src_pt_name, seed in jobs:
        dst_pt = V6_MODELS / f"{run_name}.pt"
        if not dst_pt.is_file():
            src_pt = V6_MODELS / src_pt_name
            data_yaml = make_ftsyn50_yaml(run_name)
            log(f"START train {run_name} from {src_pt_name} (seed={seed}, 10ep, box=10.0, lr0=0.0002)")
            result = train_detector(
                model_name=str(src_pt),
                data_yaml=str(data_yaml),
                epochs=10,
                imgsz=2240,
                batch=2,
                seed=seed,
                project=str(PROJECT_ROOT / "runs"),
                name=run_name,
                optimizer="AdamW",
                lr0=0.0002,
                warmup_epochs=0,
                box=10.0,
                workers=4,
                patience=10,
                flipud=0.5,
                hsv_v=0.6,
            )
            checks = check_training(result)
            if all(passed for passed, _ in checks.values()):
                copy_weight(result["best"], dst_pt)
                log(f"DONE train {run_name} -> {rel(dst_pt)} (sha256 {sha256_short(dst_pt)})")
            else:
                log(f"FAIL checks {run_name}: {checks}")
                continue
        else:
            log(f"SKIP train (exists): {run_name}")

        res = subprocess.run([str(PY), "scripts/21_eval_val_classes.py", run_name], cwd=PROJECT_ROOT)
        if res.returncode == 0:
            log(f"DONE eval {run_name}")
            completed.append(run_name)

    if len(completed) == 3:
        log("START 3-model WBF evaluation (exp167 + exp168 + exp169)")
        subprocess.run(
            [str(PY), "scripts/29_fuse_models_v6.py", "--wbf", *completed, "--name", "wbf_exp167_169"],
            cwd=PROJECT_ROOT,
        )
        log("DONE 3-model WBF evaluation")

    log("=== exp167~169 저녁 큐 전체 종료 ===")
    if args.shutdown:
        log("180초 후 PC 자동 종료 예약 (shutdown /s /t 180)")
        subprocess.run(["shutdown", "/s", "/t", "180", "/c", "kimchi_v6 exp167~169 완료 - 3분 후 자동 종료"])


if __name__ == "__main__":
    main()
