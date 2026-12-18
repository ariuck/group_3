"""갈변 전담 모델의 오검출 줄이기 (exp141 ~ 146, 이후영): 사람이 "갈변 아님"으로 판정한 곳을 학습 조각에 더한다.

    .venv/bin/python scripts/42_browning_hard_negatives_v8.py build            # 조각만 만들기 (학습 없음)
    .venv/bin/python scripts/42_browning_hard_negatives_v8.py train exp141 exp144
    채점: scripts/31_browning_tiles_v6.py eval --data v8 soup2_v6_cp3_seed42:exp141_v8_megaft_seed42 ...

exp141 ~ 143  exp236 ~ 238(v7 전담 모델)에서 v8 조각으로 10 epoch 이어 학습 (33번 2단계와 같은 조건) — 비교용
exp144 ~ 146  위와 같고 학습 조각에 "헷갈리는 정상" 조각만 더한다 → 두 묶음의 차이가 정상 조각의 효과
정상 조각 원천: label_candidates_v6 · v7.csv 의 Train 후보 중 잎 · 나뭇가지 · 플라스틱으로 판정한 곳. 애매한 곳과 Val 은 쓰지 않는다.
Test · Bridge 는 읽지 않는다.
"""
import argparse
import csv
import importlib.util
import os
import random
import shutil
import sys
from pathlib import Path

os.environ["KIMCHI_DATA"] = "v8"   # 22 · 31번이 불러올 때 읽는다

import cv2  # noqa: E402
import yaml  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
_spec = importlib.util.spec_from_file_location("tiles31", ROOT / "scripts" / "31_browning_tiles_v6.py")
t31 = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(t31)
W, H, T, B5 = t31.W, t31.H, t31.T, t31.B5
Y = t31.t22.YOLO_DIR
HN = t31.DATA.with_name("tiles1408_hn")
PER_PLACE = 6   # 한 곳을 위치만 바꿔 6번 자른다
REPORTS = ROOT / "reports" / "06_browning"

RUNS = {}
for _j, (_seed, _src) in enumerate([(42, "exp236_v7_megasynth_seed42"), (123, "exp237_v7_megasynth_seed123"), (7, "exp238_v7_megasynth_seed7")]):
    RUNS[f"exp{141 + _j}"] = (f"exp{141 + _j}_v8_megaft_seed{_seed}", _src, _seed, False)
    RUNS[f"exp{144 + _j}"] = (f"exp{144 + _j}_v8_megaft_hn_seed{_seed}", _src, _seed, True)


def places():
    """(쓸 곳, 피할 곳) — 각각 [(stem, x1, y1, x2, y2)], Train 만"""
    use, avoid = [], []
    for name, dec in (("label_candidates_v7.csv", "decision"), ("label_candidates_v6.csv", "판정(갈변/아님/애매)")):
        with (REPORTS / name).open(encoding="utf-8-sig") as f:
            for r in csv.DictReader(f):
                if r["split"] != "train":
                    continue
                item = (Path(r.get("stem") or r["사진"]).stem, *(float(r[k]) for k in ("x1", "y1", "x2", "y2")))
                if r[dec].startswith(("아님", "나뭇가지", "플라스틱")):
                    use.append(item)
                elif r[dec] != "갈변":
                    avoid.append(item)
    return use, avoid


def inside(p, win):
    return p[1] < win[2] and p[3] > win[0] and p[2] < win[3] and p[4] > win[1]


