"""Train 의 '애매' 갈변도 갈변으로 넣어 이어 학습한다. 학습에는 Train 사진만 쓴다 (Val · Test · Bridge 는 넣지 않는다).

    .venv/bin/python scripts/100_faint_browning_v11.py build | train [0~5 ...]
이유 (2026-12-24, Test 답안지로 원인 분석): 5명이 갈변이라고 한 298곳 중 155곳을 Claude 는 '애매'로 봤다. Train 의 '애매'는 라벨 없이 남아 '갈변 아님'으로 배웠다.
라벨 기준을 5명에게 맞추는 것이라 Test 를 본 뒤 정한 방법이다. 이 모델의 Test 점수는 참고 점수로 적는다.
시작: 12/23 에 학습한 6개(exp333 · 335~339). 6 epoch · lr0 0.0002.
"""
import importlib.util
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
os.environ["KIMCHI_DATA"] = "v10"
sys.path.insert(0, str(ROOT))
os.chdir(ROOT)
argv, sys.argv = sys.argv, sys.argv[:1]
s = importlib.util.spec_from_file_location("m90", ROOT / "scripts/90_clean_labels_v10.py")
c = importlib.util.module_from_spec(s)
s.loader.exec_module(c)
sys.argv = argv
m, OUT = c.m, c.AUG / "faint"
START = [f"exp{n}_v10_cleankeep_from{o[3:6]}_{o.split('_')[-1]}" for n, o in zip((333, 335, 336, 337, 338, 339), c.OLD6)]
NEW = [f"exp{349 + i}_v10_faint_from{n[3:6]}_{n.split('_')[-1]}" for i, n in enumerate(START)]


def build():
    from src.normal_crops import read_boxes
    yes, amb = c.merge(c.m81.answers("train"), c.marks("갈변")), c.merge(c.z.answers("train", "애매"), c.marks("애매"))
    for k in amb:        # 이미 라벨이 있는 곳과 겹치면 넣지 않는다
        near = yes.get(k, []) + [b for i in "0123456" for b in read_boxes(ROOT / f"data/yolo_v10/labels/train/{k}.txt", i)]
        amb[k] = [a for a in amb[k] if not any(c.hit(a, b) for b in near)]
    m.OUT, m.answers = OUT, lambda split, kind="갈변": {k: yes.get(k, []) + amb.get(k, []) for k in {*yes, *amb}} if split == "train" else sys.exit("Train 만 쓴다")
    m.build()
    test = {p.stem for p in (ROOT / "data/yolo_v10/images/test").glob("*.jpg")} | {p.stem for p in (ROOT / "data/yolo_v10/images/val").glob("*.jpg")}
    tiles = [p.stem for p in (OUT / "images").glob("*.jpg")]
    bad = [t for t in tiles if any(t.startswith(k) for k in test)]
    assert not bad, bad[:5]
    print(f"조각 {len(tiles)} · 갈변 {sum(t.startswith('5 ') for p in (OUT / 'labels').glob('*.txt') for t in p.read_text().splitlines())} · 새로 넣은 애매 {sum(map(len, amb.values()))} · Val/Test 조각 0", flush=True)


def train(pick):
    t31 = m.load("b57", "57_label_rule_test_v10.py").t31
    for i in pick:
        n, weight = NEW[i], t31.registry.weight_path(NEW[i])
        if weight.exists():
            continue
        cond = {**t31.t22.v5.tb.BASELINE, **t31.t22.v5._B, "model_name": str(t31.registry.find_weight(START[i])), "imgsz": 1408, "batch": 4, "epochs": 6,
                "lr0": 0.0002, "warmup_epochs": 0, "seed": int(n.split("seed")[-1])}
        res = t31.train_detector(data_yaml=str(OUT / "data.yaml"), project=str(ROOT / "runs"), name=n, **cond)
        t31.copy_weight(res["last"], weight)
        print(f"{n} {res['seconds'] // 60}분", flush=True)


if __name__ == "__main__":
    build() if sys.argv[1] == "build" else train([int(a) for a in sys.argv[2:]] or list(range(6)))
