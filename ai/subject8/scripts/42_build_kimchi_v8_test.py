"""kimchi_v8 Test 라벨 = kimchi_v6 Test 라벨 + 사람 검수로 확정한 갈변 (manifests/label_changes_v8_test.csv).

    .venv/bin/python scripts/42_build_kimchi_v8_test.py

- 팀원 Test 메모(칸 위치)를 보고 그린 초안(manifests/label_changes_v7_test_draft.csv) 313곳 중
  사람이 "갈변으로 그릴 것"(빨강) 223곳만 넣고, "애매"(파랑) 90곳은 모두 뺐다 (2026-12-18 지혜성 판정).
- 모델 예측은 Test 검수에 쓰지 않았다. Test 점수는 모든 실험이 끝난 뒤 한 번만 낸다.
- data/yolo_v6 Test 는 그대로 둔다. 결과: data/yolo_v8/{images,labels}/test (사진은 하드링크, Git 제외)
  · configs/dataset_v8_test.yaml (학습용 dataset_v8.yaml 은 바꾸지 않는다) · 바뀐 라벨 data/label_fixes/kimchi_v8/test/
"""
import csv
import importlib.util
import os
import shutil
import sys
from collections import Counter, defaultdict
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
_spec = importlib.util.spec_from_file_location("build_v7", ROOT / "scripts" / "35_build_kimchi_v7.py")
b7 = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(b7)
V6, OUT = ROOT / "data" / "yolo_v6", ROOT / "data" / "yolo_v8"
CHANGES = ROOT / "manifests" / "label_changes_v8_test.csv"
FIXES = ROOT / "data" / "label_fixes" / "kimchi_v8" / "test"
N_TEST = 81


def main():
    if (OUT / "labels" / "test").exists():
        sys.exit(f"{OUT / 'labels' / 'test'} 가 이미 있습니다. 다시 만들려면 data/yolo_v8/images/test 와 labels/test 를 먼저 지우세요.")
    if not (OUT / "labels" / "val").is_dir():
        sys.exit("data/yolo_v8 가 없습니다. scripts/39_build_kimchi_v8.py 를 먼저 실행하세요.")
    todo = defaultdict(list)
    with CHANGES.open(encoding="utf-8-sig") as f:
        for r in csv.DictReader(f):
            if r["split"] != "test" or r["status"] != "확정":
                sys.exit(f"확정된 Test 행만 넣습니다: {r}")
            todo[r["stem"]].append(r)
    files = sorted((V6 / "labels" / "test").glob("*.txt"))
    assert len(files) == N_TEST, len(files)
    if missing := set(todo) - {p.stem for p in files}:
        sys.exit(f"Test 에 없는 사진: {sorted(missing)}")
    for d in ("images", "labels"):
        (OUT / d / "test").mkdir(parents=True)
    shutil.rmtree(FIXES, ignore_errors=True)
    FIXES.mkdir(parents=True)
    old, new = Counter(), Counter()
    for p in files:
        lines = [s for s in p.read_text(encoding="utf-8").splitlines() if s.strip()]
        old.update(s.split()[0] for s in lines)
        out = b7.apply_changes(lines, todo.get(p.stem, []))
        new.update(s.split()[0] for s in out)
        text = "\n".join(out) + ("\n" if out else "")
        (OUT / "labels" / "test" / p.name).write_text(text, encoding="utf-8")
        if p.stem in todo:
            (FIXES / p.name).write_text(text, encoding="utf-8")
        img = V6 / "images" / "test" / f"{p.stem}.jpg"
        os.link(img, OUT / "images" / "test" / img.name)
    cfg = yaml.safe_load((ROOT / "configs" / "dataset_v8.yaml").read_text(encoding="utf-8"))
    cfg["test"] = "images/test"
    (ROOT / "configs" / "dataset_v8_test.yaml").write_text(yaml.safe_dump(cfg, allow_unicode=True, sort_keys=False), encoding="utf-8")
    print(f" Test {len(files)}장 · 바뀐 사진 {len(todo)}장 · 갈변 {old['5']} → {new['5']}")
    print(" Class 별 상자 수:", {c: f"{old[c]}→{new[c]}" for c in sorted(set(old) | set(new))})
    print("V8_TEST_BUILD_OK")


if __name__ == "__main__":
    main()
