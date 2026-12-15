"""Validate kimchi_v6 files, split policy, labels, and Ultralytics YAML."""
from pathlib import Path
from collections import Counter
import hashlib
import os
import pandas as pd
from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
os.chdir(ROOT)
DATA, MAN = ROOT / "data" / "yolo_v6", ROOT / "manifests"
m = pd.read_csv(MAN / "split_manifest_v6.csv", encoding="utf-8-sig", dtype={"capture_group": str})
expected = {"train": 634, "val": 104, "test": 87, "bridge_holdout": 75}
assert m.split.value_counts().to_dict() == expected
assert len(m) == 900
assert len(m[m.split.eq("test") & m.capture_group.eq("G12")]) == 75
assert len(m[m.split.eq("test") & m.capture_group.eq("G00")]) == 12
assert len(m[m.split.eq("bridge_holdout") & m.capture_group.isin(["G10", "G11"])]) == 75
assert len(m[m.split.eq("train") & m.source_split_v5.eq("test")]) == 76
assert len(m[m.split.eq("val") & m.source_split_v5.eq("val")]) == 104

seen_hash = {}
for split, count in (("train", 634), ("val", 104), ("test", 87)):
    images = sorted((DATA / "images" / split).glob("*.jpg"))
    labels = sorted((DATA / "labels" / split).glob("*.txt"))
    assert len(images) == count and len(labels) == count, (split, len(images), len(labels))
    assert {p.stem for p in images} == {p.stem for p in labels}, split
    class_counts, brown_sizes = Counter(), []
    for image in images:
        digest = hashlib.sha256(image.read_bytes()).hexdigest()
        assert digest not in seen_hash, (image, seen_hash.get(digest))
        seen_hash[digest] = f"{split}/{image.name}"
    for label in labels:
        for line in label.read_text(encoding="utf-8").splitlines():
            if not line.strip():
                continue
            parts = line.split()
            assert len(parts) == 5, (label, line)
            cls = int(parts[0])
            x, y, w, h = map(float, parts[1:])
            assert 0 <= cls <= 6 and all(0 <= v <= 1 for v in (x, y, w, h)), (label, line)
            class_counts[cls] += 1
            if cls == 5:
                with Image.open(DATA / "images" / split / f"{label.stem}.jpg") as im:
                    brown_sizes.append((w * im.width, h * im.height))
    small = sum(max(w, h) < 100 for w, h in brown_sizes)
    print(split, "images", len(images), "class_counts", dict(sorted(class_counts.items())),
          "brown_boxes", len(brown_sizes), "small_brown_lt100px", small)

from ultralytics.data.utils import check_det_dataset
checked = check_det_dataset(str(ROOT / "configs" / "dataset_v6.yaml"))
assert checked["nc"] == 7 and len(checked["names"]) == 7
print("V6_VALIDATION_OK: image-label pairs, label ranges, exact duplicate scan, YAML")
