"""kimchi_v6 학습 — v5 의 학습 조건 · 데이터 변경 도구를 그대로 쓰고 데이터만 v6 Train 659장으로 바꾼다.

    .venv/bin/python scripts/18_build_kimchi_v6.py                 # data/yolo_v6 준비 (한 번)
    .venv/bin/python scripts/22_train_v6.py --run exp066            # 실험 학습 (여러 개: --run exp066 exp067)
    .venv/bin/python scripts/21_eval_val_classes.py exp066_v6_s_imgsz2240_aug_seed123
    .venv/bin/python scripts/22_train_v6.py --prepare exp200        # 합성 사진만 만들기 (학습 없음, 눈으로 확인용)
    .venv/bin/python scripts/22_train_v6.py --refit exp069          # 최종 조건 확정 뒤 Train+Val 재학습 (한 번)

실험 (기준서 docs/project/kimchi_v6_split.md 7장)
  exp066 · 067 · 068 · 077 · 078 : B (YOLO11s · imgsz 2240 · batch 2 · 증강, exp050 과 같은 조건), seed 123 · 7 · 42 · 1 · 2
  exp072 · 073 · 074 · 075 · 076 : B + 변형 반점 합성 (합성 원천 = v6 Train), seed 123 · 7 · 42 · 1 · 2
  exp069 · 070 · 071             : P2 검출층 + 변형 반점 합성, seed 123 · 7 · 42
  같은 조건 · 같은 seed 의 v5 실행(B: exp018 · 016 · 015 · 049 · 050, P2: exp063 · 062 · 061)과 짝지어 데이터 변경 효과를 본다 (Val 동일).
  exp120                         : B + 변형 반점 합성 2배 (합성 사진 150 → 300장), seed 123              — 김동훈
  exp140                         : P2 검출층만 (합성 없음), seed 123                                    — 이후영
  exp180 · 181                   : 서비스 모델 exp050 에서 이어 학습 + 변형 반점 합성 (20 epoch, lr0 0.0002), seed 123 · 7 — 지혜성
  exp100 ~ 104                   : B + 합성(exp072~076)에서 실제 사진만으로 10 epoch 마무리 (lr0 0.0002), seed 123 · 7 · 42 · 1 · 2 — 강동연
  exp105 ~ 109                   : 위와 같되 마무리에 합성 사진 50장(150장 중 앞 50장)을 남김 — 강동연
  exp110 ~ 114                   : exp105 ~ 109 와 같되 box 손실 7.5 → 10 — 강동연
  exp115 ~ 119                   : exp105 ~ 109 와 같되 갈변(Class 5) 분류 손실 가중치 3 — 강동연
  exp182                         : B + 변형 반점 합성 절반 (합성 사진 150 → 75장), seed 123                 — 지혜성
  exp183                         : B + 변형 반점 합성, 80 epoch (기본 50), seed 42                          — 지혜성
  exp184 · 185                   : exp182 와 같은 조건 (합성 75장), seed 7 · 42 — 3-seed 평균용              — 지혜성
  exp186 · 187                   : B + 변형 반점 합성, imgsz 2880 · batch 1 (기본 2240 · 2), seed 42 · 123     — 지혜성
  exp188 · 189                   : exp183 과 같은 조건 (B + 합성, 80 epoch), seed 123 · 7 — 3-seed 평균용        — 지혜성
  exp190 ~ 192                   : exp105 · 106 · 107 과 같되 작은 박스에 NWD 손실 (src/nwd.py), seed 123 · 7 · 42 — 지혜성
  exp193 ~ 195                   : exp105 · 106 · 107 과 같되 정상 사진 추가 (Train 의 이물 없는 부분, src/normal_crops.py), seed 123 · 7 · 42 — 지혜성
  exp200 · 201 · 202             : B + 변형 반점 합성(배추 없는 사진 제외) + G17 이물을 배추 위에 합성, seed 123 · 7 · 42   — 석범 (번호 구간은 팀 확인 전)
  exp212                         : exp200 에서 실제 사진 + 변형 반점 합성 3000장(지금의 20배, 배추 없는 사진 제외)으로 10 epoch 마무리 — 석범
  exp213                         : exp200 에서 학습 중 즉석 합성(반점 3 + G17 이물 2, 사진마다 매번 새로) · 실제 사진 45번 반복 · 정상 사진 약 10% — 석범
  exp214                         : exp200 에서 실제 사진 + 정상 김치 사진(이물을 깨끗한 배추로 덮은 것) 10% 로 10 epoch 마무리 — 석범
  exp203 ~ 211                   : exp200 ~ 202 를 exp100 ~ 114 와 같은 세 조건으로 10 epoch 마무리 (실제만 203~205 · 합성 50장 206~208 · box 10 209~211) — 석범
새 실험 번호는 사람별 구간을 쓴다 (PC 여러 대가 동시에 학습해도 겹치지 않게, 2026-12-15 팀 합의):
  강동연 exp100~119 · 김동훈 exp120~139 · 이후영 exp140~159 · 손상우 exp160~179 · 지혜성 exp180~199. exp079~099 는 쓰지 않는다.
  학습 전에 RUNS 에 항목을 추가해 main 에 먼저 올리고(실행 이름에 _v6_ 포함), 결과를 올릴 때 같은 경로 파일이 main 에 없는지 확인한다.

Weight → models/history/kimchi_v6/<실행>.pt · 조건 기록 → reports/06_browning/<실행>_training_condition.md
Test(81장) · Bridge(56장)는 읽지 않는다.
"""
import argparse
import importlib.util
import os
import sys
from contextlib import contextmanager
from pathlib import Path
from types import SimpleNamespace

import pandas as pd
import yaml

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))
os.chdir(PROJECT_ROOT)

from src import registry, synth_v6  # noqa: E402
from src.normal_crops import build_normal  # noqa: E402
from src.nwd import nwd_setting  # noqa: E402
from src.train_detector import (  # noqa: E402
    best_epoch_metrics, check_training, copy_weight, rel, sha256_short, train_detector, write_condition_report,
)

_spec = importlib.util.spec_from_file_location("train_v5", PROJECT_ROOT / "scripts" / "11_train_v5.py")
v5 = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(v5)

DATASET_VERSION = "kimchi_v6"
COUNTS = {"train": 659, "val": 104}
# KIMCHI_DATA=v7 이면 라벨을 보정한 kimchi_v7 로 학습한다 (사진 · 분할은 v6 와 같아 manifest 도 v6 것을 쓴다)
VER = os.environ.get("KIMCHI_DATA", "v6")
YOLO_DIR = PROJECT_ROOT / "data" / f"yolo_{VER}"
DATA_YAML = PROJECT_ROOT / "configs" / f"dataset_{VER}.yaml"
MAN = PROJECT_ROOT / "manifests"
REPORT_DIR = PROJECT_ROOT / "reports" / "06_browning"
# v5 의 데이터 변경 도구(make_synth2 · r4_data_yaml)가 v6 Train 을 원천으로 쓰게 한다. 생성물은 data/yolo_v6_aug (Git 제외)
v5.paths = SimpleNamespace(yolo_dir=YOLO_DIR, dataset_yaml=DATA_YAML, manifest_dir=MAN)
v5.R4_DIR = PROJECT_ROOT / "data" / f"yolo_{VER}_aug"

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