def build():
    t31.build()
    if (HN / "done.txt").is_file():
        return
    shutil.rmtree(HN, ignore_errors=True)
    for d in ("images", "labels"):
        (HN / d).mkdir(parents=True)
    use, avoid = places()
    skip = t31.removed_speck_stems(Y / "labels" / "train", t31.t22.v5.S7_FINAL_LABELS)
    rng, n, used, brown = random.Random(0), 0, 0, 0
    for i, p in enumerate(use):
        stem = p[0]
        if stem in skip:
            print(f"뺌 (라벨을 지운 반점이 있는 사진): {stem}")
            continue
        boxes = t31.load_gt(Y / "labels" / "train" / f"{stem}.txt")
        if any(c == B5 and inside(p, (x1 * W, y1 * H, x2 * W, y2 * H)) for c, x1, y1, x2, y2 in boxes):
            print(f"뺌 (v8 갈변 라벨과 겹침): {stem}")
            continue
        img = cv2.imread(str(Y / "images" / "train" / f"{stem}.jpg"))
        if img is None or img.shape[:2] != (H, W):
            raise ValueError(f"사진을 읽을 수 없거나 크기가 다릅니다: {stem}")
        cx, cy, k = (p[1] + p[3]) / 2, (p[2] + p[4]) / 2, 0
        for _ in range(300):
            if k == PER_PLACE:
                break
            x0 = int(min(max(0, cx - rng.uniform(0.15, 0.85) * T), W - T))
            y0 = int(min(max(0, cy - rng.uniform(0.15, 0.85) * T), H - T))
            win = (x0, y0, x0 + T, y0 + T)
            if any(a[0] == stem and inside(a, win) for a in avoid):
                continue   # 판정이 애매한 곳이 정상으로 들어가지 않게
            lines = t31.tile_labels(boxes, win, W, H)
            cv2.imwrite(str(HN / "images" / f"{stem}_hn{i:02d}_{k}.jpg"), img[y0:y0 + T, x0:x0 + T], [cv2.IMWRITE_JPEG_QUALITY, 95])
            (HN / "labels" / f"{stem}_hn{i:02d}_{k}.txt").write_text("\n".join(lines) + "\n", encoding="utf-8")
            brown += sum(s.startswith(f"{B5} ") for s in lines)
            k += 1
        n, used = n + k, used + (k > 0)
    cfg = yaml.safe_load((t31.DATA / "data.yaml").read_text(encoding="utf-8"))
    cfg.update({"path": str(HN), "train": [str(t31.DATA / "images"), str(HN / "images")]})
    (HN / "data.yaml").write_text(yaml.safe_dump(cfg, allow_unicode=True, sort_keys=False), encoding="utf-8")
    (HN / "done.txt").write_text(f"곳 {used} 조각 {n} 갈변 {brown}\n", encoding="utf-8")
    print(f"헷갈리는 정상: {used}곳 · 조각 {n}장 (같은 조각 안의 실제 갈변 {brown}개는 라벨 유지) → {HN}")


def train(keys):
    build()
    for key in keys:
        run, src, seed, hn = RUNS[key]
        weight = t31.registry.weight_path(run)
        if weight.exists():
            print(f"{run}: 이미 끝남")
            continue
        cond = {**t31.t22.v5.tb.BASELINE, **t31.t22.v5._B, "model_name": str(t31.registry.find_weight(src)), "imgsz": T, "batch": 4,
                "epochs": 10, "lr0": 0.0002, "warmup_epochs": 0, "seed": seed}   # 33번 2단계와 같은 값
        res = t31.train_detector(data_yaml=str((HN if hn else t31.DATA) / "data.yaml"), project=str(ROOT / "runs"), name=run, **cond)
        bad = {k: d for k, (ok, d) in t31.check_training(res).items() if not ok}
        if bad:
            sys.exit(f"{run} 실패: {bad}")
        weight.parent.mkdir(parents=True, exist_ok=True)
        t31.copy_weight(res["last"], weight)
        print(f"{run} 완료 {res['seconds'] // 60}분", flush=True)


def main():
    ap = argparse.ArgumentParser(description="갈변 전담 모델 오검출 줄이기")
    ap.add_argument("cmd", choices=["build", "train"])
    ap.add_argument("items", nargs="*")
    a = ap.parse_args()
    build() if a.cmd == "build" else train(a.items or ["exp141", "exp144", "exp142", "exp145", "exp143", "exp146"])


if __name__ == "__main__":
    main()
