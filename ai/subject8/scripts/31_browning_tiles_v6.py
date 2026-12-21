"""갈변 전담 타일 모델 (exp196 ~ 198): 원본 해상도 조각으로 배우고 조각으로 추론한 갈변만 기본 모델 결과에 합친다.

이유: Val 갈변은 원본에서 한 변 약 24px 인데 입력 2240 으로 줄이면 11px 이 된다. 원본 그대로 자르면 24px 로 보인다.
문헌(arXiv 2203.04799)에서 잘라서 학습 + 잘라서 추론을 함께 해야 작은 물체가 올랐다. 예전 타일 실험은 작은 반점 합성이 없었고,
타일 추론(23 · 25번)은 자르지 않은 크기로 배운 모델을 그대로 썼다.

    .venv/bin/python scripts/31_browning_tiles_v6.py build                # Train 조각 만들기
    .venv/bin/python scripts/31_browning_tiles_v6.py train exp196 exp197 exp198
    .venv/bin/python scripts/31_browning_tiles_v6.py eval <기본 실행>:<타일 실행> ...
    .venv/bin/python scripts/31_browning_tiles_v6.py eval --v7 <기본 실행>[:<타일 실행>] ...   # kimchi_v7 Val 라벨로 채점
    .venv/bin/python scripts/31_browning_tiles_v6.py eval --data v8 ...                        # kimchi_v8 (val_v8_metrics.csv)

조각 1408×1408, Train(실제 + 변형 반점 합성 150장)만 쓴다. Test · Bridge 는 읽지 않는다.
결과 → reports/06_browning/val_browning_tile_metrics.csv
    base  기본 모델만 · swap  갈변을 타일 모델 것으로 교체 · add  기본 갈변 + 타일 갈변을 NMS 로 합침
"""
import argparse
import csv
import importlib.util
import random
import shutil
import sys
import time
from pathlib import Path

import cv2
import numpy as np
import yaml

ROOT = Path(__file__).resolve().parents[1]


def _load(name, file):
    spec = importlib.util.spec_from_file_location(name, ROOT / "scripts" / file)
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


t22, t23 = _load("train_v6", "22_train_v6.py"), _load("eval_tiles_v6", "23_eval_tiles_v6.py")
from src import registry  # noqa: E402
from src.inference import load_gt  # noqa: E402
from src.normal_crops import removed_speck_stems  # noqa: E402
from src.tiling import tile_labels  # noqa: E402
from src.train_detector import check_training, copy_weight, train_detector  # noqa: E402

W, H, T = 4848, 2704, 1408
GRID = (4, 2)
B5 = 5
DATA = t22.v5.R4_DIR / "tiles1408"   # KIMCHI_DATA=v7 이면 data/yolo_v7_aug
OUT = ROOT / "reports" / "06_browning" / "val_browning_tile_metrics.csv"
RUNS = {"exp196": ("exp196_v6_tile1408_cp2_seed123", "exp072_v6_cp2_seed123", 123),
        "exp197": ("exp197_v6_tile1408_cp2_seed7", "exp073_v6_cp2_seed7", 7),
        "exp198": ("exp198_v6_tile1408_cp2", "exp074_v6_cp2", 42)}


def windows():
    xs = np.linspace(0, W - T, GRID[0]).round().astype(int)
    ys = np.linspace(0, H - T, GRID[1]).round().astype(int)
    return [(int(x), int(y), int(x) + T, int(y) + T) for y in ys for x in xs]