# ── 2026-12-15 추가 (사람별 번호 구간) ──
# 합성 2배: B + 합성이 가장 유력(v5 exp057: 갈변 0.094 → 0.226, 전체도 상승)해서 합성 양을 늘리면 더 오르는지 본다.
#   합성 사진은 data/yolo_v6_aug_x2 에 따로 만든다 (150장짜리 data/yolo_v6_aug 와 섞이지 않게). 같은 seed 라 앞 150장은 150장짜리와 같다.
RUNS["exp120"] = {
    "change": {**v5._B, "seed": 123}, "data": {"synth2": True, "synth2_images": 300}, "run_name": "exp120_v6_cp2x2_seed123",
    "title": "kimchi_v6 exp120 (B + 변형 반점 합성 2배)", "compare": "exp072_v6_cp2_seed123 (합성 150장, 같은 seed) · exp066 (v6 B)",
    "note": "B + 변형 반점 합성, 합성 사진 300장 × 3개 (exp072 의 2배). seed 123."}
# P2만: P2 와 합성 중 어느 쪽이 갈변을 올리는지 구분 (v5 등록표 exp051~055 도 실제로는 돌리지 않았다)
RUNS["exp140"] = {
    "change": {**v5._P2, "seed": 123}, "data": None, "run_name": "exp140_v6_p2_seed123",
    "title": "kimchi_v6 exp140 (P2 검출층만)", "compare": "exp066_v6_s_imgsz2240_aug_seed123 (v6 B) · exp069_v6_p2_cp2_seed123 (P2 + 합성)",
    "note": "P2 검출층만 (합성 없음). seed 123."}
# 서비스 모델에서 이어 학습: exp050 의 다른 Class 실력을 지키면서 갈변만 더 배우는지. Val 104장은 v5 · v6 가 같아 exp050 이 Val 을 본 적 없다.
FT_FROM = PROJECT_ROOT / "models" / "improved" / "exp050_v5_s_imgsz2240_aug_seed2.pt"
for _key, _seed, _sfx in [("exp180", 123, "_seed123"), ("exp181", 7, "_seed7")]:
    RUNS[_key] = {
        "change": {**v5._B, "model_name": str(FT_FROM), "epochs": 20, "lr0": 0.0002, "warmup_epochs": 0, "seed": _seed},
        "data": {"synth2": True}, "run_name": f"{_key}_v6_ft050_cp2{_sfx}", "finetune": True,
        "title": f"kimchi_v6 {_key} (exp050 에서 이어 학습 + 변형 반점 합성)", "compare": "exp050_v5_s_imgsz2240_aug_seed2 (시작 모델, 서비스 모델)",
        "note": f"서비스 모델 exp050 Weight 에서 시작해 v6 Train + 변형 반점 합성으로 20 epoch 이어 학습 (lr0 0.0002 = 기본의 1/5, warmup 없음). seed {_seed}."}
# 합성 끄고 마무리: B + 합성으로 갈변을 배운 모델을 실제 사진(v6 Train, 합성 없음)으로 10 epoch 더 학습한다.
#   B + 합성은 잎/종이가 0.882 → 0.828 로 떨어지며, 원인은 큰 잎의 놓침 · 위치 어긋남이다 (leaf_drop_diagnosis.md).
#   끝에서 실제 사진만 보여 주면 큰 잎 박스를 다시 다듬고 갈변은 유지하는지 본다 (YOLO 가 마지막 epoch 에 mosaic 을 끄는 것과 같은 생각).
for _key, _src, _seed, _sfx in [("exp100", "exp072_v6_cp2_seed123", 123, "_seed123"), ("exp101", "exp073_v6_cp2_seed7", 7, "_seed7"),
                                ("exp102", "exp074_v6_cp2", 42, ""), ("exp103", "exp075_v6_cp2_seed1", 1, "_seed1"),
                                ("exp104", "exp076_v6_cp2_seed2", 2, "_seed2")]:
    RUNS[_key] = {
        "change": {**v5._B, "model_name": str(PROJECT_ROOT / "models" / "history" / "kimchi_v6" / f"{_src}.pt"),
                   "epochs": 10, "lr0": 0.0002, "warmup_epochs": 0, "seed": _seed},
        "data": None, "run_name": f"{_key}_v6_cp2_ftreal{_sfx}", "finetune": True,
        "title": f"kimchi_v6 {_key} (B + 합성 → 실제 사진 10 epoch 마무리)", "compare": f"{_src} (시작 모델, 같은 seed) · 같은 seed 의 v6 B",
        "note": f"{_src} Weight 에서 시작해 v6 Train 실제 사진만(합성 없음)으로 10 epoch 이어 학습 (lr0 0.0002, warmup 없음). seed {_seed}."}
# 합성 조금 남기고 마무리: exp100~104 는 잎/종이를 0.828 → 0.863 으로 되찾았지만 갈변 Recall 이 0.52 → 0.37 로 줄었다.
#   마무리 10 epoch 에 시작 모델이 본 합성 사진 150장 중 앞 50장(1/3)만 남겨 갈변 Recall 을 지키는지 본다.
for _key, _src, _seed, _sfx in [("exp105", "exp072_v6_cp2_seed123", 123, "_seed123"), ("exp106", "exp073_v6_cp2_seed7", 7, "_seed7"),
                                ("exp107", "exp074_v6_cp2", 42, ""), ("exp108", "exp075_v6_cp2_seed1", 1, "_seed1"),
                                ("exp109", "exp076_v6_cp2_seed2", 2, "_seed2")]:
    RUNS[_key] = {
        "change": {**v5._B, "model_name": str(PROJECT_ROOT / "models" / "history" / "kimchi_v6" / f"{_src}.pt"),
                   "epochs": 10, "lr0": 0.0002, "warmup_epochs": 0, "seed": _seed},
        "data": {"synth2": True, "synth2_keep": 50}, "run_name": f"{_key}_v6_cp2_ftsyn50{_sfx}", "finetune": True,
        "title": f"kimchi_v6 {_key} (B + 합성 → 실제 사진 + 합성 50장 10 epoch 마무리)",
        "compare": f"{_src} (시작 모델) · exp{int(_key[3:]) - 5:03d} (합성 없이 마무리, 같은 seed)",
        "note": f"{_src} Weight 에서 시작해 v6 Train 실제 사진 + 변형 반점 합성 50장(150장 중 앞 50장)으로 10 epoch 이어 학습 "
                f"(lr0 0.0002, warmup 없음). seed {_seed}."}

# 박스 위치 손실 올리기: 잎/종이 하락의 원인은 큰 잎 놓침 · 위치 어긋남이다 (leaf_drop_diagnosis.md).
#   exp105~109 와 같은 조건에서 box 손실 비중만 7.5 → 10 으로 올려 박스 위치를 더 정확히 맞추게 한다.
for _key, _src, _seed, _sfx in [("exp110", "exp072_v6_cp2_seed123", 123, "_seed123"), ("exp111", "exp073_v6_cp2_seed7", 7, "_seed7"),
                                ("exp112", "exp074_v6_cp2", 42, ""), ("exp113", "exp075_v6_cp2_seed1", 1, "_seed1"),
                                ("exp114", "exp076_v6_cp2_seed2", 2, "_seed2")]:
    RUNS[_key] = {
        "change": {**v5._B, "model_name": str(PROJECT_ROOT / "models" / "history" / "kimchi_v6" / f"{_src}.pt"),
                   "epochs": 10, "lr0": 0.0002, "warmup_epochs": 0, "box": 10.0, "seed": _seed},
        "data": {"synth2": True, "synth2_keep": 50}, "run_name": f"{_key}_v6_cp2_ftsyn50_box10{_sfx}", "finetune": True,
        "title": f"kimchi_v6 {_key} (합성 50장 마무리 + box 손실 10)",
        "compare": f"exp{int(_key[3:]) - 5:03d} (box 7.5, 같은 seed · 같은 시작 모델 {_src})",
        "note": f"{_src} Weight 에서 시작해 v6 Train 실제 사진 + 변형 반점 합성 50장으로 10 epoch 이어 학습, box 손실 7.5 → 10 "
                f"(lr0 0.0002, warmup 없음). seed {_seed}."}

