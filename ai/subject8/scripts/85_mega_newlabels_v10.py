"""대량 합성 학습(scripts/33 의 exp293~295)을 채운 라벨로 다시 한다. GPU 전용, Test 는 읽지 않는다.

    .venv/bin/python scripts/85_mega_newlabels_v10.py build | train [0 1 2]
exp293~295 와 시작 모델 · 1단계 학습 조건이 같고 두 가지가 다르다:
  ① 합성 재료: v10 라벨의 갈변 → v10 + 채운 갈변 + 색으로 찾은 갈변(박스 다듬음)
  ② 라벨: 바탕 조각과 2단계 조각에서 빠져 있던 갈변을 채움 (라벨 없는 갈변을 '아님'으로 배우지 않게). 2단계 조각은 scripts/81 refined 와 같다
채택 기준 (점수를 보기 전에 정함, 2026-12-23): ens_v10_3 의 12개에 새 3개를 같은 몫으로 더한 조합이
  확장 Val 갈변 mAP50-95 0.5391 이상 · 원래 v10 Val 전체 0.8717 이상 (scripts/81 과 같은 기준)
"""
import importlib.util
import os
import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
os.chdir(ROOT)
AUG = ROOT / "data/yolo_v10_aug"
LAB, OUT = AUG / "mega2_labels", AUG / "mega2"
os.environ.update(KIMCHI_DATA="v10", MEGA_SPOTS=str(LAB), MEGA_MIX="0")
import numpy as np  # noqa: E402
import yaml  # noqa: E402

RUNS = [("exp330_v10_mega2_seed42", "exp263_v8_cp2_ep80_seed42", 42), ("exp331_v10_mega2_seed123", "exp264_v8_cp2_ep80_seed123", 123),
        ("exp332_v10_mega2_seed7", "exp265_v8_cp2_ep80_seed7", 7)]


def load(n, f):
    s = importlib.util.spec_from_file_location(n, ROOT / "scripts" / f)
    m = importlib.util.module_from_spec(s)
    s.loader.exec_module(m)
    return m


def build():
    if (OUT / "done.txt").is_file():
        return
    argv, sys.argv = sys.argv, ["81", "refined"]
    m81, m33 = load("m81", "81_fill_color_v10.py"), load("m33", "33_mega_synth_v6.py")
    sys.argv = argv
    W, H, T, Y = m33.W, m33.H, m33.T, m33.Y
    for d in (LAB, OUT):
        shutil.rmtree(d, ignore_errors=True)
    (LAB / "labels/train").mkdir(parents=True), (OUT / "images").mkdir(parents=True), (OUT / "labels").mkdir()
    (LAB / "images").symlink_to(Y / "images")
    add = m81.answers("train")
    skip = m33.removed_speck_stems(Y / "labels/train", m33.OLD)
    stems = [p.stem for p in sorted((Y / "labels/train").glob("*.txt")) if p.stem not in skip]
    n = old_n = new_n = 0
    for i, s in enumerate(stems):
        base = (Y / f"labels/train/{s}.txt").read_text(encoding="utf-8").strip()
        extra = [f"5 {(a + c) / 2 / W:.6f} {(b + d) / 2 / H:.6f} {(c - a) / W:.6f} {(d - b) / H:.6f}" for a, b, c, d in add.get(s, [])]
        (LAB / f"labels/train/{s}.txt").write_text("\n".join(([base] if base else []) + extra) + "\n", encoding="utf-8")
        was, now, rng = m33.load_gt(Y / f"labels/train/{s}.txt"), m33.load_gt(LAB / f"labels/train/{s}.txt"), np.random.default_rng([0, i])
        for j in range(10):          # scripts/33 _one 과 같은 난수로 조각 자리를 되살린다
            x0, y0 = int(rng.integers(0, W - T + 1)), int(rng.integers(0, H - T + 1))
            name, win = f"{s}_m{j:02d}", (x0, y0, x0 + T, y0 + T)
            src = m33.OUT / "images" / f"{name}.jpg"
            if not src.is_file():
                continue
            a, b = (m33.tile_labels(v, win, W, H) for v in (was, now))
            if (m33.OUT / "labels" / f"{name}.txt").read_text(encoding="utf-8") != "\n".join(a) + "\n":
                sys.exit(f"기존 조각과 자리가 다릅니다: {name}")
            os.link(src, OUT / "images" / f"{name}.jpg")
            (OUT / "labels" / f"{name}.txt").write_text("\n".join(b) + "\n", encoding="utf-8")
            n, old_n, new_n = n + 1, old_n + sum(v.startswith("5 ") for v in a), new_n + sum(v.startswith("5 ") for v in b)
    cfg = yaml.safe_load((m33.OUT / "data.yaml").read_text(encoding="utf-8"))
    cfg["path"] = str(OUT)
    (OUT / "data.yaml").write_text(yaml.safe_dump(cfg, allow_unicode=True, sort_keys=False), encoding="utf-8")
    from src.mega_spots import Sources
    a, b = Sources(Y), Sources(LAB)
    (OUT / "done.txt").write_text(f"바탕 조각 {n} · 갈변 {old_n} → {new_n} · 작은 재료 {len(a.small)} → {len(b.small)}\n", encoding="utf-8")
    print((OUT / "done.txt").read_text().strip(), flush=True)


def train(pick):
    build()
    from src.mega_dataset import YOLO_DIR, MegaTrainer
    assert YOLO_DIR == LAB, YOLO_DIR
    t31 = load("t31", "31_browning_tiles_v6.py")
    for run, src, seed in (RUNS[i] for i in pick or range(3)):
        weight, start = t31.registry.weight_path(run), t31.registry.find_weight(src)
        if weight.exists():
            continue
        for tag, data, lr0, extra in (("_s1", OUT, 0.0005, {"trainer": MegaTrainer, "close_mosaic": 2}), ("", AUG / "fillcolor2", 0.0002, {})):
            cond = {**t31.t22.v5.tb.BASELINE, **t31.t22.v5._B, "model_name": str(start), "imgsz": T, "batch": 4, "epochs": 10,
                    "lr0": lr0, "warmup_epochs": 0, "seed": seed, **extra}
            res = t31.train_detector(data_yaml=str(data / "data.yaml"), project=str(ROOT / "runs"), name=run + tag, **cond)
            start = Path(res["last"])
            print(f"{run}{tag} {res['seconds'] // 60}분", flush=True)
        t31.copy_weight(start, weight)


T = 1408
if __name__ == "__main__":
    build() if sys.argv[1] == "build" else train([int(a) for a in sys.argv[2:]])
