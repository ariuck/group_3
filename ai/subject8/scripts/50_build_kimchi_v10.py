"""kimchi_v10 (최종 데이터) 만들기: 사진(data/yolo_v6/images) + 최종 라벨(data/labels_v10, Git 에 있음) → data/yolo_v10.

    .venv/bin/python scripts/50_build_kimchi_v10.py

이전 버전(v7~v9)을 거치지 않고 한 번에 만든다. 라벨이 어떻게 정해졌는지는 docs/project/kimchi_v10_decision_log.md.
결과: data/yolo_v10/{images,labels}/{train,val,test} (사진은 하드링크, Git 제외)
      configs/dataset_v10.yaml (학습: train · val) · configs/dataset_v10_test.yaml (최종 채점: + test)
"""
import os
import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
IMG, LBL, OUT = ROOT / "data" / "yolo_v6" / "images", ROOT / "data" / "labels_v10", ROOT / "data" / "yolo_v10"
COUNTS = {"train": 659, "val": 104, "test": 81}


def main():
    if OUT.exists():
        sys.exit(f"{OUT} 가 이미 있습니다. 다시 만들려면 먼저 지우세요.")
    for split, n in COUNTS.items():
        imgs = sorted((IMG / split).glob("*.jpg"))
        lbls = {p.stem for p in (LBL / split).glob("*.txt")}
        if len(imgs) != n or {p.stem for p in imgs} != lbls:
            sys.exit(f"{split}: 사진 {len(imgs)}장 · 라벨 {len(lbls)}개 (기대 {n}, 이름이 같아야 함)")
        for d in ("images", "labels"):
            (OUT / d / split).mkdir(parents=True)
        for p in imgs:
            try:
                os.link(p, OUT / "images" / split / p.name)
            except OSError:
                shutil.copy2(p, OUT / "images" / split / p.name)
            shutil.copy2(LBL / split / f"{p.stem}.txt", OUT / "labels" / split / f"{p.stem}.txt")
        b5 = sum(line.startswith("5 ") for f in (LBL / split).glob("*.txt") for line in f.read_text(encoding="utf-8").splitlines())
        print(f"{split} {n}장 · 갈변 {b5}")
    print("V10_BUILD_OK")


if __name__ == "__main__":
    main()