# 갈변 클래스 가중치 올리기: exp105~109 와 같은 조건에서 갈변(Class 5)의 분류 손실만 3배로 둔다 (나머지 Class 는 1).
#   갈변을 놓쳤을 때 벌점을 키워 갈변 Recall(0.475)을 올리는지 본다. Ultralytics cls_pw 는 개수 역수라 갈변보다 적은
#   파/고추(165개)가 더 커지므로 쓰지 않고, 갈변만 직접 정한다 (browning_w).
for _key, _src, _seed, _sfx in [("exp115", "exp072_v6_cp2_seed123", 123, "_seed123"), ("exp116", "exp073_v6_cp2_seed7", 7, "_seed7"),
                                ("exp117", "exp074_v6_cp2", 42, ""), ("exp118", "exp075_v6_cp2_seed1", 1, "_seed1"),
                                ("exp119", "exp076_v6_cp2_seed2", 2, "_seed2")]:
    RUNS[_key] = {
        "change": {**v5._B, "model_name": str(PROJECT_ROOT / "models" / "history" / "kimchi_v6" / f"{_src}.pt"),
                   "epochs": 10, "lr0": 0.0002, "warmup_epochs": 0, "seed": _seed},
        "data": {"synth2": True, "synth2_keep": 50}, "browning_w": 3.0, "run_name": f"{_key}_v6_cp2_ftsyn50_bw3{_sfx}",
        "finetune": True, "title": f"kimchi_v6 {_key} (합성 50장 마무리 + 갈변 가중치 3)",
        "compare": f"exp{int(_key[3:]) - 10:03d} (갈변 가중치 1, 같은 seed · 같은 시작 모델 {_src})",
        "note": f"{_src} Weight 에서 시작해 v6 Train 실제 사진 + 변형 반점 합성 50장으로 10 epoch 이어 학습, 갈변(Class 5) 분류 손실 가중치 3 "
                f"(나머지 1, lr0 0.0002, warmup 없음). seed {_seed}."}
BROWNING = 5


@contextmanager
def class_weight_setting(spec):
    """browning_w 가 있으면 이 실행 동안만 갈변(Class 5) 분류 손실 가중치를 바꾼다 (나머지 Class 는 1)."""
    w = spec.get("browning_w")
    if not w:
        yield
        return
    import torch
    from ultralytics.models.yolo.detect import train as det_train

    def set_browning_weight(self):
        weights = torch.ones(self.data["nc"])
        weights[BROWNING] = w
        det_train.unwrap_model(self.model).class_weights = weights.to(self.device)
        det_train.LOGGER.info(f"Class weights (갈변 {w}): {weights.numpy().round(2)}")

    old = det_train.DetectionTrainer.set_class_weights
    det_train.DetectionTrainer.set_class_weights = set_browning_weight
    try:
        yield
    finally:
        det_train.DetectionTrainer.set_class_weights = old


def keep_synth(files, spec):
    """학습 목록에서 변형 반점 합성 사진을 앞 N장(파일 이름 순)만 남긴다. 실제 사진은 그대로."""
    n = (spec["data"] or {}).get("synth2_keep")
    if not n:
        return files
    is_synth = lambda f: "/synth2/" in f or "/synth3/" in f  # noqa: E731  (synth3 = 이물까지 붙인 사진)
    real = [f for f in files if not is_synth(f)]
    synth = sorted(f for f in files if is_synth(f))
    print(f" 합성 사진 {len(synth)}장 중 앞 {n}장만 남김 → 학습 목록 {len(real) + min(n, len(synth))}줄")
    return real + synth[:n]

# 잎/종이 하락 진단(reports/06_browning/leaf_drop_diagnosis.md 4장)의 다음 제안: 합성은 유지하면서 잎 박스 학습량을 지킨다.
# 합성 절반: 합성 양별(75 · 150 · 300장, seed 123: exp182 · exp072 · exp120) 갈변 · 잎/종이 변화를 본다.
RUNS["exp182"] = {
    "change": {**v5._B, "seed": 123}, "data": {"synth2": True, "synth2_images": 75}, "run_name": "exp182_v6_cp2half_seed123",
    "title": "kimchi_v6 exp182 (B + 변형 반점 합성 절반)", "compare": "exp072_v6_cp2_seed123 (합성 150장, 같은 seed) · exp120 (합성 300장) · exp066 (v6 B)",
    "note": "B + 변형 반점 합성, 합성 사진 75장 × 3개 (exp072 의 절반). seed 123."}
# 합성 75장 seed 7 · 42: exp182(seed 123) 학습 중 Val mAP50-95 0.768 이 exp072(150장, 0.764) 이상이라 3-seed 평균을 낸다 (짝: exp073 · exp074).
for _key, _seed, _sfx, _pair in [("exp184", 7, "_seed7", "exp073_v6_cp2_seed7"), ("exp185", 42, "", "exp074_v6_cp2")]:
    RUNS[_key] = {
        "change": {**v5._B, "seed": _seed}, "data": {"synth2": True, "synth2_images": 75}, "run_name": f"{_key}_v6_cp2half{_sfx}",
        "title": f"kimchi_v6 {_key} (B + 변형 반점 합성 절반)", "compare": f"{_pair} (합성 150장, 같은 seed) · exp182 (합성 75장, seed 123)",
        "note": f"B + 변형 반점 합성, 합성 사진 75장 × 3개 (기본의 절반). seed {_seed}."}
# 80 epoch seed 123 · 7: exp183(seed 42) Val 전체 0.782 · 갈변 0.303 (exp074 50 epoch 0.776 · 0.304). 3-seed 평균을 낸다.
for _key, _seed, _sfx, _pair in [("exp188", 123, "_seed123", "exp072_v6_cp2_seed123"), ("exp189", 7, "_seed7", "exp073_v6_cp2_seed7")]:
    RUNS[_key] = {
        "change": {**v5._B, "epochs": 80, "seed": _seed}, "data": {"synth2": True}, "run_name": f"{_key}_v6_cp2_ep80{_sfx}",
        "title": f"kimchi_v6 {_key} (B + 변형 반점 합성, 80 epoch)", "compare": f"{_pair} (50 epoch, 같은 seed) · exp183 (80 epoch, seed 42)",
        "note": f"B + 변형 반점 합성, 80 epoch (기본 50). seed {_seed}."}
