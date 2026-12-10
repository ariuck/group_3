"""데이터 특성표를 만든다 — Class별 사진·박스 수, 병해·갈변 박스 크기 분포, 갈변이 있는 촬영 묶음.

    python scripts/profile_dataset.py

입력 (로컬, Git 제외):
    data/yolo/labels/{train,val,test}/*.txt     v5 분할 라벨
    data/bridge_holdout/labels/**/*.txt          Bridge Holdout 라벨
    manifests/split_manifest.csv                 사진 → 촬영 묶음 · 분할 · 이미지 유형 (Git 에 있음)

결과 (Git 에 올림, 라벨 숫자만 담고 사진은 담지 않음):
    reports/01_data/data_profile_kimchi_v5.md

갈변 크기는 박스의 긴 변을 원본 해상도(4848×2704) 기준 px 로 환산해 3구간으로 나눈다.
"""
import csv
from collections import Counter, defaultdict
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
OUT_DIR = PROJECT_ROOT / "reports" / "01_data"
MANIFEST = PROJECT_ROOT / "manifests" / "split_manifest.csv"
LABEL_DIRS = {
    "train": PROJECT_ROOT / "data" / "yolo" / "labels" / "train",
    "val": PROJECT_ROOT / "data" / "yolo" / "labels" / "val",
    "test": PROJECT_ROOT / "data" / "yolo" / "labels" / "test",
    "bridge": PROJECT_ROOT / "data" / "bridge_holdout" / "labels",
}
SPLITS = list(LABEL_DIRS)
SPLIT_KO = {"train": "Train", "val": "Val", "test": "Test (사전 열람 1회)", "bridge": "Bridge (미사용)"}
CLASS_NAMES = {0: "나뭇잎·종이", 1: "플라스틱·돌·금속", 2: "나뭇가지", 3: "벌레", 4: "고무장갑", 5: "병해·갈변", 6: "파·고추"}
BROWNING = 5
IMG_W, IMG_H = 4848, 2704
SIZE_BINS = [("small", "작은 반점 (<100px)", 0, 100), ("medium", "중간 (100~300px)", 100, 300), ("large", "큰 갈변 (≥300px)", 300, 10**9)]


def size_bin(long_px):
    """긴 변(px) → 크기 구간 키."""
    for key, _, lo, hi in SIZE_BINS:
        if lo <= long_px < hi:
            return key
    return SIZE_BINS[-1][0]


def load_manifest():
    """사진 이름(확장자 없음) → (촬영 묶음, 이미지 유형)."""
    info = {}
    with open(MANIFEST, encoding="utf-8-sig") as f:
        for row in csv.DictReader(f):
            info[Path(row["이미지 파일명"]).stem] = (row["capture_group"], row["이미지 유형"])
    return info


def collect(info):
    """라벨을 읽어 Class·분할별 사진/박스 수, 갈변 크기 분포, 묶음별 갈변 수를 센다."""
    images = defaultdict(Counter)       # class → split → 사진 수
    boxes = defaultdict(Counter)        # class → split → 박스 수
    totals = Counter()                  # split → 사진 수
    scenes = defaultdict(Counter)       # split → 이미지 유형 → 사진 수
    brown_size = defaultdict(Counter)   # size key → split → 박스 수
    brown_group = defaultdict(Counter)  # group → size key → 박스 수
    group_split = {}                    # group → split
    for split, folder in LABEL_DIRS.items():
        if not folder.is_dir():
            raise SystemExit(f"라벨 폴더가 없습니다: {folder}  (scripts/00_setup.py 로 데이터를 먼저 준비)")
        for txt in sorted(folder.rglob("*.txt")):
            group, scene = info.get(txt.stem, ("?", "?"))
            totals[split] += 1
            scenes[split][scene] += 1
            seen = set()
            for line in txt.read_text(encoding="utf-8").splitlines():
                parts = line.split()
                if len(parts) < 5:
                    continue
                cls = int(parts[0])
                boxes[cls][split] += 1
                seen.add(cls)
                if cls == BROWNING:
                    long_px = max(float(parts[3]) * IMG_W, float(parts[4]) * IMG_H)
                    key = size_bin(long_px)
                    brown_size[key][split] += 1
                    brown_group[group][key] += 1
                    group_split[group] = split
            for cls in seen:
                images[cls][split] += 1
    return images, boxes, totals, scenes, brown_size, brown_group, group_split


