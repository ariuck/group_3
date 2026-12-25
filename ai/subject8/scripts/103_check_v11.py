"""ens_v11 (또는 fast: ens_v11_fast, 2: ens_v11_2) 을 실제 검출기로 Test 81장에 돌려 6종 점수와 속도를 확인한다 (참고 점수).

    .venv/bin/python scripts/103_check_v11.py [fast|2]   → reports/test_v11[_fast|_2].txt
원래 라벨과 kimchi_v11 라벨(data/yolo_v11, 갈변의 애매한 곳은 세지 않음)로 함께 잰다.
"""
import csv
import importlib.util
import pickle
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
TAG = "".join(f"_{a}" for a in sys.argv[1:2])      # fast | 2
s = importlib.util.spec_from_file_location("m69", ROOT / "scripts/69_check_v10_3.py")
c = importlib.util.module_from_spec(s)
s.loader.exec_module(c)
from src.ensemble import EnsembleDetector  # noqa: E402

real = EnsembleDetector.from_config.__func__
EnsembleDetector.from_config = classmethod(lambda cls, path, *a: real(cls, f"configs/best_model_v11{TAG}.yaml", *a))
raw = pickle.load(open(c.CACHE / "final_test_v10.pkl", "rb"))
O = c.predict([ROOT / f"data/yolo_v10/images/test/{r[0]}.jpg" for r in raw])
lines = [f"ens_v11{TAG} · 원래 Test 라벨 81장 (Test 를 여러 번 본 뒤 만든 모델의 참고 점수) · mAP50-95 / mAP50"] + c.classes(O, [(r[4], r[5]) for r in raw])
# kimchi_v11 라벨: 갈변만 새 라벨, 애매 · 겹침 위의 갈변 표시는 세지 않는다
import numpy as np  # noqa: E402
import torch  # noqa: E402
from torchvision.ops import box_iou  # noqa: E402

G, A = {}, {}
for r in csv.DictReader(open(ROOT / "manifests/kimchi_v11/browning_labels.csv", encoding="utf-8-sig")):
    (G if r["label"] in ("갈변", "10px 미만") else A).setdefault(r["stem"], []).append([float(r[k]) for k in ("x1", "y1", "x2", "y2")])
arr = lambda v: np.array(v, np.float32).reshape(-1, 4)  # noqa: E731
P2, G2 = [], []
for r, (x, s_, k) in zip(raw, O):
    x, s_, k, y = np.asarray(x, np.float32), np.asarray(s_), np.asarray(k), np.asarray(r[5])
    g, a = arr(G.get(r[0], [])), arr(A.get(r[0], []))
    v = lambda b: box_iou(torch.tensor(x), torch.tensor(b)).numpy().max(1) if len(b) and len(x) else np.zeros(len(x))  # noqa: E731
    drop = (k == 5) & (v(a) > .1) & (v(g) < .5)
    P2.append((x[~drop], s_[~drop], k[~drop]))
    G2.append((np.concatenate([np.asarray(r[4], np.float32)[y != 5], g]), np.concatenate([y[y != 5], np.full(len(g), 5)])))
lines += ["", f"kimchi_v11 라벨 (갈변 {sum(int((y == 5).sum()) for _, y in G2)}곳, AI 판정 · 사람 확인 전)"] + c.classes(P2, G2)
(ROOT / f"reports/test_v11{TAG}.txt").write_text("\n".join(lines) + "\n", encoding="utf-8")
print("\n".join(lines))
