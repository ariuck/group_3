"""kimchi_v7 = kimchi_v6 와 같은 사진 · 같은 분할, 라벨만 보정한 Train 659 · Val 104.

    .venv/bin/python scripts/35_build_kimchi_v7.py

고친 내용: manifests/label_changes_v7.csv (원본 픽셀 좌표. 2026-12-17 지혜성 확인, 팀 확인 필요)
    add    라벨이 없던 곳에 박스 추가        class  이미 있던 박스의 Class 만 변경
결과: data/yolo_v7 (Git 제외, 사진은 v6 의 하드링크라 용량이 늘지 않음) · configs/dataset_v7.yaml
Test 81장 · Bridge 56장은 아직 같은 기준으로 검수하지 않아 v7 에 넣지 않는다. v6 폴더는 바꾸지 않는다.
"""
import csv
import os
import shutil
import sys
from collections import Counter, defaultdict
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
V6, OUT = ROOT / "data" / "yolo_v6", ROOT / "data" / "yolo_v7"
CHANGES = ROOT / "manifests" / "label_changes_v7.csv"
VAL_ORIGINAL = ROOT / "data" / "label_backup" / "val_v6_original"   # 34 번으로 v6 Val 을 보정해 둔 PC 에서만 있다
W, H = 4848, 2704


def apply_changes(lines, changes):
    lines = list(lines)
    for c in changes:
        x1, y1, x2, y2 = (float(c[k]) for k in ("x1", "y1", "x2", "y2"))
        if not (0 <= x1 < x2 <= W and 0 <= y1 < y2 <= H):
            sys.exit(f"박스가 사진 밖입니다: {c}")
        if c["action"] == "add":
            lines.append(f"{c['class_id']} {(x1 + x2) / 2 / W:.10f} {(y1 + y2) / 2 / H:.10f} {(x2 - x1) / W:.10f} {(y2 - y1) / H:.10f}")
            continue
        cx, cy = (x1 + x2) / 2 / W, (y1 + y2) / 2 / H   # 가운데가 같은 자리(3px 안)인 박스 하나를 찾는다
        hit = [i for i, s in enumerate(lines) if abs(float(s.split()[1]) - cx) * W < 3 and abs(float(s.split()[2]) - cy) * H < 3]
        if len(hit) != 1:
            sys.exit(f"Class 를 바꿀 박스를 하나로 정할 수 없습니다: {c}")
        lines[hit[0]] = " ".join([c["class_id"], *lines[hit[0]].split()[1:]])
    return lines


def main():
    if OUT.exists():
        sys.exit(f"{OUT} 가 이미 있습니다. 다시 만들려면 먼저 지우세요.")
    todo = defaultdict(list)
    with CHANGES.open(encoding="utf-8-sig") as f:
        for r in csv.DictReader(f):
            todo[(r["split"], r["stem"])].append(r)
    for split, n in (("train", 659), ("val", 104)):
        src = VAL_ORIGINAL if split == "val" and VAL_ORIGINAL.is_dir() else V6 / "labels" / split
        files = sorted(src.glob("*.txt"))
        assert len(files) == n, (split, len(files))
        for d in ("images", "labels"):
            (OUT / d / split).mkdir(parents=True)
        old, new = Counter(), Counter()
        for f in files:
            img = V6 / "images" / split / f"{f.stem}.jpg"
            try:
                os.link(img, OUT / "images" / split / img.name)
            except OSError:
                shutil.copy2(img, OUT / "images" / split / img.name)
            a = [s for s in f.read_text(encoding="utf-8").splitlines() if s.strip()]
            b = apply_changes(a, todo.pop((split, f.stem), []))
            (OUT / "labels" / split / f.name).write_text("\n".join(b) + "\n", encoding="utf-8")
            old.update(int(s.split()[0]) for s in a)
            new.update(int(s.split()[0]) for s in b)
        print(split, n, "장 · 바뀐 Class 박스 수:", {k: f"{old[k]} → {new[k]}" for k in sorted(new) if old[k] != new[k]})
    if todo:
        sys.exit(f"Train · Val 에 없는 사진: {list(todo)}")
    cfg = yaml.safe_load((ROOT / "configs" / "dataset_v6.yaml").read_text(encoding="utf-8"))
    cfg.pop("test", None)
    cfg["path"] = "data/yolo_v7"
    (ROOT / "configs" / "dataset_v7.yaml").write_text(yaml.safe_dump(cfg, allow_unicode=True, sort_keys=False), encoding="utf-8")
    print("V7_BUILD_OK")


if __name__ == "__main__":
    main()