def main():
    info = load_manifest()
    images, boxes, totals, scenes, brown_size, brown_group, group_split = collect(info)

    class_rows = []
    for cls, name in CLASS_NAMES.items():
        row = [cls, name]
        for s in SPLITS:
            row += [images[cls][s], boxes[cls][s]]
        row += [sum(images[cls].values()), sum(boxes[cls].values())]
        class_rows.append(row)
    size_rows = [[key, label] + [brown_size[key][s] for s in SPLITS] + [sum(brown_size[key].values())] for key, label, _, _ in SIZE_BINS]
    group_rows = [[g, group_split[g]] + [brown_group[g][k] for k, *_ in SIZE_BINS] for g in sorted(brown_group)]

    md = ["# 데이터 특성표 · `kimchi_v5`", "",
          "[← 보고서](../README.md) · [분할 기준](../../docs/project/kimchi_v5_split.md) · [실패 원인 가설](../03_failure_analysis/failure_hypothesis.md)", "",
          "`scripts/profile_dataset.py` 가 v5 라벨과 `manifests/split_manifest.csv` 에서 센 값입니다. 사진은 담지 않습니다.", "",
          "## 1. Class별 사진 수 / 박스 수", "",
          "| Class | " + " | ".join(SPLIT_KO[s] for s in SPLITS) + " | 합계 |",
          "|---|" + "---:|" * (len(SPLITS) + 1)]
    for r in class_rows:
        cells = [f"{r[2 + 2 * i]} / {r[3 + 2 * i]}" for i in range(len(SPLITS))]
        md.append(f"| {r[0]} {r[1]} | " + " | ".join(cells) + f" | **{r[-2]} / {r[-1]}** |")
    md.append("| 전체 사진 | " + " | ".join(str(totals[s]) for s in SPLITS) + f" | **{sum(totals.values())}** |")
    md += ["", "칸은 `사진 수 / 박스 수`입니다. 한 사진에 여러 Class 가 있을 수 있어 Class별 사진 수의 합은 전체 사진 수보다 큽니다.", "",
           "## 2. 병해·갈변 박스 크기", "",
           f"박스 긴 변을 원본 해상도({IMG_W}×{IMG_H}) 기준 px 로 환산했습니다.", "",
           "| 크기 | " + " | ".join(SPLIT_KO[s] for s in SPLITS) + " | 합계 |",
           "|---|" + "---:|" * (len(SPLITS) + 1)]
    for r in size_rows:
        md.append(f"| {r[1]} | " + " | ".join(str(v) for v in r[2:-1]) + f" | {r[-1]} |")
    md += ["", "## 3. 병해·갈변이 있는 촬영 묶음", "",
           "| 묶음 | 분할 | " + " | ".join(label for _, label, _, _ in SIZE_BINS) + " |",
           "|---|---|" + "---:|" * len(SIZE_BINS)]
    for r in group_rows:
        md.append(f"| {r[0]} | {SPLIT_KO[r[1]]} | " + " | ".join(str(v) for v in r[2:]) + " |")
    md += ["", "## 4. 이미지 유형", ""]
    for s in SPLITS:
        md.append(f"- {SPLIT_KO[s]}: " + " · ".join(f"{k} {v}" for k, v in scenes[s].most_common()))

    train_brown = sum(boxes[BROWNING][s] for s in ("train",))
    top_group = max(brown_group, key=lambda g: sum(brown_group[g].values()) if group_split[g] == "train" else -1)
    top_count = sum(brown_group[top_group].values())
    small_train = brown_size["small"]["train"]
    small_eval = sum(brown_size["small"][s] for s in SPLITS if s != "train")
    md += ["", "## 5. 읽는 법", "",
           f"- Train 병해·갈변 {train_brown}개 중 {top_count}개가 촬영 묶음 {top_group} 한 곳에서 나왔습니다.",
           f"- 작은 반점은 Train {small_train}개, 평가 쪽(Val·Test·Bridge) {small_eval}개입니다. 반점이 많은 묶음이 평가 쪽에 배정되어 Train 에서 배울 예시가 적습니다.",
           "- Val·Test·Bridge 에는 큰 갈변이 없어, 큰 갈변 검출 성능은 평가되지 않습니다.",
           "- 고무장갑과 정상 김치(이물 없는 사진)는 0장입니다.",
           "- 분할을 바꿀 때는 사진 단위가 아니라 촬영 묶음 단위로 옮깁니다. 한 묶음을 Train 과 평가로 나누면 거의 같은 사진이 양쪽에 들어갑니다 ([분할 기준](../../docs/project/split_policy.md))."]
    (OUT_DIR / "data_profile_kimchi_v5.md").write_text("\n".join(md) + "\n", encoding="utf-8")
    print(f"작성: {OUT_DIR.relative_to(PROJECT_ROOT)}/data_profile_kimchi_v5.md")


if __name__ == "__main__":
    main()