# imgsz 2880: 갈변은 작은 반점이라 해상도가 가장 직접적인 변수. v5 에서 imgsz 1280 → 1920 → 2240 이 0.680 → 0.724 → 0.726,
#   n 모델 1920 → 2560 이 0.684 → 0.722 였다. 메모리 때문에 batch 1 (nbs 64 로 기울기 누적은 같음).
for _key, _seed, _sfx, _pair in [("exp186", 42, "", "exp074_v6_cp2"), ("exp187", 123, "_seed123", "exp072_v6_cp2_seed123")]:
    RUNS[_key] = {
        "change": {**v5._B, "imgsz": 2880, "batch": 1, "seed": _seed}, "data": {"synth2": True},
        "run_name": f"{_key}_v6_cp2_imgsz2880{_sfx}",
        "title": f"kimchi_v6 {_key} (B + 변형 반점 합성, imgsz 2880)", "compare": f"{_pair} (imgsz 2240, 같은 seed)",
        "note": f"B + 변형 반점 합성, imgsz 2880 · batch 1. seed {_seed}."}
# 80 epoch: exp074(seed 42)는 50 epoch 마지막에서 Val mAP50-95 가 가장 높았다 (아직 오르는 중).
RUNS["exp183"] = {
    "change": {**v5._B, "epochs": 80, "seed": 42}, "data": {"synth2": True}, "run_name": "exp183_v6_cp2_ep80",
    "title": "kimchi_v6 exp183 (B + 변형 반점 합성, 80 epoch)", "compare": "exp074_v6_cp2 (50 epoch, 같은 seed) · exp068 (v6 B)",
    "note": "B + 변형 반점 합성, 80 epoch (기본 50). seed 42."}

# 작은 반점용 두 실험: 강동연 exp105 ~ 107 (실제 사진 + 합성 50장 마무리) 에서 한 가지씩만 바꾼다. 같은 시작 모델 · 같은 seed 끼리 비교.
for _j, (_src, _seed, _sfx) in enumerate([("exp072_v6_cp2_seed123", 123, "_seed123"), ("exp073_v6_cp2_seed7", 7, "_seed7"), ("exp074_v6_cp2", 42, "")]):
    _base = {"change": {**v5._B, "model_name": str(PROJECT_ROOT / "models" / "history" / "kimchi_v6" / f"{_src}.pt"),
                        "epochs": 10, "lr0": 0.0002, "warmup_epochs": 0, "seed": _seed},
             "finetune": True, "compare": f"exp{105 + _j} (같은 seed · 같은 시작 모델 {_src})"}
    RUNS[f"exp{190 + _j}"] = {
        **_base, "data": {"synth2": True, "synth2_keep": 50}, "nwd": True, "run_name": f"exp{190 + _j}_v6_cp2_ftsyn50_nwd{_sfx}",
        "title": f"kimchi_v6 exp{190 + _j} (합성 50장 마무리 + 작은 박스 NWD)",
        "note": f"exp{105 + _j} 조건에서 정답 박스 한 변 32px 미만이면 정답 배정과 박스 손실에 NWD 를 CIoU 와 반반 섞음 (src/nwd.py). seed {_seed}."}
    RUNS[f"exp{193 + _j}"] = {
        **_base, "data": {"synth2": True, "synth2_keep": 50}, "normal": True, "run_name": f"exp{193 + _j}_v6_cp2_ftsyn50_normal{_sfx}",
        "title": f"kimchi_v6 exp{193 + _j} (합성 50장 마무리 + 정상 사진)",
        "note": f"exp{105 + _j} 조건에 정상 사진(Train 의 이물 없는 배추 조각 6개를 이은 사진, 빈 라벨)을 추가 (src/normal_crops.py). seed {_seed}."}

# ── 2026-12-16 추가: 합성 사진 보완 ──
# exp072~076 의 합성 사진 150장 중 39장은 배추가 없는 G17 사진이라 반점이 하나도 안 붙었다 (반점 450개 계획 → 333개).
#   ① G17 을 빼고 150장 모두에 반점 3개씩 붙인다.
#   ② 같은 150장에 G17 이물을 오려 배추 위에 2개씩(잎/종이 1 + 다른 Class 1) 붙인다 (src/synth_v6.py). 학습 사진 수는 exp072~076 과 같다(809장).
NO_CABBAGE_GROUP = "G17"
for _key, _seed, _sfx, _pair in [("exp200", 123, "_seed123", "exp072_v6_cp2_seed123"), ("exp201", 7, "_seed7", "exp073_v6_cp2_seed7"),
                                 ("exp202", 42, "", "exp074_v6_cp2")]:
    RUNS[_key] = {
        "change": {**v5._B, "seed": _seed}, "data": {"synth2": True, "objects": True}, "run_name": f"{_key}_v6_cp3{_sfx}",
        "title": f"kimchi_v6 {_key} (B + 변형 반점 합성 보완 + 이물 배추 위 합성)", "compare": f"{_pair} (기존 합성) · 같은 seed 의 v6 B",
        "note": f"반점을 배추 없는 {NO_CABBAGE_GROUP} 사진에는 붙이지 않고, {NO_CABBAGE_GROUP} 이물을 오려 같은 합성 사진의 배추 위에 붙임. seed {_seed}."}


# ── 2026-12-17 추가: exp200~202 마무리 ──
# exp072~076 은 마무리 3가지(exp100~114)를 거쳐 가중치 평균(soup3)까지 했지만 exp200~202 는 아직이라 같은 세 조건으로 마무리한다.
#   합성 50장은 시작 모델이 본 이물 합성 사진(synth3) 150장 중 앞 50장이다.
_CP3 = [("exp200_v6_cp3_seed123", 123, "_seed123"), ("exp201_v6_cp3_seed7", 7, "_seed7"), ("exp202_v6_cp3", 42, "")]
for _n, (_tag, _keep, _box, _what) in enumerate([("ftreal", None, None, "실제 사진만"), ("ftsyn50", 50, None, "실제 사진 + 합성 50장"),
                                                 ("ftsyn50_box10", 50, 10.0, "실제 사진 + 합성 50장, box 손실 10")]):
    for _j, (_src, _seed, _sfx) in enumerate(_CP3):
        _key = f"exp{203 + 3 * _n + _j}"
        RUNS[_key] = {
            "change": {**v5._B, "model_name": str(PROJECT_ROOT / "models" / "history" / "kimchi_v6" / f"{_src}.pt"),
                       "epochs": 10, "lr0": 0.0002, "warmup_epochs": 0, "seed": _seed, **({"box": _box} if _box else {})},
            "data": {"synth2": True, "objects": True, "synth2_keep": _keep} if _keep else None,
            "run_name": f"{_key}_v6_cp3_{_tag}{_sfx}", "finetune": True,
            "title": f"kimchi_v6 {_key} (exp200 계열 → {_what} 10 epoch 마무리)", "compare": f"{_src} (시작 모델, 같은 seed)",
            "note": f"{_src} Weight 에서 시작해 v6 Train {_what}으로 10 epoch 이어 학습 (lr0 0.0002, warmup 없음). seed {_seed}."}