def build():
    """작은 갈변(긴 변 200px 미만) 둘레 조각 + 사진마다 무작위 조각 1개. 라벨을 지운 반점이 있는 사진은 뺀다."""
    if (DATA / "done.txt").is_file():
        return
    shutil.rmtree(DATA, ignore_errors=True)
    (DATA / "images").mkdir(parents=True)
    (DATA / "labels").mkdir(parents=True)
    rng, n, spots = random.Random(0), 0, 0
    y = t22.YOLO_DIR
    skip = removed_speck_stems(y / "labels" / "train", t22.v5.S7_FINAL_LABELS)
    real = [p for p in sorted((y / "images" / "train").glob("*.jpg"))]
    synth = [Path(p) for p in t22.v5.make_synth2()]
    for ip, is_synth in [(p, False) for p in real] + [(p, True) for p in synth]:
        if any(ip.stem.startswith(s) for s in skip):
            continue
        boxes = load_gt(ip.parent.parent.parent / "labels" / "train" / f"{ip.stem}.txt")
        wins = []
        for c, x1, y1, x2, y2 in boxes:
            if c == B5 and max((x2 - x1) * W, (y2 - y1) * H) < 200:
                for _ in range(1 if is_synth else 3):   # 실제 반점은 적어서 위치를 바꿔 3번
                    cx, cy = (x1 + x2) / 2 * W, (y1 + y2) / 2 * H
                    x0 = int(min(max(0, cx - rng.uniform(0.15, 0.85) * T), W - T))
                    y0 = int(min(max(0, cy - rng.uniform(0.15, 0.85) * T), H - T))
                    wins.append((x0, y0, x0 + T, y0 + T))
        if not is_synth:
            x0, y0 = rng.randint(0, W - T), rng.randint(0, H - T)
            wins.append((x0, y0, x0 + T, y0 + T))
        if not wins:
            continue
        img = cv2.imread(str(ip))
        if img is None or img.shape[:2] != (H, W):
            raise ValueError(f"사진을 읽을 수 없거나 크기가 다릅니다: {ip}")
        for k, win in enumerate(wins):
            lines = tile_labels(boxes, win, W, H)
            cv2.imwrite(str(DATA / "images" / f"{ip.stem}_w{k}.jpg"), img[win[1]:win[3], win[0]:win[2]], [cv2.IMWRITE_JPEG_QUALITY, 95])
            (DATA / "labels" / f"{ip.stem}_w{k}.txt").write_text("\n".join(lines) + "\n", encoding="utf-8")
            n += 1
            spots += sum(line.startswith("5 ") for line in lines)
    cfg = yaml.safe_load(t22.DATA_YAML.read_text(encoding="utf-8"))
    cfg.pop("test", None)
    # val 은 형식상 원본 Val. 축소 추론이라 이 모델의 성능이 아니다 → 마지막 epoch 을 쓰고 eval 로 따로 채점한다
    cfg.update({"path": str(DATA), "train": "images", "val": str((y / "images" / "val").resolve())})
    (DATA / "data.yaml").write_text(yaml.safe_dump(cfg, allow_unicode=True, sort_keys=False), encoding="utf-8")
    (DATA / "done.txt").write_text(f"{n} {spots}\n")
    print(f"조각 {n}장 · 갈변 {spots}개 → {DATA}")


def train(keys):
    build()
    for key in keys:
        run, src, seed = RUNS[key]
        weight = registry.weight_path(run)
        if weight.exists():
            raise FileExistsError(weight)
        cond = {**t22.v5.tb.BASELINE, **t22.v5._B, "model_name": str(registry.find_weight(src)), "imgsz": T, "batch": 4,
                "epochs": 20, "lr0": 0.0005, "warmup_epochs": 0, "seed": seed}
        res = train_detector(data_yaml=str(DATA / "data.yaml"), project=str(ROOT / "runs"), name=run, **cond)
        bad = {k: d for k, (ok, d) in check_training(res).items() if not ok}
        if bad:
            sys.exit(f"{run} 실패: {bad}")
        copy_weight(res["last"], weight)
        print(f"{run} 완료 {res['seconds'] // 60}분", flush=True)


