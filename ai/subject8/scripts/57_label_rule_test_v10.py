"""애매한 갈변을 Train 라벨에 넣는 게 좋은지 비교 (같은 조각 사진, 라벨만 다름). GPU 전용.

    KIMCHI_DATA=v10 .venv/bin/python scripts/57_label_rule_test_v10.py build
    KIMCHI_DATA=v10 .venv/bin/python scripts/57_label_rule_test_v10.py train keep clear all

keep = v10 라벨 그대로 · clear = 뚜렷한 후보만 추가 · all = 사람 판정이 없던 후보 전부 추가 (reports/06_browning/train_unjudged_v10.csv)
뚜렷한 후보(점수를 보기 전에 정함): 주변과 색 차이(Lab, 상위 15%) 18 이상 = 확정된 Val 갈변의 중간값, 그리고 이전에 '아님' 판정이 없던 곳.
시작 Weight 는 최종 후보에 들어 있는 exp269, 10 epoch · lr0 0.0002 (exp299 와 같은 마무리 설정).
"""
import csv
import importlib.util
import os
import random
import shutil
import sys
from pathlib import Path

import cv2
import yaml

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
os.environ.setdefault("KIMCHI_DATA", "v10")
_s = importlib.util.spec_from_file_location("t31", ROOT / "scripts/31_browning_tiles_v6.py")
t31 = importlib.util.module_from_spec(_s)
_s.loader.exec_module(t31)
W, H, T, SRC = t31.W, t31.H, t31.T, t31.DATA
Y = ROOT / "data/yolo_v10"
OUT = {a: ROOT / f"data/yolo_v10_aug/rule_{a}" for a in ("keep", "clear", "all")}
RUNS = {"keep": "exp303_v10_rule_keep_seed42", "clear": "exp304_v10_rule_clear_seed42", "all": "exp305_v10_rule_all_seed42"}


def candidates():
    out = {}
    for r in csv.DictReader(open(ROOT / "reports/06_browning/train_unjudged_v10.csv", encoding="utf-8-sig")):
        clear = float(r["contrast"]) >= 18 and "아님" not in r["earlier"]
        out.setdefault(r["stem"], []).append((clear, (5, int(r["x1"]) / W, int(r["y1"]) / H, int(r["x2"]) / W, int(r["y2"]) / H)))
    return out


def near(rng, b):
    cx, cy = (b[1] + b[3]) / 2 * W, (b[2] + b[4]) / 2 * H
    x0, y0 = int(min(max(0, cx - rng.uniform(.15, .85) * T), W - T)), int(min(max(0, cy - rng.uniform(.15, .85) * T), H - T))
    return x0, y0, x0 + T, y0 + T


def build():
    if all((o / "done.txt").is_file() for o in OUT.values()):
        return
    for o in OUT.values():
        shutil.rmtree(o, ignore_errors=True)
        (o / "images").mkdir(parents=True)
        (o / "labels").mkdir()
    cand, rng, rng2, n = candidates(), random.Random(0), random.Random(1), 0
    skip = t31.removed_speck_stems(Y / "labels/train", t31.t22.v5.S7_FINAL_LABELS)
    real = sorted((Y / "images/train").glob("*.jpg"))
    synth = [Path(p) for p in t31.t22.v5.make_synth2()]
    count = {a: 0 for a in OUT}
    for ip, syn in [(p, False) for p in real] + [(p, True) for p in synth]:
        if any(ip.stem.startswith(s) for s in skip):
            continue
        boxes = t31.load_gt(ip.parent.parent.parent / "labels/train" / f"{ip.stem}.txt")
        # 31_browning_tiles_v6.build 와 같은 순서로 난수를 써서 기존 조각 자리를 그대로 되살린다
        wins = [near(rng, b) for b in boxes if b[0] == 5 and max((b[3] - b[1]) * W, (b[4] - b[2]) * H) < 200 for _ in range(1 if syn else 3)]
        if not syn:
            x0, y0 = rng.randint(0, W - T), rng.randint(0, H - T)
            wins.append((x0, y0, x0 + T, y0 + T))
        extra = [] if syn else cand.get(ip.stem, [])
        jobs = [(f"{ip.stem}_w{k}", w, SRC / "images" / f"{ip.stem}_w{k}.jpg") for k, w in enumerate(wins)]
        jobs += [(f"{ip.stem}_c{k}", near(rng2, b), None) for k, (_, b) in enumerate(e for e in extra for _ in range(2))]
        img = cv2.imread(str(ip)) if extra else None
        for stem, w, old in jobs:
            if old is not None:
                want = (SRC / "labels" / f"{stem}.txt").read_text(encoding="utf-8")
                if want != "\n".join(t31.tile_labels(boxes, w, W, H)) + "\n":
                    sys.exit(f"기존 조각과 자리가 다릅니다: {stem}")
            else:
                old = OUT["keep"] / "images" / f"{stem}.jpg"
                cv2.imwrite(str(old), img[w[1]:w[3], w[0]:w[2]], [cv2.IMWRITE_JPEG_QUALITY, 95])
            for a, o in OUT.items():
                add = [b for c, b in extra if a == "all" or (a == "clear" and c)]
                lines = t31.tile_labels(list(boxes) + add, w, W, H)
                count[a] += sum(s.startswith("5 ") for s in lines)
                (o / "labels" / f"{stem}.txt").write_text("\n".join(lines) + "\n", encoding="utf-8")
                if not (o / "images" / f"{stem}.jpg").exists():
                    os.link(old, o / "images" / f"{stem}.jpg")
            n += 1
    for a, o in OUT.items():
        cfg = yaml.safe_load((SRC / "data.yaml").read_text(encoding="utf-8"))
        cfg["path"] = str(o)
        (o / "data.yaml").write_text(yaml.safe_dump(cfg, allow_unicode=True, sort_keys=False), encoding="utf-8")
        (o / "done.txt").write_text(f"조각 {n} · 갈변 {count[a]}\n", encoding="utf-8")
    print("조각", n, "갈변 라벨", count, "뚜렷한 후보", sum(c for v in cand.values() for c, _ in v), "/", sum(map(len, cand.values())))


def train(arms):
    build()
    for a in arms:
        weight = t31.registry.weight_path(RUNS[a])
        if weight.exists():
            raise FileExistsError(weight)
        cond = {**t31.t22.v5.tb.BASELINE, **t31.t22.v5._B, "model_name": str(t31.registry.find_weight("exp269_v8_cp2ep80_megasynth_seed42")),
                "imgsz": T, "batch": 4, "epochs": 10, "lr0": 0.0002, "warmup_epochs": 0, "seed": 42}
        res = t31.train_detector(data_yaml=str(OUT[a] / "data.yaml"), project=str(ROOT / "runs"), name=RUNS[a], **cond)
        t31.copy_weight(res["last"], weight)
        print(f"{RUNS[a]} {res['seconds'] // 60}분", flush=True)


if __name__ == "__main__":
    build() if sys.argv[1:2] != ["train"] else train(sys.argv[2:])
