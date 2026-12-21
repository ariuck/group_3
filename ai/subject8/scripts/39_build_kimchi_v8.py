"""kimchi_v8 = kimchi_v7 에 v7 모델이 찾은 갈변 후보 중 사람이 맞다고 한 곳을 더한 것. 사진 · 분할은 v6 · v7 과 같다.

    .venv/bin/python scripts/39_build_kimchi_v8.py

고친 내용: manifests/label_changes_v8.csv (원본 픽셀 좌표). 후보와 판정: reports/06_browning/label_candidates_v7.csv
결과: data/yolo_v8 (Git 제외, 사진은 하드링크) · configs/dataset_v8.yaml · 바뀐 라벨 파일 data/label_fixes/kimchi_v8/{train,val}/
data/yolo_v7 이 먼저 있어야 한다 (scripts/35_build_kimchi_v7.py). v7 폴더는 바꾸지 않는다. Test · Bridge 는 넣지 않는다.
"""
import csv
import importlib.util
import os
import shutil
import sys
from collections import Counter, defaultdict
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
_spec = importlib.util.spec_from_file_location("build_v7", ROOT / "scripts" / "35_build_kimchi_v7.py")
b7 = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(b7)
V7, OUT = ROOT / "data" / "yolo_v7", ROOT / "data" / "yolo_v8"
CHANGES = ROOT / "manifests" / "label_changes_v8.csv"
FIXES = ROOT / "data" / "label_fixes" / "kimchi_v8"


def main():
    if OUT.exists():
        sys.exit(f"{OUT} 가 이미 있습니다. 다시 만들려면 먼저 지우세요.")
    if not (V7 / "labels" / "val").is_dir():
        sys.exit("data/yolo_v7 가 없습니다. scripts/35_build_kimchi_v7.py 를 먼저 실행하세요.")
    todo = defaultdict(list)
    with CHANGES.open(encoding="utf-8-sig") as f:
        for r in csv.DictReader(f):
            todo[(r["split"], r["stem"])].append(r)
    for split, n in (("train", 659), ("val", 104)):
        files = sorted((V7 / "labels" / split).glob("*.txt"))
        assert len(files) == n, (split, len(files))
        for d in ("images", "labels"):
            (OUT / d / split).mkdir(parents=True)
        # FIXES 전체를 지우면 안 된다: FIXES/test 는 scripts/42 가 만든 Test 라벨 (Git 에 있음)
        shutil.rmtree(FIXES / split, ignore_errors=True)
        (FIXES / split).mkdir(parents=True)
        old, new = Counter(), Counter()
        for f in files:
            img = V7 / "images" / split / f"{f.stem}.jpg"
            try:
                os.link(img, OUT / "images" / split / img.name)
            except OSError:
                shutil.copy2(img, OUT / "images" / split / img.name)
            a = [s for s in f.read_text(encoding="utf-8").splitlines() if s.strip()]
            ch = todo.pop((split, f.stem), [])
            b = b7.apply_changes(a, ch)
            text = "\n".join(b) + "\n"
            (OUT / "labels" / split / f.name).write_text(text, encoding="utf-8")
            if ch:
                (FIXES / split / f.name).write_text(text, encoding="utf-8")
            old.update(int(s.split()[0]) for s in a)
            new.update(int(s.split()[0]) for s in b)
        print(split, n, "장 · 바뀐 Class 박스 수:", {k: f"{old[k]} → {new[k]}" for k in sorted(new) if old[k] != new[k]})
    if todo:
        sys.exit(f"Train · Val 에 없는 사진: {list(todo)}")
    cfg = yaml.safe_load((ROOT / "configs" / "dataset_v7.yaml").read_text(encoding="utf-8"))
    cfg["path"] = "data/yolo_v8"
    (ROOT / "configs" / "dataset_v8.yaml").write_text(yaml.safe_dump(cfg, allow_unicode=True, sort_keys=False), encoding="utf-8")
    print("V8_BUILD_OK")


if __name__ == "__main__":
    main()
