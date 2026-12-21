"""갈변 대량 합성 학습 (exp220 ~ 222): 학습 중에 매번 새 갈변을 합성해 서로 다른 조각 약 20만 장을 배운 뒤 실제 조각으로 마무리한다.

예전 합성(150장)을 300장으로 늘린 exp120 은 이점이 없었다. 같은 재료 · 같은 방법이라 새로 배울 것이 적었을 수 있어,
이번에는 종류(조각 · 잘게 자르기 · 획 · 얼룩) · 크기 · 색 · 채도를 넓히고 라벨 없는 헷갈림도 넣는다 (src/mega_spots.py).

    .venv/bin/python scripts/33_mega_synth_v6.py base     # 바탕 조각 (약 2GB, 합성 사진은 저장하지 않는다)
    .venv/bin/python scripts/33_mega_synth_v6.py train exp220 exp221 exp222
    채점: scripts/31_browning_tiles_v6.py eval <기본 실행>:<이 실행>

Train 659장만 쓴다 (지운 반점이 있는 사진 제외). 바탕 조각은 data/yolo_v6_aug/mega (Git 제외).
바탕 약 5천 장 × mosaic 4장 × 10 epoch ≈ 20만 장 (볼 때마다 갈변이 다르다).
번호 220~222 는 지혜성 구간(180~199)이 다 차서 쓴 것이다. 팀 확인 필요.
"""
import argparse
import importlib.util
import os
import shutil
import sys
from multiprocessing import get_context
from pathlib import Path

import cv2
import numpy as np
import yaml

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from src.inference import load_gt  # noqa: E402
from src.normal_crops import removed_speck_stems  # noqa: E402
from src.tiling import tile_labels  # noqa: E402

