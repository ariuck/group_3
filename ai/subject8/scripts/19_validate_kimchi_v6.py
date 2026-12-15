"""Validate kimchi_v6 files, split policy, labels, near-duplicates and Ultralytics YAML.

검사 (docs/project/kimchi_v6_split.md 6장):
  1. 역할별 장수 · 묶음 배정 (G00 만 예외, G12 는 Test · Bridge 사이에서만 나뉨)
  2. 이미지-라벨 짝 · 라벨 형식 · 좌표 범위 · 완전 중복(sha256)
  3. 근사 중복 — v5 기준과 같은 dHash 256bit 거리 <= 40, 역할이 다른 모든 쌍 (Bridge 포함 900장)
  4. 평가 역할(Test · Bridge) 사진과 Train 의 최근접 촬영 간격
"""
from pathlib import Path
from collections import Counter
import hashlib
import os
import numpy as np
import pandas as pd
from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
os.chdir(ROOT)
DATA, MAN = ROOT / "data" / "yolo_v6", ROOT / "manifests"
m = pd.read_csv(MAN / "split_manifest_v6.csv", encoding="utf-8-sig", dtype={"capture_group": str})
expected = {"train": 634, "val": 104, "test": 81, "bridge_holdout": 81}
assert m.split.value_counts().to_dict() == expected, m.split.value_counts().to_dict()
assert len(m) == 900

# 1. 묶음 배정: 평가 역할과 Train 이 같은 묶음을 쓰는 곳은 G00 하나
groups = m.groupby("capture_group").split.agg(lambda s: set(s))
for g, roles in groups.items():
    if g == "G00":
        assert roles == {"train", "val", "test", "bridge_holdout"}, roles
    elif g == "G12":
        assert roles == {"test", "bridge_holdout"}, roles      # 평가 역할 둘 사이에서만 나눔 (학습 누수 아님)
    else:
        assert len(roles) == 1, (g, roles)
assert len(m[m.split.eq("test") & m.capture_group.eq("G11")]) == 25
assert len(m[m.split.eq("test") & m.capture_group.eq("G12")]) == 50
assert len(m[m.split.eq("test") & m.capture_group.eq("G00") & m.source_split_v5.eq("test")]) == 6
assert len(m[m.split.eq("bridge_holdout") & m.capture_group.eq("G10")]) == 50
assert len(m[m.split.eq("bridge_holdout") & m.capture_group.eq("G12")]) == 25
assert len(m[m.split.eq("bridge_holdout") & m.capture_group.eq("G00") & m.source_split_v5.eq("bridge_holdout")]) == 6
assert len(m[m.split.eq("train") & m.source_split_v5.eq("test")]) == 76
assert len(m[m.split.eq("val") & m.source_split_v5.eq("val")]) == 104
assert not len(m[m.split.eq("bridge_holdout") & ~m.source_split_v5.eq("bridge_holdout")]), "Bridge 에 열람한 사진이 들어가면 안 됨"


def image_path(row):
    s = row["split"]
    if s in ("train", "val", "test"):
        return DATA / "images" / s / row["이미지 파일명"]
    return ROOT / "data" / "bridge_holdout" / "images" / row["이미지 파일명"]


# 2. 파일 · 라벨
seen_hash = {}
for split, count in (("train", 634), ("val", 104), ("test", 81)):
    images = sorted((DATA / "images" / split).glob("*.jpg"))
    labels = sorted((DATA / "labels" / split).glob("*.txt"))
    assert len(images) == count and len(labels) == count, (split, len(images), len(labels))
    assert {p.stem for p in images} == {p.stem for p in labels}, split
    assert {p.name for p in images} == set(m[m.split.eq(split)]["이미지 파일명"]), split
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


# 3. 근사 중복 (dHash 256bit) — 역할이 다른 모든 쌍
def dhash(p):
    with Image.open(p) as im:
        a = np.asarray(im.convert("L").resize((17, 16), Image.LANCZOS), dtype=np.int16)
    return (a[:, 1:] > a[:, :-1]).flatten()


rows = m.to_dict("records")
H = np.array([dhash(image_path(r)) for r in rows])
roles = np.array([r["split"] for r in rows])
D = (H[:, None, :] != H[None, :, :]).sum(-1)
iu = np.triu_indices(len(rows), 1)
cross = int(((roles[iu[0]] != roles[iu[1]]) & (D[iu] <= 40)).sum())
assert cross == 0, f"역할 사이 근사 중복 {cross}쌍"
print("near-duplicate pairs across roles (dHash<=40): 0 ·",
      "min test-train", int(D[np.ix_(roles == "test", roles == "train")].min()),
      "· min bridge-train", int(D[np.ix_(roles == "bridge_holdout", roles == "train")].min()),
      "· min test-bridge", int(D[np.ix_(roles == "test", roles == "bridge_holdout")].min()))

# 4. 촬영 간격 (평가 역할 ↔ Train 최근접)
m["ts"] = pd.to_datetime(m["이미지 파일명"].str[:13], format="%y%m%d_%H%M%S")
train_ts = m[m.split.eq("train")].ts
for (split, g), sub in m[m.split.isin(["test", "bridge_holdout"])].groupby(["split", "capture_group"]):
    gap = min((train_ts - t).abs().min().total_seconds() for t in sub.ts)
    note = " (G00 예외 — 파·고추)" if g == "G00" else ""
    assert g == "G00" or gap > 300, (split, g, gap)
    print(f"  {split}/{g}: {len(sub)} images, nearest train shot {gap:.0f}s{note}")

from ultralytics.data.utils import check_det_dataset
checked = check_det_dataset(str(ROOT / "configs" / "dataset_v6.yaml"))
assert checked["nc"] == 7 and len(checked["names"]) == 7
print("V6_VALIDATION_OK: roles, groups, image-label pairs, label ranges, exact + near duplicate scan, shot gaps, YAML")
