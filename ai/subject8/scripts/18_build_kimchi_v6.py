"""Build kimchi_v6 as a separate dataset without modifying kimchi_v5.

Train 634 / Val 104 / Test 81 / Bridge 81 — 기준: docs/project/kimchi_v6_split.md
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

# G12 는 13:27:58 → 13:30:43 사이 165초 공백(세팅 교체, 이후 마른 잎 장면)에서 둘로 나눈다.
# 파일명 = 촬영 시각(yymmdd_HHMMSSffffff) 이라 이름순 = 촬영순.
G12_CUT = 25
g12 = sorted(old_bridge[old_bridge.capture_group.eq("G12")]["이미지 파일명"])
cut_gap = (pd.to_datetime(g12[G12_CUT][:13], format="%y%m%d_%H%M%S")
           - pd.to_datetime(g12[G12_CUT - 1][:13], format="%y%m%d_%H%M%S")).total_seconds()
assert cut_gap >= 150, f"G12 자르는 곳의 촬영 공백이 {cut_gap}초 — 기대 165초"
G12_LATE = set(g12[G12_CUT:])   # 50장 → Test


def assign(row):
    """v5 역할 → v6 역할 (docs/project/kimchi_v6_split.md 2장)"""
    source, group = row["split"], row["capture_group"]
    if source in ("train", "val"):
        return source                       # Train 558 · Val 104 그대로 (지난 실험과 같은 Val 로 비교)
    if source == "test":
        # 옛 Test 는 한 번 열람해 독립 평가가 아님 → G07 · G14 는 Train.
        # G00 6장은 파·고추(Class 6) 평가용 예외라 Test 에 남긴다 (v5 와 같은 블록)
        return "test" if group == "G00" else "train"
    if source == "bridge_holdout":
        # 강사 지침: Bridge 는 장비 연동 뒤 시험용으로 약 절반 보존.
        # Test ← G11 (갈변 7) + G12 후반 50장 / Bridge ← G10 + G12 전반 25장 + G00 6장 (파·고추 유지)
        if group == "G11" or (group == "G12" and row["이미지 파일명"] in G12_LATE):
            return "test"
        return "bridge_holdout"
    raise ValueError((source, group))

df["source_split_v5"] = df["split"]
df["split"] = df.apply(assign, axis=1)
df["dataset_version"] = "kimchi_v6"
expected = {"train": 634, "val": 104, "test": 81, "bridge_holdout": 81}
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

for split, count in (("train", 634), ("val", 104), ("test", 81)):
    images = list((OUT / "images" / split).glob("*.jpg"))
    labels = list((OUT / "labels" / split).glob("*.txt"))
    assert len(images) == count and len(labels) == count, (split, len(images), len(labels))
print("V6_BUILD_OK", actual)
print("v5 sources untouched; data/yolo_v6 is local and should not be committed.")
