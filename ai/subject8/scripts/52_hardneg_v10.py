"""갈변 전담 모델에 '갈변처럼 보이지만 아닌 것'(하드 네거티브)을 보여 주는 마무리 학습 (kimchi_v10). GPU 전용.

    KIMCHI_DATA=v10 .venv/bin/python scripts/52_hardneg_v10.py build
    KIMCHI_DATA=v10 .venv/bin/python scripts/52_hardneg_v10.py train exp299

왜: v10 Val 사진 단위 판정에서 갈변 없는 사진 40장 중 7장에 갈변이 떴다 (중간 후보). 오검출 20곳을 보니
  신문지 · 종이의 인쇄 글씨/잉크 (4곳), 아주 작은 검은 점 (나뭇가지 부스러기로 보임, 약 8곳), 옅은 줄 · 잎맥 (약 4곳) 이었다.
무엇을: Train 에서만 (Val · Test 는 쓰지 않는다)
  1) 사람이 '아님'으로 판정한 갈변 후보 (label_candidates_v6/v7/v8.csv) + 라벨 점검에서 Claude 가 '아님'으로 뺀 곳 (label_check_v9)
     → 그 자리를 포함하는 1408 조각 2개씩. 라벨은 그 조각의 기존 라벨 그대로 (그 자리는 배경)
  2) 잎/종이(신문지) 라벨이 있는 사진마다 그 종이를 포함하는 조각 1개 → 인쇄 글씨를 갈변이 아니라 배경/종이로 배운다
  애매해서 '넣지 않음'으로 둔 곳(한쪽 모델만 약하게 찾은 156곳)은 진짜 갈변이 섞여 있어 쓰지 않는다.
  기존 갈변 조각(tiles1408)은 그대로 함께 쓴다 → 갈변 찾는 능력은 유지하고 오검출만 줄이는 것이 목표.
학습: 갈변 전담 exp293(v10) 에서 시작해 이 조각들로 10 epoch (lr0 0.0002, 1408, batch 4) = exp293 의 2단계와 같은 설정.
결과: data/yolo_v10_aug/tiles1408_hn (Git 제외) · models/history/kimchi_v10/<run>.pt
"""
import csv
import importlib.util
import os
import random
import sys
from pathlib import Path

import cv2
import yaml

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from src.inference import load_gt  # noqa: E402
from src.tiling import tile_labels  # noqa: E402

_spec = importlib.util.spec_from_file_location("tiles_v6", ROOT / "scripts" / "31_browning_tiles_v6.py")
t31 = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(t31)
W, H, T = 4848, 2704, 1408
VER = os.environ.get("KIMCHI_DATA", "v6")
Y = ROOT / "data" / f"yolo_{VER}"
OUT = ROOT / "data" / f"yolo_{VER}_aug" / "tiles1408_hn"
REP = ROOT / "reports" / "06_browning"
RUNS = {"exp299": ("exp299_v10_cp2ep80_megasynth_hn_seed42", "exp293_v10_cp2ep80_megasynth_seed42", 42),
        "exp300": ("exp300_v10_cp2ep80_megasynth_hn_seed123", "exp294_v10_cp2ep80_megasynth_seed123", 123),
        "exp301": ("exp301_v10_cp2ep80_megasynth_hn_seed7", "exp295_v10_cp2ep80_megasynth_seed7", 7)}


def negatives():
    """Train 의 '아님' 자리 [(stem, x1, y1, x2, y2)]"""
    out = []
    for name, sk, dk in (("label_candidates_v6.csv", "사진", "판정(갈변/아님/애매)"), ("label_candidates_v7.csv", "stem", "decision"),
                         ("label_candidates_v8.csv", "stem", "decision")):
        with (REP / name).open(encoding="utf-8-sig") as f:
            for r in csv.DictReader(f):
                d = r[dk]
                if r["split"] == "train" and (d.startswith("아님") or d.startswith("나뭇가지") or d.startswith("플라스틱")):
                    out.append((r[sk], *(float(r[k]) for k in ("x1", "y1", "x2", "y2"))))
    with (REP / "label_check_v9" / "candidates.csv").open(encoding="utf-8-sig") as f:
        for r in csv.DictReader(f):
            if r["split"] == "train" and r["class"] == "갈변" and r["decision"].startswith("아님"):
                out.append((r["stem"], *(float(r[k]) for k in ("x1", "y1", "x2", "y2"))))
    return out


