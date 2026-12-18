"""정상 조각 오검출 (Val, 학습 없음): 이물이 없는 배추 조각에서 이물을 잘못 띄우는지 센다.

900장에는 정상 사진이 없어, Val 사진의 이물 없는 부분(1616×1352)을 6개씩 이어 원본 크기로 만든다 (src/normal_crops.py).
교과 7 라벨에 있던 작은 갈변을 지운 사진은 뺀다. 조각이 적고 사람이 하나씩 확인한 정상이 아니므로 참고용이다.

    .venv/bin/python scripts/30_normal_false_alarm_v6.py exp105_v6_cp2_ftsyn50_seed123 ...

결과 → reports/06_browning/val_normal_metrics.csv (같은 실행은 새 값으로 바꾼다)
"""
import argparse
import csv
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
os.chdir(ROOT)
from src import registry  # noqa: E402
from src.normal_crops import CH, CW, build_normal  # noqa: E402

OUT = ROOT / "reports" / "06_browning" / "val_normal_metrics.csv"
CONF = 0.50  # 서비스 판정 기준
Y = ROOT / "data" / "yolo_v6"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("runs", nargs="+")
    a = ap.parse_args()
    from ultralytics import YOLO
    images = build_normal(Y / "images" / "val", Y / "labels" / "val", ROOT.parent / "subject7" / "data" / "final" / "labels",
                          ROOT / "data" / "yolo_v6_aug" / "normal_val")
    rows = []
    for run in a.runs:
        model = YOLO(str(registry.find_weight(run)))
        cells, boxes, browning = set(), 0, 0
        for i, p in enumerate(images):
            r = model.predict(str(p), imgsz=2240, conf=CONF, verbose=False)[0]
            for (x0, y0, x1, y1), c in zip(r.boxes.xyxy.tolist(), r.boxes.cls.tolist()):
                cells.add((i, int((x0 + x1) / 2 // CW), int((y0 + y1) / 2 // CH)))
                boxes += 1
                browning += int(c) == 5
        n = len(images) * 6
        rows.append({"run": run, "conf": CONF, "crops": n, "crops_with_false": len(cells), "false_rate": round(len(cells) / n, 4),
                     "false_boxes": boxes, "false_browning": browning})
        print(rows[-1], flush=True)
    old = []
    if OUT.is_file():
        with OUT.open(encoding="utf-8") as f:
            old = [r for r in csv.DictReader(f) if r["run"] not in set(a.runs)]
    with OUT.open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(old + rows)


if __name__ == "__main__":
    main()
