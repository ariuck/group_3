"""갈변 전담 모델을 YOLO11m 으로 (exp302): exp293(YOLO11s 전담)과 같은 1408 조각 데이터로 학습해 모델 크기의 효과를 본다.

    KIMCHI_DATA=v10 .venv/bin/python scripts/55_browning_11m_v10.py probe              # 1 epoch 시간 · GPU 메모리 재기 (데이터 일부)
    KIMCHI_DATA=v10 .venv/bin/python scripts/55_browning_11m_v10.py train exp302
    KIMCHI_DATA=v10 .venv/bin/python scripts/55_browning_11m_v10.py eval <기본 실행>:<전담 실행> ...   # → val_v10_metrics.csv

데이터 · 방법은 33번(exp293)과 같다: 1단계 매번 새로 합성한 갈변 조각(data/yolo_v10_aug/mega) → 2단계 실제 조각 + 변형 반점 합성
(data/yolo_v10_aug/tiles1408) 10 epoch, lr0 0.0002. 조각 1408, batch 4 (메모리가 넘치면 2).
다른 점은 시작 Weight 하나: exp293 은 YOLO11s 기본 모델(exp263, 사진 전체 80 epoch), exp302 는 COCO 사전학습 yolo11m.pt.
COCO 에서 시작하므로 1단계는 lr0 0.001 · warmup 3 epoch 으로 시작하고 epoch 을 늘렸다 (S1_EPOCHS, probe 로 잰 시간에 맞춤).
Train 만 쓴다. Test · Bridge 는 읽지 않는다. 22 · 31 · 33 번은 고치지 않고 불러서 쓴다.
결과: models/history/kimchi_v10/<실행>.pt
"""
import argparse
import importlib.util
import os
import shutil
import subprocess
import sys
import time
from pathlib import Path

import torch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
VER = os.environ.get("KIMCHI_DATA", "v6")
T = 1408
RUNS = {"exp302": ("exp302_v10_browning_11m_seed42", ROOT / "yolo11m.pt", 42)}
# 1단계(매번 새 합성) epoch. exp293 은 10 (11s 기본 모델에서 시작).
# probe (RTX 3060 12GB, batch 4, GPU 최대 10.1GB): 2.5 it/s → 1단계 약 9분/epoch · 2단계 약 4분/epoch → 24 + 10 epoch ≈ 4.3시간
S1_EPOCHS = {"exp302": 24}
S2_EPOCHS = 10               # 2단계(실제 조각) — exp293 과 같다


def _load(name, file):
    spec = importlib.util.spec_from_file_location(name, ROOT / "scripts" / file)
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


def _modules():
    if VER != "v10":
        sys.exit(f"KIMCHI_DATA=v10 으로 실행하세요 (지금 {VER})")
    t31, t33 = _load("tiles31", "31_browning_tiles_v6.py"), _load("mega33", "33_mega_synth_v6.py")
    if not (t33.OUT / "done.txt").is_file():   # 1단계 바탕 조각. 33번이 spawn 프로세스를 써서 33번을 직접 실행한다
        subprocess.run([sys.executable, str(ROOT / "scripts" / "33_mega_synth_v6.py"), "base"], check=True)
    t31.build()       # 2단계 실제 조각 (이미 있으면 건너뜀)
    return t31, t33


def _cond(t31, start, epochs, lr0, seed, batch, stage1):
    cond = {**t31.t22.v5.tb.BASELINE, **t31.t22.v5._B, "model_name": str(start), "imgsz": T, "batch": batch,
            "epochs": epochs, "lr0": lr0, "seed": seed}
    if stage1:
        from src.mega_dataset import MegaTrainer
        cond.update({"trainer": MegaTrainer, "close_mosaic": 2})   # COCO 시작이라 warmup 은 기본(3 epoch) 그대로
    else:
        cond["warmup_epochs"] = 0
    return cond


def _is_oom(exc):
    return isinstance(exc, torch.cuda.OutOfMemoryError) or "out of memory" in str(exc).lower()


