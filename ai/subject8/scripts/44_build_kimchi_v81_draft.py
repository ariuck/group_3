"""kimchi_v81 (임시 초안) = kimchi_v8 + v8 전담 모델이 찾은 Train 갈변 후보 중 Claude 1차 판정이 '갈변'인 곳. Val · Test 는 v8 그대로.

    .venv/bin/python scripts/44_build_kimchi_v81_draft.py

목적: 사람 판정(v9) 전에, Train 라벨을 더하는 효과만 같은 v8 Val 로 미리 본다 (exp275~283, 번호 임시).
v81 은 공식 Dataset 이 아니다. 사람 판정이 끝나면 v9 로 다시 만들고 v81 결과는 참고로만 쓴다.
후보 · 판정: reports/06_browning/label_candidates_v8.csv (claude 열). 결과: data/yolo_v81 (Git 제외, 사진은 하드링크) · configs/dataset_v81.yaml
"""
import csv
import os
import shutil
import sys
from collections import Counter
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
V8, OUT = ROOT / "data" / "yolo_v8", ROOT / "data" / "yolo_v81"
CAND = ROOT / "reports" / "06_browning" / "label_candidates_v8.csv"
W, H, BROWNING = 4848, 2704, 5


def main():
    if OUT.exists():
        sys.exit(f"{OUT} 가 이미 있습니다. 다시 만들려면 먼저 지우세요.")
    add = {}
    with CAND.open(encoding="utf-8-sig") as f:
        for r in csv.DictReader(f):
            if r["split"] == "train" and r["claude"] == "갈변" and not r["earlier"]:
                x1, y1, x2, y2 = (float(r[k]) for k in ("x1", "y1", "x2", "y2"))
                add.setdefault(r["stem"], []).append(f"{BROWNING} {(x1 + x2) / 2 / W:.6f} {(y1 + y2) / 2 / H:.6f} {(x2 - x1) / W:.6f} {(y2 - y1) / H:.6f}")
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
            lines = [s for s in f.read_text(encoding="utf-8").splitlines() if s.strip()]
            if split == "train":
                lines += add.pop(f.stem, [])
            n[split, "b5"] += sum(s.split()[0] == str(BROWNING) for s in lines)
            n[split] += 1
            (OUT / "labels" / split / f.name).write_text("\n".join(lines) + "\n", encoding="utf-8")
    if add:
        sys.exit(f"Train 에 없는 사진: {list(add)}")
    cfg = yaml.safe_load((ROOT / "configs" / "dataset_v8.yaml").read_text(encoding="utf-8"))
    cfg["path"] = "data/yolo_v81"
    (ROOT / "configs" / "dataset_v81.yaml").write_text(yaml.safe_dump(cfg, allow_unicode=True, sort_keys=False), encoding="utf-8")
    print(f"train {n['train']}장 갈변 {n['train', 'b5']} · val {n['val']}장 갈변 {n['val', 'b5']}")
    print("V81_BUILD_OK")


if __name__ == "__main__":
    main()