def evaluate(pairs, device, relabel, v7=False):
    """v7: False 또는 "v7" · "v8" 처럼 보정판 이름 (True 는 "v7")"""
    ver = "v7" if v7 is True else v7
    """relabel: 보정한 Val 라벨 (34_relabel_val_v6.py) 로 채점해 다른 CSV 에 남긴다. 아니면 백업해 둔 원본 라벨.
    v7: kimchi_v7 라벨 → val_v7_metrics.csv. 타일 실행을 빼면 기본 모델만 채점한다"""
    out = OUT.with_name("val_browning_tile_relabel_metrics.csv") if relabel else OUT.with_name(f"val_{ver}_metrics.csv") if ver else OUT
    backup = ROOT / "data" / "label_backup" / "val_v6_original"
    from ultralytics import YOLO
    rows, imgs = [], None
    for pair in pairs:
        base_run, _, tile_run = pair.partition(":")
        base = YOLO(str(registry.find_weight(base_run)))
        tile = YOLO(str(registry.find_weight(tile_run))) if tile_run else None
        imgs, lbl, names = t23.val_split()
        if ver:
            lbl = ROOT / "data" / f"yolo_{ver}" / "labels" / "val"
            if len(list(lbl.glob("*.txt"))) != len(imgs):
                sys.exit(f"data/yolo_{ver} 가 없습니다. scripts/35_build_kimchi_v7.py · 39_build_kimchi_v8.py 를 먼저 실행하세요.")
        elif not relabel and backup.is_dir():
            lbl = backup
        stats = {m: [] for m in (("base", "swap", "add") if tile else ("base",))}
        ms = {"base": 0.0, "tile": 0.0}
        found = {m: [0, 0] for m in stats}   # 확신도 0.50 이상 갈변: 맞음 · 틀림 (IoU 0.5)
        for ip in imgs:
            img = cv2.imread(str(ip))
            gb, gc = t23.read_gt(lbl, ip, W, H)
            t0 = time.time()
            p = t23.predict(base, img, 2240, device)
            t1 = time.time()
            parts = []
            for x0, y0, x1, y1 in (windows() if tile else []):
                b, c, cl = t23.predict(tile, img[y0:y1, x0:x1], T, device)
                k = cl == B5
                parts.append((b[k] + np.array([x0, y0, x0, y0], np.float32), c[k], cl[k]))
            ms["base"], ms["tile"] = ms["base"] + t1 - t0, ms["tile"] + time.time() - t1
            rest = tuple(v[p[2] != B5] for v in p)
            for m, q in (("base", p), ("swap", t23.merge([rest] + parts)), ("add", t23.merge([p] + parts))):
                if m not in stats:
                    continue
                hit = t23.match(q[0], q[2], gb, gc)
                stats[m].append((hit, q[1], q[2], gc))
                k = (q[2] == B5) & (q[1] >= 0.5)
                found[m][0] += int(hit[k, 0].sum())
                found[m][1] += int((~hit[k, 0]).sum())
        for m, s in stats.items():
            t = (ms["base"] + (ms["tile"] if m != "base" else 0)) / len(imgs) * 1000
            for r in t23.score(s, names):
                rows.append({"base_run": base_run, "tile_run": tile_run, "mode": m, "images": len(imgs),
                             **{k: (f"{v:.4f}" if isinstance(v, (float, np.floating)) else v) for k, v in r.items()},
                             "browning_tp50": found[m][0], "browning_fp50": found[m][1], "ms_per_image": round(t)})
                if r["class_id"] in ("all", 0, B5):
                    print(m, base_run, tile_run, r["class_name"], f"{r['map50_95']:.4f} R {r['recall']:.3f}", found[m], round(t), "ms", flush=True)
    old = []
    key = lambda r: (r["base_run"], r["tile_run"])  # noqa: E731
    if out.is_file():
        with out.open(encoding="utf-8") as f:
            old = [r for r in csv.DictReader(f) if key(r) not in {key(x) for x in rows}]
    with out.open("w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(old + rows)


def main():
    ap = argparse.ArgumentParser(description="갈변 전담 타일 모델")
    ap.add_argument("cmd", choices=["build", "train", "eval"])
    ap.add_argument("items", nargs="*")
    ap.add_argument("--device", default="0")
    ap.add_argument("--relabel", action="store_true", help="보정한 Val 라벨로 채점")
    ap.add_argument("--v7", action="store_true", help="kimchi_v7 Val 라벨로 채점 (--data v7 과 같음)")
    ap.add_argument("--data", choices=["v7", "v8", "v81p", "v9"], help="보정판 Val 라벨로 채점")
    a = ap.parse_args()
    a.v7 = a.data or ("v7" if a.v7 else False)
    if a.v7 and a.relabel:
        ap.error("--v7 과 --relabel 은 함께 쓸 수 없습니다.")
    if a.cmd == "build":
        build()
    elif a.cmd == "train":
        train(a.items or list(RUNS))
    else:
        evaluate(a.items, a.device, a.relabel, a.v7)


if __name__ == "__main__":
    main()
