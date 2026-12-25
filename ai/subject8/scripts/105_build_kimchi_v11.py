"""kimchi_v11 데이터 폴더를 만든다: 사진 · 분할 · 이물 라벨은 v10 그대로, 갈변만 manifests/kimchi_v11/browning_labels.csv 로 바꾼다.

    .venv/bin/python scripts/105_build_kimchi_v11.py   → data/yolo_v11 (사진은 v10 과 같은 파일을 가리킨다)
크기 제한은 두지 않는다('갈변'과 '10px 미만' 모두 갈변). '애매' · '겹침'은 넣지 않는다.
"""
import csv
import os
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
SRC, OUT, W, H = ROOT / "data/yolo_v10", ROOT / "data/yolo_v11", 4848, 2704
new = {}
for r in csv.DictReader(open(ROOT / "manifests/kimchi_v11/browning_labels.csv", encoding="utf-8-sig")):
    if r["label"] in ("갈변", "10px 미만"):
        x1, y1, x2, y2 = (float(r[k]) for k in ("x1", "y1", "x2", "y2"))
        new.setdefault(r["stem"], []).append(f"5 {(x1 + x2) / 2 / W:.6f} {(y1 + y2) / 2 / H:.6f} {(x2 - x1) / W:.6f} {(y2 - y1) / H:.6f}")
for sp in ("train", "val", "test"):
    (OUT / "images" / sp).mkdir(parents=True, exist_ok=True), (OUT / "labels" / sp).mkdir(parents=True, exist_ok=True)
    n = b = 0
    for p in sorted((SRC / "images" / sp).glob("*.jpg")):
        dst = OUT / "images" / sp / p.name
        if not dst.exists():
            os.link(p, dst)
        old = [t for t in (SRC / "labels" / sp / f"{p.stem}.txt").read_text().splitlines() if t.strip() and not t.startswith("5 ")]
        (OUT / "labels" / sp / f"{p.stem}.txt").write_text("\n".join(old + new.get(p.stem, [])) + "\n")
        n, b = n + 1, b + len(new.get(p.stem, []))
    print(sp, "사진", n, "갈변", b)
names = {0: "leaf_paper", 1: "plastic_stone_metal", 2: "branch", 3: "insect", 4: "rubber_glove_unused", 5: "disease_browning", 6: "green_onion_pepper"}
(OUT / "data.yaml").write_text(yaml.safe_dump({"path": str(OUT), "train": "images/train", "val": "images/val", "test": "images/test", "names": names}, sort_keys=False))