W, H, T = 4848, 2704, 1408
VER = os.environ.get("KIMCHI_DATA", "v6")   # 22번과 같다
Y = ROOT / "data" / f"yolo_{VER}"
OUT = ROOT / "data" / f"yolo_{VER}_aug" / "mega"
OLD = ROOT.parent / "subject7" / "data" / "final" / "labels"
RUNS = {"exp220": ("exp220_v6_megasynth_seed42", "exp074_v6_cp2", 42),
        "exp221": ("exp221_v6_megasynth_seed123", "exp072_v6_cp2_seed123", 123),
        "exp222": ("exp222_v6_megasynth_seed7", "exp073_v6_cp2_seed7", 7),
        "exp236": ("exp236_v7_megasynth_seed42", "exp230_v7_cp2_seed42", 42),       # kimchi_v7: KIMCHI_DATA=v7 로 실행
        "exp237": ("exp237_v7_megasynth_seed123", "exp231_v7_cp2_seed123", 123),
        "exp238": ("exp238_v7_megasynth_seed7", "exp232_v7_cp2_seed7", 7),
        "exp246": ("exp246_v8_megasynth_seed42", "exp240_v8_cp2_seed42", 42),       # kimchi_v8: KIMCHI_DATA=v8 로 실행 (번호 임시)
        "exp247": ("exp247_v8_megasynth_seed123", "exp241_v8_cp2_seed123", 123),
        "exp248": ("exp248_v8_megasynth_seed7", "exp242_v8_cp2_seed7", 7),
        "exp256": ("exp256_v8_cp3_megasynth_seed42", "exp250_v8_cp3_seed42", 42),    # kimchi_v8 + cp3 시작 (번호 임시)
        "exp257": ("exp257_v8_cp3_megasynth_seed123", "exp251_v8_cp3_seed123", 123),
        "exp258": ("exp258_v8_cp3_megasynth_seed7", "exp252_v8_cp3_seed7", 7),
        # 주말 실험 (번호 임시): 1단계(매번 새 합성) 10 → 20 epoch
        "exp260": ("exp260_v8_cp2_mega20_seed42", "exp240_v8_cp2_seed42", 42),
        "exp261": ("exp261_v8_cp2_mega20_seed123", "exp241_v8_cp2_seed123", 123),
        "exp262": ("exp262_v8_cp2_mega20_seed7", "exp242_v8_cp2_seed7", 7),
        # 주말 실험: 80 epoch 기본 모델(exp263~265)에서 시작하는 갈변 전담
        "exp269": ("exp269_v8_cp2ep80_megasynth_seed42", "exp263_v8_cp2_ep80_seed42", 42),
        "exp270": ("exp270_v8_cp2ep80_megasynth_seed123", "exp264_v8_cp2_ep80_seed123", 123),
        "exp271": ("exp271_v8_cp2ep80_megasynth_seed7", "exp265_v8_cp2_ep80_seed7", 7),
        # 두 갈변 반씩 합치기(mix) 30% 추가 — exp246~248 과 같은 시작 · 같은 epoch, 합성 종류만 다르다 (번호 임시)
        "exp272": ("exp272_v8_cp2_megamix_seed42", "exp240_v8_cp2_seed42", 42),
        "exp273": ("exp273_v8_cp2_megamix_seed123", "exp241_v8_cp2_seed123", 123),
        "exp274": ("exp274_v8_cp2_megamix_seed7", "exp242_v8_cp2_seed7", 7),
        # kimchi_v81 (임시 초안, Train 갈변 +121): KIMCHI_DATA=v81 로 실행. exp269~271 과 같은 조건 (번호 임시)
        "exp281": ("exp281_v81_cp2ep80_megasynth_seed42", "exp275_v81_cp2_ep80_seed42", 42),
        "exp282": ("exp282_v81_cp2ep80_megasynth_seed123", "exp276_v81_cp2_ep80_seed123", 123),
        "exp283": ("exp283_v81_cp2ep80_megasynth_seed7", "exp277_v81_cp2_ep80_seed7", 7),
        # kimchi_v9 (갈변 후보 판정 반영): KIMCHI_DATA=v9 로 실행. exp269~271 과 같은 조건 (번호 임시)
        "exp290": ("exp290_v9_cp2ep80_megasynth_seed42", "exp284_v9_cp2_ep80_seed42", 42),
        "exp291": ("exp291_v9_cp2ep80_megasynth_seed123", "exp285_v9_cp2_ep80_seed123", 123),
        "exp292": ("exp292_v9_cp2ep80_megasynth_seed7", "exp286_v9_cp2_ep80_seed7", 7),
        # kimchi_v10 (최종 라벨, scripts/50): KIMCHI_DATA=v10 로 실행. exp269~271 과 시작 모델 · 방법이 같고 조각 라벨만 v10 (번호 임시)
        "exp293": ("exp293_v10_cp2ep80_megasynth_seed42", "exp263_v8_cp2_ep80_seed42", 42),
        "exp294": ("exp294_v10_cp2ep80_megasynth_seed123", "exp264_v8_cp2_ep80_seed123", 123),
        "exp295": ("exp295_v10_cp2ep80_megasynth_seed7", "exp265_v8_cp2_ep80_seed7", 7)}
S1_EPOCHS = {"exp260": 20, "exp261": 20, "exp262": 20}   # 없으면 10
MIX = {"exp272": 0.3, "exp273": 0.3, "exp274": 0.3}      # 없으면 0 (src/mega_spots.py 의 mix 꺼짐)


