"""놓치지 않는 것을 우선으로 볼 때: 확신도 기준을 낮추면 이물을 얼마나 더 찾고 헛표시가 얼마나 느는지 잰다.

    .venv/bin/python scripts/73_recall_first_v10.py   → reports/recall_first_v10.csv (70 run · 71 eval 이 저장한 예측 사용, 모델 실행 없음)
찾음: 종류가 틀려도 이물 자리에 표시가 있으면 찾은 것 (IoU 0.5). "갈변 포함"은 갈변으로 표시한 것도 센다.
헛표시: 어떤 이물 · 갈변 라벨과도 겹치지 않는 표시 (IoU 0.1 미만). 이물이 있는 사진뿐이라 정상 김치에서의 값은 아니다.
"""
import csv
import importlib.util
import pickle
from pathlib import Path

import numpy as np
import yaml

ROOT = Path(__file__).resolve().parents[1]
LEVELS = (0.5, 0.25, 0.1, 0.05, 0.02)


def load(name, file):
    s = importlib.util.spec_from_file_location(name, ROOT / "scripts" / file)
    m = importlib.util.module_from_spec(s)
    s.loader.exec_module(m)
    return m


def main():
    a, b = load("t70", "70_compare_foreign_objects_v10.py"), load("t71", "71_small_fragments_v10.py")
    read = lambda n: pickle.load(open(a.CACHE / n, "rb"))  # noqa: E731
    raw, G, stems = read("final_test_v10.pkl"), a.truth(), [p.stem for p in a.photos("val")]
    brown = {("test", r[0]): (r[4], r[5]) for r in raw} | {("val", s): g for s, g in zip(stems, read("gt_all.pkl"))}
    brown = {k: np.asarray(x, float).reshape(-1, 4)[np.asarray(y) == 5] for k, (x, y) in brown.items()}
    final = {("test", r[0]): r[1:4] for r in raw} | {("val", s): o[:3] for s, o in zip(stems, read("e2e_best_model_v10_2.pkl"))}
    F = {n: read(f"fo_{n}.pkl")["pred"] for n in b.OLD + b.NEW + b.HELPER}
    shift = np.array(yaml.safe_load(open(ROOT / "configs/best_model_v10_2.yaml"))["box_shift"])
    models = [("exp050", a.fused(["exp050_v5_s_imgsz2240_aug_seed2"])[0], False), ("exp201", a.fused(["exp201_v6_cp3_seed7"])[0], False),
              ("ens_v10_2", final, False), ("ens_v10_2 갈변 포함", final, True), ("fo_v10", b.combo(F, b.OLD + b.NEW, shift), False)]
    rows = []
    for name, pred, with_brown in models:
        for split in ("val", "test"):
            keys = [k for k in G if k[0] == split]
            for t in LEVELS:
                hit = n = small = small_n = extra = noisy = 0
                for k in keys:
                    x, s, c = (np.asarray(v) for v in pred[k])
                    x = x.reshape(-1, 4).astype(float)[(s >= t) & (with_brown | (c != 5))]
                    g = G[k][0].astype(float)
                    v = a.iou(x, g)
                    ok = (v >= 0.5).any(0) if len(x) else np.zeros(len(g), bool)
                    tiny = (g[:, 2:] - g[:, :2]).max(1) < a.SMALL if len(g) else np.zeros(0, bool)
                    e = int((~((v >= 0.1).any(1) | (a.iou(x, brown[k]) >= 0.1).any(1))).sum()) if len(x) else 0
                    hit, n, small, small_n = hit + int(ok.sum()), n + len(g), small + int(ok[tiny].sum()), small_n + int(tiny.sum())
                    extra, noisy = extra + e, noisy + (e > 0)
                rows.append({"모델": name, "구간": split, "확신도 기준": t, "찾음": f"{hit}/{n}", "찾은 비율": round(hit / n, 4),
                             "60px 미만 찾음": f"{small}/{small_n}", "사진 1장당 헛표시": round(extra / len(keys), 2), "헛표시가 있는 사진": f"{noisy}/{len(keys)}"})
                print(" | ".join(map(str, rows[-1].values())))
    with open(ROOT / "reports/recall_first_v10.csv", "w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, rows[0])
        w.writeheader(), w.writerows(rows)


if __name__ == "__main__":
    main()
