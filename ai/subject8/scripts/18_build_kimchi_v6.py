"""kimchi_v6 데이터셋을 만든다. kimchi_v5 원본(data/yolo · data/bridge_holdout · manifests)은 바꾸지 않는다.

Train 659 / Val 104 / Test 81 / Bridge 56 — 기준: docs/project/kimchi_v6_split.md
결과: data/yolo_v6 (Git 제외) · manifests/*_v6.csv · configs/dataset_v6.yaml
"""
from pathlib import Path
import os
import shutil
import pandas as pd
import yaml

ROOT = Path(__file__).resolve().parents[1]
os.chdir(ROOT)
MAN, DATA = ROOT / "manifests", ROOT / "data"
OUT = DATA / "yolo_v6"
MASTER, BRIDGE = MAN / "split_manifest.csv", MAN / "bridge_holdout.csv"

assert MASTER.exists() and BRIDGE.exists(), "kimchi_v5 source manifests are required"
assert not OUT.exists(), f"{OUT} already exists; refusing to overwrite"
df = pd.read_csv(MASTER, encoding="utf-8-sig", dtype={"capture_group": str})
old_test, old_bridge = df[df.split.eq("test")], df[df.split.eq("bridge_holdout")]
assert len(old_test) == 82 and len(old_bridge) == 156
assert old_test.capture_group.eq("G00").sum() == 6
assert old_bridge.capture_group.eq("G00").sum() == 6
assert old_bridge.capture_group.eq("G12").sum() == 75
assert old_bridge.capture_group.isin(["G10", "G11"]).sum() == 75
assert set(old_bridge.capture_group.dropna().unique()) == {"G00", "G10", "G11", "G12"}

def assign(row):
    """v5 역할 → v6 역할. 촬영 묶음은 통째로 배정한다 (G00 만 v5 와 같은 블록 예외)."""
    source, group = row["split"], row["capture_group"]
    if source in ("train", "val"):
        return source                       # Train 558 · Val 104 유지
    if source == "test":
        return "test" if group == "G00" else "train"         # G07 · G14 → Train, G00 6장 → Test
    if source == "bridge_holdout":
        return {"G11": "train", "G12": "test"}.get(group, "bridge_holdout")   # G10 · G00 6장 → Bridge
    raise ValueError((source, group))

df["source_split_v5"] = df["split"]
df["split"] = df.apply(assign, axis=1)
df["dataset_version"] = "kimchi_v6"
expected = {"train": 659, "val": 104, "test": 81, "bridge_holdout": 56}
actual = df.split.value_counts().to_dict()
assert actual == expected, actual

def source_dirs(row):
    if row["source_split_v5"] in ("train", "val", "test"):
        s = row["source_split_v5"]
        return DATA / "yolo" / "images" / s, DATA / "yolo" / "labels" / s
    return DATA / "bridge_holdout" / "images", DATA / "bridge_holdout" / "labels"

for split in ("train", "val", "test"):
    (OUT / "images" / split).mkdir(parents=True, exist_ok=False)
    (OUT / "labels" / split).mkdir(parents=True, exist_ok=False)

for row in df[df.split.isin(["train", "val", "test"])].to_dict("records"):
    image_dir, label_dir = source_dirs(row)
    image_name, label_name = str(row["이미지 파일명"]), str(row["라벨(TXT) 파일명"])
    image_src, label_src = image_dir / image_name, label_dir / label_name
    if not image_src.is_file() or not label_src.is_file():
        raise FileNotFoundError((image_src, label_src))
    shutil.copy2(image_src, OUT / "images" / row["split"] / image_name)
    shutil.copy2(label_src, OUT / "labels" / row["split"] / label_name)

for split in ("train", "val", "test", "bridge_holdout"):
    df[df.split.eq(split)].to_csv(MAN / f"{split}_v6.csv", index=False, encoding="utf-8-sig")
df.to_csv(MAN / "split_manifest_v6.csv", index=False, encoding="utf-8-sig")

names = {0:"leaf_paper", 1:"plastic_stone_metal", 2:"branch", 3:"insect",
         4:"rubber_glove_unused", 5:"disease_browning", 6:"green_onion_pepper"}
config = {"path":"data/yolo_v6", "train":"images/train", "val":"images/val",
          "test":"images/test", "names":names}
with (ROOT / "configs" / "dataset_v6.yaml").open("w", encoding="utf-8") as f:
    yaml.safe_dump(config, f, allow_unicode=True, sort_keys=False)

for split, count in (("train", 659), ("val", 104), ("test", 81)):
    images = list((OUT / "images" / split).glob("*.jpg"))
    labels = list((OUT / "labels" / split).glob("*.txt"))
    assert len(images) == count and len(labels) == count, (split, len(images), len(labels))
print("V6_BUILD_OK", actual)
print("v5 sources untouched; data/yolo_v6 is local and should not be committed.")
