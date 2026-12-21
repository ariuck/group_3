"""kimchi_v10 = kimchi_v9 + 라벨 최종 점검(scripts/48)에서 사람이 갈변으로 판정한 48곳 (Train 40 · Val 8) + 나뭇가지 4 · 잎/종이 1 라벨을 갈변으로 (RELABEL). Test 는 바꾸지 않는다.

    .venv/bin/python scripts/50_build_kimchi_v10.py

판정: reports/06_browning/label_check_v9/candidates.csv 의 decision 열 (2026-12-21). 후보는 석범 조합 A 전담(exp236~238) + 우리 전담(exp269~271) 6개로 찾았다.
두 모델 가족이 모두 찾은 곳 + 아주 확신한 곳만 사람이 보고 모두 갈변으로 판정. 한쪽만 약하게 찾은 156곳은 넣지 않음 (Test 검수 때 애매한 곳을 뺀 것과 같은 기준). 다른 Class 는 그대로.
결과: data/yolo_v10 (Git 제외, 사진은 하드링크) · configs/dataset_v10.yaml
"""
import csv
import os
import shutil
import sys
from collections import Counter
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
V8, OUT = ROOT / "data" / "yolo_v9", ROOT / "data" / "yolo_v10"
CAND = ROOT / "reports" / "06_browning" / "label_check_v9" / "candidates.csv"
W, H, BROWNING = 4848, 2704, 5


# 기존 라벨 Class 바꾸기 (scripts/48 '못찾음' 중 사람이 "갈변처럼 생겼다"고 한 곳, 2026-12-21): (split, stem, x1, y1, x2, y2) → 갈변
RELABEL = [("train", "250410_181519426889", 2220, 1221, 2235, 1235),   # 나뭇가지 → 갈변
           ("train", "250410_181608031071", 3227, 825, 3240, 838),     # 나뭇가지 → 갈변
           ("train", "250410_182048797815", 3073, 905, 3085, 921),     # 나뭇가지 → 갈변
           ("train", "250410_182427975624", 2489, 1010, 2502, 1023),   # 나뭇가지 → 갈변
           ("train", "250411_110621247330", 1315, 2106, 1335, 2127)]   # 잎/종이 → 갈변
DONE = set()


def relabel(split, stem, line):
    c, cx, cy, w, h = line.split()[:5]
    for i, (s, st, x1, y1, x2, y2) in enumerate(RELABEL):
        if s == split and st == stem and abs(float(cx) * W - (x1 + x2) / 2) <= 3 and abs(float(cy) * H - (y1 + y2) / 2) <= 3:
            DONE.add(i)
            return " ".join([str(BROWNING), cx, cy, w, h])
    return line


def main():
    if OUT.exists():
        sys.exit(f"{OUT} 가 이미 있습니다. 다시 만들려면 먼저 지우세요.")
    add = {}
    with CAND.open(encoding="utf-8-sig") as f:
        for r in csv.DictReader(f):
            if r["class"] == "갈변" and r["decision"].startswith("갈변"):
                x1, y1, x2, y2 = (float(r[k]) for k in ("x1", "y1", "x2", "y2"))
                add.setdefault((r["split"], r["stem"]), []).append(f"{BROWNING} {(x1 + x2) / 2 / W:.6f} {(y1 + y2) / 2 / H:.6f} {(x2 - x1) / W:.6f} {(y2 - y1) / H:.6f}")
    n = Counter()
    for split in ("train", "val"):
        for d in ("images", "labels"):
            (OUT / d / split).mkdir(parents=True)
        for f in sorted((V8 / "labels" / split).glob("*.txt")):
            img = V8 / "images" / split / f"{f.stem}.jpg"
            try:
                os.link(img, OUT / "images" / split / img.name)
            except OSError:
                shutil.copy2(img, OUT / "images" / split / img.name)
            lines = [relabel(split, f.stem, s) for s in f.read_text(encoding="utf-8").splitlines() if s.strip()]
            lines += add.pop((split, f.stem), [])
            n[split, "b5"] += sum(s.split()[0] == str(BROWNING) for s in lines)
            n[split] += 1
            (OUT / "labels" / split / f.name).write_text("\n".join(lines) + "\n", encoding="utf-8")
    if add:
        sys.exit(f"없는 사진: {list(add)}")
    if len(DONE) != len(RELABEL):
        sys.exit(f"Class 를 바꿀 라벨을 못 찾음: {[RELABEL[i] for i in range(len(RELABEL)) if i not in DONE]}")
    cfg = yaml.safe_load((ROOT / "configs" / "dataset_v9.yaml").read_text(encoding="utf-8"))
    cfg["path"] = "data/yolo_v10"
    (ROOT / "configs" / "dataset_v10.yaml").write_text(yaml.safe_dump(cfg, allow_unicode=True, sort_keys=False), encoding="utf-8")
    print(f"train {n['train']}장 갈변 {n['train', 'b5']} · val {n['val']}장 갈변 {n['val', 'b5']}")
    print("V10_BUILD_OK")


if __name__ == "__main__":
    main()
