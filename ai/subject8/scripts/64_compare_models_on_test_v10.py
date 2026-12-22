"""확정이 끝난 뒤, 예전 모델과 최종 모델을 같은 Test 81장으로 나란히 비교한다 (보고용). 이 결과로 모델 · 기준값을 다시 고르지 않는다.

    .venv/bin/python scripts/64_compare_models_on_test_v10.py run      예측 저장 (data/yolo_v10_cache/testcmp_*.pkl)
    .venv/bin/python scripts/64_compare_models_on_test_v10.py table    표 → reports/test_model_comparison_v10.csv
"""
import csv
import importlib.util
import os
import pickle
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
os.chdir(ROOT)
import cv2  # noqa: E402
import numpy as np  # noqa: E402
import torch  # noqa: E402
from torchvision.ops import box_iou  # noqa: E402

CACHE = ROOT / "data/yolo_v10_cache"
MODELS = [("exp050", "이전 Final (v5, 합성 전)", ["exp050_v5_s_imgsz2240_aug_seed2"]), ("exp068", "v6 기본 (합성 전)", ["exp068_v6_s_imgsz2240_aug"]),
          ("exp074", "v6 + 갈변 합성", ["exp074_v6_cp2"]), ("soup3x3", "평균 모델 3개", [f"soup3_v6_cp3_seed{s}" for s in (123, 7, 42)]),
          ("ens_v8", "조합 v8 (갈변 전담 3개)", "configs/best_model_v8.yaml"), ("ens_v10", "최종 후보 1 (갈변 전담 6개)", "configs/best_model_v10.yaml"),
          ("ens_v10_2", "최종 모델", "configs/best_model_v10_2.yaml")]
CLS = {0: "잎/종이", 1: "플라스틱", 2: "나뭇가지", 3: "벌레", 6: "파/고추", 5: "갈변"}


def run():
    from src import registry
    from src.ensemble import EnsembleDetector
    raw = pickle.load(open(CACHE / "final_test_v10.pkl", "rb"))
    dets = {}
    for key, _, src in MODELS:
        if key == "ens_v10_2" or (CACHE / f"testcmp_{key}.pkl").exists():
            continue
        dets[key] = EnsembleDetector.from_config(src) if isinstance(src, str) else EnsembleDetector([registry.find_weight(n) for n in src], 2240, ["none"])
    out = {k: [] for k in dets}
    with ThreadPoolExecutor(3) as ex:
        for i in range(0, len(raw), 6):
            for im in ex.map(lambda r: cv2.imread(str(ROOT / f"data/yolo_v10/images/test/{r[0]}.jpg")), raw[i:i + 6]):
                for k, d in dets.items():
                    out[k].append(d.predict_raw(im))
            print(i, flush=True)
    for k, v in out.items():
        pickle.dump(v, open(CACHE / f"testcmp_{k}.pkl", "wb"))


def table():
    s = importlib.util.spec_from_file_location("b56", ROOT / "scripts/56_browning_search_v10.py")
    b = importlib.util.module_from_spec(s)
    s.loader.exec_module(b)
    raw = pickle.load(open(CACHE / "final_test_v10.pkl", "rb"))
    iou = lambda x, y: box_iou(torch.tensor(x).double(), torch.tensor(y).double()).numpy()  # noqa: E731
    rows = []
    for key, name, _ in MODELS:
        O = [r[1:4] for r in raw] if key == "ens_v10_2" else pickle.load(open(CACHE / f"testcmp_{key}.pkl", "rb"))
        A = {}
        for c in CLS:
            P, g = [(x[k == c].astype(np.float32), v[k == c]) for x, v, k in O], [r[4][r[5] == c].astype(np.float32) for r in raw]
            A[c] = b.ap(b.hits(P, g), P, g)
        row = {"모델": key, "설명": name, "전체 mAP50-95": np.mean([a[0] for a in A.values()]), "갈변 외 5개": np.mean([A[c][0] for c in CLS if c != 5]),
               **{n: A[c][0] for c, n in CLS.items()}, "전체 mAP50": np.mean([a[1] for a in A.values()]), "갈변 mAP50": A[5][1]}
        th, tp, fp, tn, fn, f25, siz = 0.35, 0, 0, 0, 0, 0, {15: [0, 0], 25: [0, 0], 0: [0, 0]}
        for (x, v, k), r in zip(O, raw):
            q, g = x[(k == 5) & (v >= th)], r[4][r[5] == 5]
            tp, fp, tn, fn = tp + (len(q) > 0 and len(g) > 0), fp + (len(q) > 0 and not len(g)), tn + (not len(q) and not len(g)), fn + (not len(q) and len(g) > 0)
            u = iou(g, q).max(1) if len(g) and len(q) else np.zeros(len(g))
            f25 += int((u >= 0.25).sum())
            z = np.maximum(g[:, 2] - g[:, 0], g[:, 3] - g[:, 1])
            for m in siz:
                siz[m][0] += int((u[z >= m] >= 0.5).sum())
                siz[m][1] += int((z >= m).sum())
        row.update({"갈변 찾음": "%d/%d" % tuple(siz[0]), "갈변 15px↑": "%d/%d" % tuple(siz[15]), "갈변 25px↑": "%d/%d" % tuple(siz[25]), "갈변 IoU0.25": f"{f25}/{siz[0][1]}",
                    "사진 단위 갈변 찾음": f"{tp}/{tp + fn}", "사진 단위 갈변 오검출": f"{fp}/{fp + tn}"})
        rows.append({k: round(float(v), 4) if isinstance(v, (float, np.floating)) else v for k, v in row.items()})
    with open(ROOT / "reports/test_model_comparison_v10.csv", "w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, rows[0])
        w.writeheader(), w.writerows(rows)
    for r in rows:
        print(" | ".join(f"{k} {v}" for k, v in r.items() if k != "설명"))


if __name__ == "__main__":
    {"run": run, "table": table}[sys.argv[1]]()