def _one(job):
    """사진 한 장에서 빈 바탕 조각 k 개 (이미 있는 이물 · 갈변 라벨은 그대로)"""
    i, stem, k = job
    cv2.setNumThreads(1)
    rng = np.random.default_rng([0, i])
    img = cv2.imread(str(Y / "images" / "train" / f"{stem}.jpg"))
    if img is None or img.shape[:2] != (H, W):
        raise ValueError(f"사진을 읽을 수 없거나 크기가 다릅니다: {stem}")
    boxes = load_gt(Y / "labels" / "train" / f"{stem}.txt")
    small = cv2.resize(img, (W // 8, H // 8), interpolation=cv2.INTER_AREA)
    cabbage = cv2.cvtColor(small, cv2.COLOR_BGR2HSV)[..., 1] > 60
    n = 0
    for j in range(k):
        x0, y0 = int(rng.integers(0, W - T + 1)), int(rng.integers(0, H - T + 1))
        if cabbage[y0 // 8:(y0 + T) // 8, x0 // 8:(x0 + T) // 8].mean() < 0.15 and j > 0:
            continue   # 빈 트레이뿐인 조각은 사진마다 많아야 1개
        n += 1
        cv2.imwrite(str(OUT / "images" / f"{stem}_m{j:02d}.jpg"), img[y0:y0 + T, x0:x0 + T], [cv2.IMWRITE_JPEG_QUALITY, 95])
        lines = tile_labels(boxes, (x0, y0, x0 + T, y0 + T), W, H)
        (OUT / "labels" / f"{stem}_m{j:02d}.txt").write_text("\n".join(lines) + "\n", encoding="utf-8")
    return n


def base(per_photo, procs):
    """바탕 조각만 저장한다 (약 2GB). 갈변은 학습 중에 그 자리에서 붙인다 (src/mega_dataset.py)."""
    if (OUT / "done.txt").is_file():
        return
    shutil.rmtree(OUT, ignore_errors=True)
    for a in ("images", "labels"):
        (OUT / a).mkdir(parents=True)
    skip = removed_speck_stems(Y / "labels" / "train", OLD)
    stems = [p.stem for p in sorted((Y / "labels" / "train").glob("*.txt")) if p.stem not in skip]
    with get_context("spawn").Pool(procs) as pool:
        n = sum(pool.imap_unordered(_one, [(i, s, per_photo) for i, s in enumerate(stems)]))
    cfg = yaml.safe_load((ROOT / "configs" / f"dataset_{VER}.yaml").read_text(encoding="utf-8"))
    cfg.pop("test", None)
    cfg.update({"path": str(OUT), "train": "images", "val": str((Y / "images" / "val").resolve())})   # val 은 형식상 (축소 추론)
    (OUT / "data.yaml").write_text(yaml.safe_dump(cfg, allow_unicode=True, sort_keys=False), encoding="utf-8")
    (OUT / "done.txt").write_text(f"바탕 조각 {n}\n", encoding="utf-8")
    print(f"바탕 조각 {n} → {OUT}")


def train(keys):
    spec = importlib.util.spec_from_file_location("tiles31", ROOT / "scripts" / "31_browning_tiles_v6.py")
    t31 = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(t31)
    base(10, 5)
    from src.mega_dataset import MegaTrainer
    t31.build()
    for key in keys:
        run, src, seed = RUNS[key]
        if f"_{VER}_" not in run:
            sys.exit(f"{run}: 지금 데이터는 kimchi_{VER} 입니다 (KIMCHI_DATA 로 정합니다)")
        weight = t31.registry.weight_path(run)
        if weight.exists():
            raise FileExistsError(weight)
        start = t31.registry.find_weight(src)
        os.environ["MEGA_MIX"] = str(MIX.get(key, 0))   # 작업 프로세스가 물려받는다
        # 1) 매번 새로 합성한 조각  2) 실제 조각(+ 기존 합성)으로 마무리
        for tag, data, epochs, lr0, extra in (("_s1", OUT, S1_EPOCHS.get(key, 10), 0.0005, {"trainer": MegaTrainer, "close_mosaic": 2}), ("", t31.DATA, 10, 0.0002, {})):
            cond = {**t31.t22.v5.tb.BASELINE, **t31.t22.v5._B, "model_name": str(start), "imgsz": T, "batch": 4,
                    "epochs": epochs, "lr0": lr0, "warmup_epochs": 0, "seed": seed, **extra}
            part = ROOT / "runs" / (run + tag) / "weights" / "last.pt"
            if part.is_file():   # 중단된 학습을 이어서 한다 (끝난 단계면 그대로 쓴다)
                import torch
                from ultralytics import YOLO
                done = torch.load(part, map_location="cpu", weights_only=False)["epoch"]
                if done >= 0:
                    os.environ["MEGA_SALT"] = str(done + 1)
                    print(f"{run}{tag}: {done + 1} epoch 뒤부터 이어서", flush=True)
                    YOLO(str(part)).train(resume=True, trainer=extra.get("trainer"), workers=6)
                start = part
                continue
            res = t31.train_detector(data_yaml=str(data / "data.yaml"), project=str(ROOT / "runs"), name=run + tag, **cond)
            start = Path(res["last"])
            print(f"{run}{tag} {res['seconds'] // 60}분", flush=True)
        t31.copy_weight(start, weight)


def main():
    ap = argparse.ArgumentParser(description="갈변 대량 합성 학습")
    ap.add_argument("cmd", choices=["base", "train"])
    ap.add_argument("items", nargs="*")
    a = ap.parse_args()
    base(10, 5) if a.cmd == "base" else train(a.items or ["exp220"])


if __name__ == "__main__":
    main()