def window(rng, x1, y1, x2, y2):
    cx, cy = (x1 + x2) / 2, (y1 + y2) / 2
    x0 = int(min(max(0, cx - rng.uniform(0.15, 0.85) * T), W - T))
    y0 = int(min(max(0, cy - rng.uniform(0.15, 0.85) * T), H - T))
    return x0, y0, x0 + T, y0 + T


def build():
    if (OUT / "done.txt").is_file():
        return
    t31.build()   # 기존 갈변 조각 (tiles1408)
    src = t31.DATA
    for d in ("images", "labels"):
        (OUT / d).mkdir(parents=True, exist_ok=True)
    n0 = 0
    for p in (src / "images").glob("*.jpg"):   # 기존 조각은 하드링크
        q = OUT / "images" / p.name
        if not q.exists():
            os.link(p, q)
        (OUT / "labels" / f"{p.stem}.txt").write_text((src / "labels" / f"{p.stem}.txt").read_text(encoding="utf-8"), encoding="utf-8")
        n0 += 1
    rng = random.Random(0)
    wins = {}
    neg = negatives()
    for stem, x1, y1, x2, y2 in neg:
        for _ in range(2):
            wins.setdefault(stem, []).append(("hn", window(rng, x1, y1, x2, y2)))
    n_paper = 0
    for lp in sorted((Y / "labels" / "train").glob("*.txt")):
        paper = [b for b in load_gt(lp) if b[0] == 0]
        if paper:
            c, x1, y1, x2, y2 = rng.choice(paper)
            wins.setdefault(lp.stem, []).append(("pp", window(rng, x1 * W, y1 * H, x2 * W, y2 * H)))
            n_paper += 1
    n = 0
    for stem, ws in wins.items():
        ip = Y / "images" / "train" / f"{stem}.jpg"
        if not ip.is_file():
            sys.exit(f"Train 에 없는 사진: {stem}")
        img = cv2.imread(str(ip))
        boxes = load_gt(Y / "labels" / "train" / f"{stem}.txt")
        for k, (tag, w) in enumerate(ws):
            cv2.imwrite(str(OUT / "images" / f"{stem}_{tag}{k}.jpg"), img[w[1]:w[3], w[0]:w[2]], [cv2.IMWRITE_JPEG_QUALITY, 95])
            (OUT / "labels" / f"{stem}_{tag}{k}.txt").write_text("\n".join(tile_labels(boxes, w, W, H)) + "\n", encoding="utf-8")
            n += 1
    cfg = yaml.safe_load((src / "data.yaml").read_text(encoding="utf-8"))
    cfg["path"] = str(OUT)
    (OUT / "data.yaml").write_text(yaml.safe_dump(cfg, allow_unicode=True, sort_keys=False), encoding="utf-8")
    (OUT / "done.txt").write_text(f"기존 조각 {n0} · 하드 네거티브 자리 {len(neg)} · 신문지/종이 사진 {n_paper} · 새 조각 {n}\n", encoding="utf-8")
    print((OUT / "done.txt").read_text(encoding="utf-8"))


def train(keys):
    build()
    for key in keys:
        run, src, seed = RUNS[key]
        weight = t31.registry.weight_path(run)
        if weight.exists():
            raise FileExistsError(weight)
        cond = {**t31.t22.v5.tb.BASELINE, **t31.t22.v5._B, "model_name": str(t31.registry.find_weight(src)), "imgsz": T, "batch": 4,
                "epochs": 10, "lr0": 0.0002, "warmup_epochs": 0, "seed": seed}
        res = t31.train_detector(data_yaml=str(OUT / "data.yaml"), project=str(ROOT / "runs"), name=run, **cond)
        t31.copy_weight(res["last"], weight)
        print(f"{run} {res['seconds'] // 60}분", flush=True)


if __name__ == "__main__":
    cmd = sys.argv[1] if len(sys.argv) > 1 else "build"
    build() if cmd == "build" else train(sys.argv[2:] or ["exp299"])