def probe(batch):
    """1단계 · 2단계를 데이터 20% 로 1 epoch 씩 돌려 시간과 GPU 메모리를 잰다 (runs/exp302_probe_* 는 끝나면 지운다)."""
    t31, t33 = _modules()
    os.environ["MEGA_MIX"] = "0"
    for tag, data, stage1 in (("s1", t33.OUT, True), ("s2", t31.DATA, False)):
        name = f"exp302_probe_{tag}"
        shutil.rmtree(ROOT / "runs" / name, ignore_errors=True)
        torch.cuda.reset_peak_memory_stats()
        t0 = time.time()
        cond = _cond(t31, RUNS["exp302"][1], 1, 0.001, 42, batch, stage1)
        t31.train_detector(data_yaml=str(data / "data.yaml"), project=str(ROOT / "runs"), name=name, fraction=0.2, plots=False, **cond)
        n = len(list((data / "images").glob("*.jpg")))
        print(f"PROBE {tag} batch {batch}: 조각 {n}장 중 20% 1 epoch {time.time() - t0:.0f}초 · "
              f"GPU 최대 {torch.cuda.max_memory_reserved() / 2 ** 30:.1f}GB", flush=True)
        shutil.rmtree(ROOT / "runs" / name, ignore_errors=True)


def train(keys, batch):
    t31, t33 = _modules()
    for key in keys:
        run, start, seed = RUNS[key]
        weight = t31.registry.weight_path(run)
        if weight.exists():
            raise FileExistsError(weight)
        os.environ["MEGA_MIX"] = "0"
        stages = (("_s1", t33.OUT, S1_EPOCHS[key], 0.001, True), ("", t31.DATA, S2_EPOCHS, 0.0002, False))
        for tag, data, epochs, lr0, stage1 in stages:
            part = ROOT / "runs" / (run + tag) / "weights" / "last.pt"
            if part.is_file():   # 중단된 학습을 이어서 한다 (끝난 단계면 그대로 쓴다)
                from ultralytics import YOLO
                ck = torch.load(part, map_location="cpu", weights_only=False)
                if ck.get("epoch", -1) >= 0:
                    os.environ["MEGA_SALT"] = str(ck["epoch"] + 1)
                    print(f"{run}{tag}: {ck['epoch'] + 1} epoch 뒤부터 이어서", flush=True)
                    YOLO(str(part)).train(resume=True, trainer=_cond(t31, start, 1, lr0, seed, batch, stage1).get("trainer"), workers=4)
                start = part
                continue
            while True:
                try:
                    res = t31.train_detector(data_yaml=str(data / "data.yaml"), project=str(ROOT / "runs"), name=run + tag,
                                             **_cond(t31, start, epochs, lr0, seed, batch, stage1))
                    break
                except Exception as exc:   # 메모리가 넘치면 batch 4 → 2 로 한 번만 낮춘다 (1 은 쓰지 않는다)
                    if not _is_oom(exc) or batch <= 2:
                        raise
                    print(f"{run}{tag}: GPU 메모리 부족 → batch {batch} → 2 로 다시", flush=True)
                    batch = 2
                    torch.cuda.empty_cache()
                    shutil.rmtree(ROOT / "runs" / (run + tag), ignore_errors=True)
            bad = {k: d for k, (ok, d) in t31.check_training(res).items() if not ok}
            if bad:
                sys.exit(f"{run}{tag} 실패: {bad}")
            start = Path(res["last"])
            print(f"{run}{tag} batch {batch} · {res['seconds'] // 60}분 · GPU 최대 {torch.cuda.max_memory_reserved() / 2 ** 30:.1f}GB", flush=True)
        weight.parent.mkdir(parents=True, exist_ok=True)
        t31.copy_weight(start, weight)
        print(f"{run} 완료 → {weight}", flush=True)


def main():
    ap = argparse.ArgumentParser(description="갈변 전담 모델 YOLO11m")
    ap.add_argument("cmd", choices=["probe", "train", "eval"])
    ap.add_argument("items", nargs="*")
    ap.add_argument("--batch", type=int, default=4, choices=[2, 4])
    ap.add_argument("--device", default="0")
    a = ap.parse_args()
    if a.cmd == "probe":
        probe(a.batch)
    elif a.cmd == "train":
        train(a.items or ["exp302"], a.batch)
    else:
        t31, _ = _modules()
        t31.evaluate(a.items, a.device, False, "v10")   # 31번 eval 과 같은 채점 (원본 Val 을 4×2 조각으로 추론, kimchi_v10 Val 라벨)


if __name__ == "__main__":
    main()
