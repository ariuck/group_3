"""개선 모델(best_model_v10_3.yaml)을 실제 검출기로 확인한다.

    .venv/bin/python scripts/69_check_v10_3.py val     저장한 예측으로 계산한 Val 점수와 같은지
    .venv/bin/python scripts/69_check_v10_3.py test    Test 한 번만: 원래 라벨 + 재검수 라벨(5명). reports/test_v10_3.txt 가 있으면 멈춘다
Test 결과로 모델 · 기준값을 다시 고르지 않는다.
"""
import importlib.util
import os
import pickle
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
os.chdir(ROOT)
import cv2  # noqa: E402
import numpy as np  # noqa: E402

CACHE = ROOT / "data/yolo_v10_cache"
CLS = {0: "잎/종이", 1: "플라스틱", 2: "나뭇가지", 3: "벌레", 6: "파/고추", 5: "갈변"}


def load(f):
    s = importlib.util.spec_from_file_location(f[:2], ROOT / "scripts" / f)
    m = importlib.util.module_from_spec(s)
    s.loader.exec_module(m)
    return m


def predict(files):
    from src.ensemble import EnsembleDetector
    d, out, t = EnsembleDetector.from_config("configs/best_model_v10_3.yaml"), [], 0
    with ThreadPoolExecutor(3) as ex:
        for k in range(0, len(files), 6):
            for im in ex.map(lambda p: cv2.imread(str(p)), files[k:k + 6]):
                a = time.time()
                out.append(d.predict_raw(im))
                t += time.time() - a
    print("사진 1장 %.2f초" % (t / len(files)), flush=True)
    return out


def classes(O, gts):
    b, A = load("56_browning_search_v10.py"), {}
    for c in CLS:
        P, g = [(x[k == c].astype(np.float32), s[k == c]) for x, s, k in O], [x[y == c].astype(np.float32) for x, y in gts]
        A[c] = b.ap(b.hits(P, g), P, g)
    return [f"전체 mAP50-95 {np.mean([a[0] for a in A.values()]):.4f} · mAP50 {np.mean([a[1] for a in A.values()]):.4f}"] + [f"{n} {A[c][0]:.4f} / {A[c][1]:.4f}" for c, n in CLS.items()]


def main(split):
    if split == "val":
        O = predict(sorted((ROOT / "data/yolo_v10/images/val").glob("*.jpg")))
        print("\n".join(classes(O, pickle.load(open(CACHE / "gt_all.pkl", "rb")))))
        return
    rep = ROOT / "reports/test_v10_3.txt"
    if rep.exists():
        sys.exit("이미 채점했습니다: " + str(rep))
    raw = pickle.load(open(CACHE / "final_test_v10.pkl", "rb"))
    O = predict([ROOT / f"data/yolo_v10/images/test/{r[0]}.jpg" for r in raw])
    T = [(r[0], *o, r[4], r[5]) for r, o in zip(raw, O)]
    pickle.dump(T, open(CACHE / "test_v10_3.pkl", "wb"))
    lines = ["원래 Test 라벨"] + classes(O, [(r[4], r[5]) for r in raw])
    m = load("66_rescore_test_browning_v10.py")
    v = m.vote(m.A, 3)
    for name, t in (("v10_2", m.T), ("v10_3", T)):
        m.T = t
        for lab, w in (("원래 라벨", (m.SRC == "label").astype(int)), ("5명 중 3명 이상", v), ("5명 모두 같은 답", m.vote(m.A, 5)), ("3명 이상 · 모델만 표시한 곳은 애매로", np.where((m.SRC == "model") & (v == 1), -1, v))):
            lines.append(f"{name} " + " | ".join(f"{k} {x}" for k, x in m.score(lab, w).items()))
    rep.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(rep.read_text(encoding="utf-8"))


if __name__ == "__main__":
    main(sys.argv[1])
