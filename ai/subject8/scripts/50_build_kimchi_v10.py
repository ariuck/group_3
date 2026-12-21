"""kimchi_v10 (최종 데이터) 만들기: 원본 사진(data/yolo · data/bridge_holdout) + 최종 라벨(data/labels_v10, Git 에 있음) → data/yolo_v10.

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
LBL, OUT = ROOT / "data" / "labels_v10", ROOT / "data" / "yolo_v10"
PHOTOS = {p.stem: p for d in ("yolo/images/train", "yolo/images/val", "yolo/images/test", "bridge_holdout/images")
          for p in (ROOT / "data" / d).glob("*.jpg")}   # 원본 사진 (kimchi_v5) — v6 이후는 사진은 같고 나눔 · 라벨만 바뀜
COUNTS = {"train": 659, "val": 104, "test": 81}


def main():
    if OUT.exists():
        sys.exit(f"{OUT} 가 이미 있습니다. 다시 만들려면 먼저 지우세요.")
    for split, n in COUNTS.items():
        lbls = sorted(p.stem for p in (LBL / split).glob("*.txt"))
        missing = [s for s in lbls if s not in PHOTOS]
        if len(lbls) != n or missing:
            sys.exit(f"{split}: 라벨 {len(lbls)}개 (기대 {n}) · 원본 사진 없음 {len(missing)}장")
        imgs = [PHOTOS[s] for s in lbls]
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