# 합성 양 늘리기: 팀 기록(75 · 150 · 300장)에서는 양에 따른 차이가 seed 흔들림 안이었다. 훨씬 많이(3000장 = 반점 9000개) 넣으면 갈변이
#   오르는지, 같은 시작 모델의 exp203(합성 없음) · exp206(합성 50장)과 비교한다. 반점은 배추 없는 사진(G17)에 붙이지 않는다.
RUNS["exp212"] = {
    "change": {**v5._B, "model_name": str(PROJECT_ROOT / "models" / "history" / "kimchi_v6" / "exp200_v6_cp3_seed123.pt"),
               "epochs": 10, "lr0": 0.0002, "warmup_epochs": 0, "seed": 123},
    "data": {"synth2": True, "synth2_images": 3000, "exclude_no_cabbage": True}, "run_name": "exp212_v6_cp3_ftsyn3000_seed123",
    "finetune": True, "title": "kimchi_v6 exp212 (exp200 → 실제 사진 + 변형 반점 합성 3000장 10 epoch 마무리)",
    "compare": "exp203 (합성 없이 마무리) · exp206 (합성 50장) — 같은 시작 모델 exp200_v6_cp3_seed123",
    "note": "exp200_v6_cp3_seed123 Weight 에서 시작해 v6 Train 실제 사진 659장 + 변형 반점 합성 3000장(반점 3개씩, 배추 없는 G17 제외)으로 "
            "10 epoch 이어 학습 (lr0 0.0002, warmup 없음). seed 123."}

# 합성 많이: 30000장을 미리 만들면 이 PC 에서 9시간 넘게(사진 읽기 · 저장) 걸려서, 학습 중 사진을 불러올 때마다 그 자리에서 붙인다
#   (src/online_synth.py). 학습 목록 = 실제 사진 659장 × 45번 + 정상 김치 사진 약 10%. 배추가 있고 갈변이 없는 사진은 90% 확률로
#   반점 3개 + G17 이물 2개(잎/종이 1 + 플라스틱·가지·벌레 중 1)를 붙인다 → epoch 마다 약 1.8만 장, 10 epoch 동안 서로 다른 합성 약 18만 장.
#   나머지(갈변이 있는 사진 · G17 · 정상 사진 · 10%)는 실제 그대로라 다른 Class 의 실제 사진 비율도 지킨다.
RUNS["exp213"] = {**RUNS["exp212"], "data": {"online": {"prob": 0.9, "spots": 3, "objects": True}, "real_repeat": 45, "normal_count": 3300},
                  "run_name": "exp213_v6_cp3_ftonline_seed123",
                  "title": "kimchi_v6 exp213 (exp200 → 학습 중 즉석 합성 + 정상 김치 사진, 10 epoch 마무리)",
                  "compare": "exp203 (합성 없음) · exp206 (합성 50장) · exp212 (미리 만든 합성 3000장) · exp214 (정상 사진만) — 같은 시작 모델 exp200_v6_cp3_seed123",
                  "note": "exp200_v6_cp3_seed123 Weight 에서 시작해 v6 Train 실제 사진 659장 × 45번 + 정상 김치 사진 3300줄로 10 epoch 이어 학습 "
                          "(lr0 0.0002, warmup 없음). 배추가 있고 갈변이 없는 사진은 불러올 때마다 90% 확률로 반점 3개 + G17 이물 2개를 즉석 합성. seed 123."}
# 정상 김치 사진: Train 659장은 모두 이물이 있는 사진이라 깨끗한 배추만 있는 사진(배경 사진)이 없다. 이물 박스를 같은 사진의
#   깨끗한 배추 조각으로 덮은 원본 크기 사진을 학습 목록의 약 10%(Ultralytics 권장 배경 비율 0~10%) 넣어 오검출이 주는지 본다.
NORMAL_DIR = PROJECT_ROOT / "data" / "yolo_v6_normal"
NORMAL_VARIANTS = 4
RUNS["exp214"] = {
    "change": {**v5._B, "model_name": str(PROJECT_ROOT / "models" / "history" / "kimchi_v6" / "exp200_v6_cp3_seed123.pt"),
               "epochs": 10, "lr0": 0.0002, "warmup_epochs": 0, "seed": 123},
    "data": {"normal_count": 73}, "run_name": "exp214_v6_cp3_ftnormal_seed123", "finetune": True,
    "title": "kimchi_v6 exp214 (exp200 → 실제 사진 + 정상 김치 사진 10% 10 epoch 마무리)",
    "compare": "exp203 (실제 사진만, 같은 시작 모델 exp200_v6_cp3_seed123 · 같은 seed)",
    "note": "exp200_v6_cp3_seed123 Weight 에서 시작해 v6 Train 실제 사진 659장 + 정상 김치 사진 73장(이물을 같은 사진의 깨끗한 배추로 덮음, "
            "빈 라벨)으로 10 epoch 이어 학습 (lr0 0.0002, warmup 없음). seed 123."}


def no_cabbage_stems():
    man = pd.read_csv(MAN / "train_v6.csv", encoding="utf-8-sig")
    return frozenset(Path(n).stem for n in man.loc[man["capture_group"] == NO_CABBAGE_GROUP, "이미지 파일명"])


def make_normal():
    """정상 김치 사진 (배추가 있는 Train 사진마다 NORMAL_VARIANTS 장, 빈 라벨). 이미 있으면 그대로"""
    man = pd.read_csv(MAN / "train_v6.csv", encoding="utf-8-sig")
    stems = frozenset(Path(n).stem for n in man.loc[man["capture_group"] != NO_CABBAGE_GROUP, "이미지 파일명"])
    return synth_v6.erase_objects(YOLO_DIR, stems, NORMAL_DIR, NORMAL_VARIANTS)


