"""갈변 전담 모델을 예전 갈변 모델에서 이어 배우지 않고, 보완한 라벨만으로 처음부터(COCO yolo11s) 학습한다. GPU 전용.

    .venv/bin/python scripts/99_fresh_browning_v11.py [seed ...]     (기본 42)
이유: 지금까지의 갈변 모델은 라벨이 빠진 데이터로 먼저 배워 "라벨 없는 갈변 = 배경"을 익혔을 수 있다. 10 epoch 이어 학습으로는 다 지워지지 않을 수 있다.
데이터: scripts/96 의 조각 그대로(g12front). 달라지는 것은 시작 모델과 epoch(30) · lr0(0.001) · warmup(기본).
판단 (결과를 보기 전에 정함, 2026-12-24): 확장 Val 단독 점수가 같은 데이터로 이어 배운 exp340(0.4550, 판정한 표시를 빼면 0.5462)보다 두 값 모두 낮으면 여기서 멈춘다.
아니면 seed 2개를 더 학습해 조합으로 비교한다. G12 뒷부분 20장은 이미 채점에 썼으므로 다시 재면 참고 점수다.
"""
import importlib.util
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
s = importlib.util.spec_from_file_location("m96", ROOT / "scripts/96_split_g12_v11.py")
q = importlib.util.module_from_spec(s)
s.loader.exec_module(q)
RUNS = {42: "exp346_v10_fresh_g12front_seed42", 123: "exp347_v10_fresh_g12front_seed123", 7: "exp348_v10_fresh_g12front_seed7"}

if __name__ == "__main__":
    t31 = q.m.load("b57", "57_label_rule_test_v10.py").t31
    for seed in [int(a) for a in sys.argv[1:]] or [42]:
        n, weight = RUNS[seed], t31.registry.weight_path(RUNS[seed])
        if weight.exists():
            continue
        cond = {**t31.t22.v5.tb.BASELINE, **t31.t22.v5._B, "model_name": str(ROOT / "yolo11s.pt"), "imgsz": 1408, "batch": 4, "epochs": 30, "lr0": 0.001, "seed": seed}
        res = t31.train_detector(data_yaml=str(q.OUT / "data.yaml"), project=str(ROOT / "runs"), name=n, **cond)
        bad = {k: d for k, (ok, d) in t31.check_training(res).items() if not ok}
        if bad:
            sys.exit(f"{n} 실패: {bad}")
        t31.copy_weight(res["last"], weight)
        print(f"{n} {res['seconds'] // 60}분", flush=True)