def make_data_yaml(run_name, data):
    """v5.r4_data_yaml 에 이물 합성을 더한다: 학습 목록의 반점 합성 사진을 이물까지 붙인 사진으로 바꾼다."""
    out = v5.r4_data_yaml(run_name, data)
    if data.get("objects"):
        base = v5.make_synth2()
        made = synth_v6.paste_objects(YOLO_DIR, no_cabbage_stems(), base, v5.R4_DIR / "synth3",
                                      workers=v5.SYNTH2_WORKERS if len(base) > 1000 else 1)   # 많을 때만 여러 프로세스
        drop = {str(p.resolve()) for p in base}
        lst = v5.R4_DIR / f"train_{run_name}.txt"
        files = [f for f in lst.read_text(encoding="utf-8").splitlines() if f and f not in drop]
        files += [str(p.resolve()) for p in made]
        lst.write_text("\n".join(files) + "\n", encoding="utf-8")
        print(f" 이물 합성 사진으로 교체 → 학습 목록 {len(files)}줄")
    if data.get("real_repeat", 1) > 1:
        lst = v5.R4_DIR / f"train_{run_name}.txt"
        files = lst.read_text(encoding="utf-8").splitlines()
        real = [f for f in files if f and "/synth" not in f]
        files += real * (data["real_repeat"] - 1)
        lst.write_text("\n".join(files) + "\n", encoding="utf-8")
        print(f" 실제 사진 {len(real)}장 × {data['real_repeat']}번 → 학습 목록 {len(files)}줄")
    if data.get("normal_count"):
        import random
        pool, n = [str(p.resolve()) for p in make_normal()], data["normal_count"]
        pick = random.Random(0).sample(pool, n) if n <= len(pool) else pool * (n // len(pool)) + random.Random(0).sample(pool, n % len(pool))
        lst = v5.R4_DIR / f"train_{run_name}.txt"
        files = lst.read_text(encoding="utf-8").splitlines() + pick
        lst.write_text("\n".join(f for f in files if f) + "\n", encoding="utf-8")
        print(f" 정상 김치 사진 {len(pool)}장 중 {n}줄 추가 → 학습 목록 {len([f for f in files if f])}줄")
    return out


@contextmanager
def synth_setting(spec):
    """합성 조건이 기본(150장 · 제외 없음)과 다르면 생성 폴더와 조건을 이 실행 동안만 바꾼다."""
    if (spec["data"] or {}).get("objects") and not (spec["data"] or {}).get("synth2_images"):
        old = (v5.R4_DIR, v5.SYNTH2_EXCLUDE)
        v5.R4_DIR, v5.SYNTH2_EXCLUDE = PROJECT_ROOT / "data" / f"yolo_{VER}_aug_obj", no_cabbage_stems()  # v6 는 예전과 같은 폴더
        try:
            yield
        finally:
            v5.R4_DIR, v5.SYNTH2_EXCLUDE = old
        return
    n = (spec["data"] or {}).get("synth2_images")
    if not n or n == v5.SYNTH2_IMAGES:
        yield
        return
    old = (v5.R4_DIR, v5.SYNTH2_IMAGES, v5.SYNTH2_EXCLUDE)
    nog17 = (spec["data"] or {}).get("exclude_no_cabbage") or (spec["data"] or {}).get("objects")
    tag = f"x{n // old[1]}" if n % old[1] == 0 else f"n{n}"  # 300장 → yolo_v6_aug_x2 (exp120 그대로), 75장 → yolo_v6_aug_n75
    v5.R4_DIR, v5.SYNTH2_IMAGES = PROJECT_ROOT / "data" / f"yolo_v6_aug_{tag}{'_nog17' if nog17 else ''}", n
    if nog17:
        v5.SYNTH2_EXCLUDE = no_cabbage_stems()
    try:
        yield
    finally:
        v5.R4_DIR, v5.SYNTH2_IMAGES, v5.SYNTH2_EXCLUDE = old


# kimchi_v7 · v8 (갈변 라벨 보정) 재학습: v6 의 exp072 ~ 074 → exp105 ~ 107 과 같은 조건, 라벨만 다르다. KIMCHI_DATA=v7 · v8 로 실행한다.
#   v8 = v7 + v7 모델이 찾은 후보 중 사람이 맞다고 한 곳 (manifests/label_changes_v8.csv). 번호 exp240 ~ 248 은 임시.
for _v, _n in (("v7", 230), ("v8", 240)):
    for _j, (_seed, _sfx) in enumerate([(42, "_seed42"), (123, "_seed123"), (7, "_seed7")]):
        _src = f"exp{_n + _j}_{_v}_cp2{_sfx}"
        RUNS[f"exp{_n + _j}"] = {
            "change": {**v5._B, "seed": _seed}, "data": {"synth2": True}, "run_name": _src,
            "title": f"kimchi_{_v} exp{_n + _j} (B + 변형 반점 합성)", "compare": f"exp{(74, 72, 73)[_j]:03d} (v6 라벨) · exp{230 + _j} (v7 라벨), 같은 조건 · 같은 seed",
            "note": f"라벨만 kimchi_{_v} 로 바꿈 (manifests/label_changes_{_v}.csv). 합성 원천도 {_v} Train 갈변. seed {_seed}."}
        RUNS[f"exp{_n + 3 + _j}"] = {
            "change": {**v5._B, "model_name": str(PROJECT_ROOT / "models" / "history" / f"kimchi_{_v}" / f"{_src}.pt"),
                       "epochs": 10, "lr0": 0.0002, "warmup_epochs": 0, "seed": _seed},
            "data": {"synth2": True, "synth2_keep": 50}, "run_name": f"exp{_n + 3 + _j}_{_v}_cp2_ftsyn50{_sfx}", "finetune": True,
            "title": f"kimchi_{_v} exp{_n + 3 + _j} (실제 사진 + 합성 50장 10 epoch 마무리)", "compare": f"{_src} (시작 모델) · exp{(107, 105, 106)[_j]} (v6 라벨) · exp{233 + _j} (v7 라벨), 같은 seed",
            "note": f"{_src} 에서 시작해 {_v} Train 실제 사진 + 합성 50장으로 10 epoch 이어 학습 (lr0 0.0002). seed {_seed}."}


# kimchi_v8 + cp3 (김석범 exp200~202 방법: 반점 합성 보완 + 이물 배추 위 합성). KIMCHI_DATA=v8 로 실행. 번호 exp250 ~ 258 은 임시.
#   exp250~252 기본 → exp253~255 마무리(실제 + 합성 50장 10ep) · 갈변 전담은 33번 exp256~258.
for _j, (_seed, _sfx) in enumerate([(42, "_seed42"), (123, "_seed123"), (7, "_seed7")]):
    _src = f"exp{250 + _j}_v8_cp3{_sfx}"
    RUNS[f"exp{250 + _j}"] = {
        "change": {**v5._B, "seed": _seed}, "data": {"synth2": True, "objects": True}, "run_name": _src,
        "title": f"kimchi_v8 exp{250 + _j} (B + 반점 합성 보완 + 이물 배추 위 합성)", "compare": f"exp{240 + _j} (v8 cp2) · exp{(202, 200, 201)[_j]} (v6 cp3), 같은 seed",
        "note": f"exp200~202 와 같은 합성 방법, 라벨만 kimchi_v8. seed {_seed}."}
    RUNS[f"exp{253 + _j}"] = {
        "change": {**v5._B, "model_name": str(PROJECT_ROOT / "models" / "history" / "kimchi_v8" / f"{_src}.pt"),
                   "epochs": 10, "lr0": 0.0002, "warmup_epochs": 0, "seed": _seed},
        "data": {"synth2": True, "synth2_keep": 50}, "run_name": f"exp{253 + _j}_v8_cp3_ftsyn50{_sfx}", "finetune": True,
        "title": f"kimchi_v8 exp{253 + _j} (cp3 에서 실제 사진 + 합성 50장 10 epoch 마무리)", "compare": f"{_src} (시작 모델) · exp{243 + _j} (v8 cp2 마무리), 같은 seed",
        "note": f"{_src} 에서 시작해 v8 Train 실제 사진 + 합성 50장으로 10 epoch 이어 학습 (lr0 0.0002). seed {_seed}."}

# 주말 실험 (번호 임시): kimchi_v8 B + 변형 반점 합성 80 epoch (exp263~265) → 실제 + 합성 50장 10ep 마무리 (exp266~268).
#   v6 에서 80 epoch(exp183 · 188 · 189)은 50 epoch 보다 조금 나았다. 갈변 전담은 33번 exp269~271.
for _j, (_seed, _sfx) in enumerate([(42, "_seed42"), (123, "_seed123"), (7, "_seed7")]):
    _src = f"exp{263 + _j}_v8_cp2_ep80{_sfx}"
    RUNS[f"exp{263 + _j}"] = {
        "change": {**v5._B, "epochs": 80, "seed": _seed}, "data": {"synth2": True}, "run_name": _src,
        "title": f"kimchi_v8 exp{263 + _j} (B + 변형 반점 합성, 80 epoch)", "compare": f"exp{240 + _j} (같은 조건 50 epoch), 같은 seed",
        "note": f"exp{240 + _j} 와 같고 epoch 만 50 → 80. seed {_seed}."}
    RUNS[f"exp{266 + _j}"] = {
        "change": {**v5._B, "model_name": str(PROJECT_ROOT / "models" / "history" / "kimchi_v8" / f"{_src}.pt"),
                   "epochs": 10, "lr0": 0.0002, "warmup_epochs": 0, "seed": _seed},
        "data": {"synth2": True, "synth2_keep": 50}, "run_name": f"exp{266 + _j}_v8_cp2_ep80_ftsyn50{_sfx}", "finetune": True,
        "title": f"kimchi_v8 exp{266 + _j} (80 epoch 모델에서 실제 사진 + 합성 50장 10 epoch 마무리)", "compare": f"{_src} (시작 모델) · exp{243 + _j}, 같은 seed",
        "note": f"{_src} 에서 시작해 v8 Train 실제 사진 + 합성 50장으로 10 epoch 이어 학습 (lr0 0.0002). seed {_seed}."}

# kimchi_v81 (임시 초안, scripts/44): v8 + Train 갈변 후보 121곳(Claude 1차 판정). exp263~268 과 같은 조건, Train 라벨만 다르다.
#   KIMCHI_DATA=v81 로 실행, 채점은 v8 Val. 번호 exp275~283 임시. 갈변 전담은 33번 exp281~283.
for _j, (_seed, _sfx) in enumerate([(42, "_seed42"), (123, "_seed123"), (7, "_seed7")]):
    _src = f"exp{275 + _j}_v81_cp2_ep80{_sfx}"
    RUNS[f"exp{275 + _j}"] = {
        "change": {**v5._B, "epochs": 80, "seed": _seed}, "data": {"synth2": True}, "run_name": _src,
        "title": f"kimchi_v81 exp{275 + _j} (B + 변형 반점 합성, 80 epoch, Train 갈변 후보 추가 초안)", "compare": f"exp{263 + _j} (kimchi_v8 같은 조건), 같은 seed",
        "note": f"exp{263 + _j} 와 같고 Train 라벨만 v81 (갈변 +121). seed {_seed}."}
    RUNS[f"exp{278 + _j}"] = {
        "change": {**v5._B, "model_name": str(PROJECT_ROOT / "models" / "history" / "kimchi_v81" / f"{_src}.pt"),
                   "epochs": 10, "lr0": 0.0002, "warmup_epochs": 0, "seed": _seed},
        "data": {"synth2": True, "synth2_keep": 50}, "run_name": f"exp{278 + _j}_v81_cp2_ep80_ftsyn50{_sfx}", "finetune": True,
        "title": f"kimchi_v81 exp{278 + _j} (80 epoch 모델에서 실제 사진 + 합성 50장 10 epoch 마무리)", "compare": f"{_src} (시작 모델) · exp{266 + _j}, 같은 seed",
        "note": f"{_src} 에서 시작해 v81 Train 실제 사진 + 합성 50장으로 10 epoch 이어 학습 (lr0 0.0002). seed {_seed}."}


# kimchi_v10 (최종 라벨, scripts/50): 석범 조합의 기본 모델 soup3_v6_cp3 (seed 123 · 7 · 42) 을 v10 라벨로 10 epoch 이어 학습.
#   KIMCHI_DATA=v10 로 실행. exp266 과 같은 마무리 방법 (실제 사진 + 합성 50장, lr0 0.0002). 번호 exp296~298 임시.
#   soup3 Weight 는 석범 브랜치에만 있어 SOUP3_DIR 로 가리킨다.
SOUP3_DIR = Path(os.environ.get("SOUP3_DIR", "/tmp/claude-1000/s/429191555669/scratchpad/sb/ai/subject8/models/history/kimchi_v6"))
for _j, _seed in enumerate((123, 7, 42)):
    RUNS[f"exp{296 + _j}"] = {
        "change": {**v5._B, "model_name": str(SOUP3_DIR / f"soup3_v6_cp3_seed{_seed}.pt"), "epochs": 10, "lr0": 0.0002, "warmup_epochs": 0, "seed": _seed},
        "data": {"synth2": True, "synth2_keep": 50}, "run_name": f"exp{296 + _j}_v10_soup3cp3_ftsyn50_seed{_seed}", "finetune": True,
        "title": f"kimchi_v10 exp{296 + _j} (석범 soup3_v6_cp3 를 v10 라벨로 10 epoch 이어 학습)", "compare": f"soup3_v6_cp3_seed{_seed} (시작 모델)",
        "note": f"soup3_v6_cp3_seed{_seed} 에서 v10 Train 실제 사진 + 합성 50장으로 10 epoch (lr0 0.0002). seed {_seed}."}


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


def normal_files(spec):
    """정상 사진 (Train 에서만 만든다). 교과 7 라벨에 있던 작은 갈변을 지운 사진은 뺀다."""
    if not spec.get("normal"):
        return []
    return [str(p.resolve()) for p in build_normal(YOLO_DIR / "images" / "train", YOLO_DIR / "labels" / "train", v5.S7_FINAL_LABELS,
                                                   v5.R4_DIR / "normal_train")]


def refit_yaml(spec, run_name):
    """Train + Val 학습 목록. 데이터 변경(합성)이 있으면 같은 합성을 포함한다. val 칸은 형식상 images/val (지표는 참고하지 않음)."""
    lst = v5.R4_DIR / f"train_{run_name}.txt"
    if spec["data"]:
        make_data_yaml(run_name, spec["data"])
        files = keep_synth(lst.read_text(encoding="utf-8").split(), spec) + normal_files(spec)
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


@contextmanager
def online_synth_setting(spec):
    """data.online 이 있으면 이 실행 동안만 학습용 데이터셋을 즉석 합성 데이터셋으로 바꾼다 (Validation 은 그대로)."""
    opts = (spec["data"] or {}).get("online")
    if not opts:
        yield
        return
    from ultralytics.models.yolo.detect import train as det_train
    from src.online_synth import OnlineSynth, SynthYOLODataset
    synth = OnlineSynth(YOLO_DIR, no_cabbage_stems(), **opts)
    print(f" 즉석 합성: 반점 원천 {len(synth.srcs)}개 · 이물 " + " · ".join(f"Class {c} {len(v)}개" for c, v in synth.objs.items()))
    old = det_train.DetectionTrainer.build_dataset

    def build_dataset(self, img_path, mode="train", batch=None):
        ds = old(self, img_path, mode, batch)
        if mode == "train":
            ds.__class__, ds.synth = SynthYOLODataset, synth
        return ds

    det_train.DetectionTrainer.build_dataset = build_dataset
    try:
        yield
    finally:
        det_train.DetectionTrainer.build_dataset = old


def train_one(key, refit=False, resume=False):
    with synth_setting(RUNS[key]), class_weight_setting(RUNS[key]), nwd_setting(RUNS[key].get("nwd")), online_synth_setting(RUNS[key]):
        return _train_one(key, refit, resume)


def resume_detector(save_dir):
    """멈춘 학습을 runs/<이름>/weights/last.pt 에서 이어 간다 (Ultralytics resume: epoch · 학습률 · optimizer 상태 그대로).
    train_detector 와 같은 모양의 결과를 돌려준다. 걸린 시간은 results.csv 의 누적 시간이다."""
    import csv as _csv
    from datetime import datetime
    import torch
    from ultralytics import YOLO
    from src.train_detector import pick_device
    last = save_dir / "weights" / "last.pt"
    if not last.is_file():
        raise FileNotFoundError(f"이어 학습할 last.pt 가 없습니다: {last}")
    start = datetime.now()
    device = pick_device()
    model = YOLO(str(last))
    model.train(resume=True, device=device)
    rows = list(_csv.DictReader((save_dir / "results.csv").open(encoding="utf-8")))
    ck = torch.load(last, map_location="cpu", weights_only=False)
    args = ck.get("train_args", {})
    return {"save_dir": save_dir, "best": save_dir / "weights" / "best.pt", "last": last, "results_csv": save_dir / "results.csv",
            "start": start, "end": datetime.now(), "seconds": round(float(rows[-1]["time"])) if rows else 0,
            "optimizer": args.get("optimizer"), "lr0": args.get("lr0"), "device": device,
            "gpu": torch.cuda.get_device_name(0) if device != "cpu" else "CPU"}


def _train_one(key, refit=False, resume=False):
    spec = RUNS[key]
    cond = dict(v5.tb.BASELINE, **spec["change"])
    run_name = spec["run_name"] + ("_refit" if refit else "")
    if registry.run_version(run_name) != f"kimchi_{VER}":
        raise RuntimeError(f"{run_name} 은 {registry.run_version(run_name)} 실험입니다. 지금 데이터는 kimchi_{VER} (KIMCHI_DATA 로 정합니다).")
    weight = registry.weight_path(run_name)
    if weight.exists():
        raise FileExistsError(f"이미 보관된 Weight 가 있습니다: {weight}")
    if refit and not registry.weight_path(spec["run_name"]).is_file():
        raise FileNotFoundError(f"재학습 전에 {spec['run_name']} 실험 학습 · Val 비교가 끝나 있어야 합니다.")
    print("=" * 65)
    print(f" [kimchi_{VER}] {run_name}")
    print(" 조건: " + ", ".join(f"{k}={v}" for k, v in cond.items()))
    if refit:
        data_yaml = refit_yaml(spec, run_name)
    elif resume:
        data_yaml = v5.R4_DIR / f"{run_name}.yaml"            # 처음 학습 때 만든 목록을 그대로 쓴다
        if not data_yaml.is_file():
            raise FileNotFoundError(f"처음 학습 때의 data 설정이 없습니다: {data_yaml}")
    else:
        data_yaml = make_data_yaml(run_name, spec["data"]) if spec["data"] else DATA_YAML
        if spec["data"] and spec["data"].get("synth2_keep"):
            lst = v5.R4_DIR / f"train_{run_name}.txt"
            lst.write_text("\n".join(keep_synth(lst.read_text(encoding="utf-8").split(), spec) + normal_files(spec)) + "\n", encoding="utf-8")
    if resume:
        result = resume_detector(PROJECT_ROOT / "runs" / run_name)
    else:
        result = train_detector(data_yaml=str(data_yaml), project=str(PROJECT_ROOT / "runs"), name=run_name, **cond)
    checks = check_training(result)
    ok = all(passed for passed, _ in checks.values())
    if ok:
        # 재학습은 Val 도 학습에 들어가 best 선택이 의미 없으므로 마지막 epoch Weight 를 쓴다
        copy_weight(result["last"] if refit else result["best"], weight)
        checks["Weight 별도 보관"] = (weight.is_file(), f"`{rel(weight)}` (sha256 {sha256_short(weight)})")
    notes = ["Test(81장) · Bridge(56장)는 학습 · 검증에 쓰지 않았다. 학습 전 " f"data/yolo_{VER}" " train · val 이 manifests/*_v6.csv 와 같은지 확인했다.",
             "분할 기준: docs/project/kimchi_v6_split.md", f"비교 대상: {spec['compare']}.", spec["note"]]
    if resume:
        notes.insert(0, "학습이 중간에 멈춰(세션 종료) Ultralytics resume 으로 last.pt 에서 이어 학습했다. 즉석 합성은 이어 간 epoch 부터 다시 난수로 붙는다.")
    if refit:
        notes.insert(0, f"최종 재학습: {spec['run_name']} 과 같은 조건으로 Train 659 + Val 104장 학습. 보관 Weight = last.pt. "
                        "학습 중 Val 지표는 Val 을 학습한 뒤의 값이라 성능 판단에 쓰지 않는다.")
    if spec["data"] and spec["data"].get("synth2"):
        keep = spec["data"].get("synth2_keep")
        notes.append(f"변형 반점 합성 {v5.SYNTH2_IMAGES}장 × {v5.SYNTH2_PER_IMAGE}개 (seed {v5.SYNTH2_SEED}, `{rel(v5.R4_DIR)}/synth2`, Git 제외)"
                     + (f" 중 앞 {keep}장만 사용." if keep else "."))
    if spec["data"] and spec["data"].get("objects"):
        notes.append(f"이물 합성: 위 사진마다 {NO_CABBAGE_GROUP} 이물 2개(잎/종이 1 + 다른 Class 1)를 배추 위에 붙임 "
                     f"(seed {synth_v6.OBJ_SEED}, `{rel(v5.R4_DIR)}/synth3`, Git 제외).")
    if (spec["data"] or {}).get("online"):
        o = spec["data"]["online"]
        notes.append(f"즉석 합성 (src/online_synth.py): 배추가 있고 갈변이 없는 실제 사진을 불러올 때마다 {o['prob']:.0%} 확률로 반점 {o['spots']}개"
                     + (" + G17 이물 2개" if o.get("objects") else "") + " 를 붙임 (epoch 마다 새로).")
    if (spec["data"] or {}).get("normal_count"):
        notes.append(f"정상 김치 사진 {spec['data']['normal_count']}줄 (이물을 같은 사진의 깨끗한 배추 조각으로 덮은 원본 크기 사진, 빈 라벨, "
                     f"`{rel(NORMAL_DIR)}`, Git 제외).")
    if spec.get("browning_w"):
        notes.append(f"분류 손실 Class 가중치: 갈변(Class 5) {spec['browning_w']}, 나머지 1 (DetectionTrainer.set_class_weights 를 이 실행 동안만 바꿈).")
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
                   else f"YOLO11s (`{rel(Path(cond['model_name']))}` 에서 이어 학습)" if spec.get("finetune")
                   else f"YOLO{Path(cond['model_name']).stem[4:]} (`{cond['model_name']}`, COCO 사전학습)"),
         "Dataset Version": f"`kimchi_{VER}`", "Train / Val Manifest": train_desc, "Data 설정": f"`{rel(Path(data_yaml))}`",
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
    g.add_argument("--prepare", choices=[k for k, r in RUNS.items() if r["data"]], help="합성 사진 · 학습 목록만 만들기 (학습 없음)")
    g.add_argument("--refit", choices=list(RUNS), help="최종 조건 재학습 (Train 659 + Val 104장)")
    g.add_argument("--resume", choices=list(RUNS), help="멈춘 실험 학습을 runs/<이름>/weights/last.pt 에서 이어 가기")
    args = ap.parse_args()
    precheck()
    print(f" Dataset kimchi_{VER}: train {COUNTS['train']}장 / val {COUNTS['val']}장 (manifest 와 폴더 일치)")
    if args.prepare:
        with synth_setting(RUNS[args.prepare]):
            print(f" 준비 완료: {rel(make_data_yaml(RUNS[args.prepare]['run_name'], RUNS[args.prepare]['data']))}")
        return
    for key in ([args.refit] if args.refit else [args.resume] if args.resume else args.run):
        if not train_one(key, refit=bool(args.refit), resume=bool(args.resume)):
            sys.exit(1)


if __name__ == "__main__":
    main()
