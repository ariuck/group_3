"""갈변 전담 모델 3개가 함께 찾았는데 라벨에 갈변이 없는 곳을 사람 확인용 후보로 모은다.

    .venv/bin/python scripts/38_browning_candidates_v7.py val train              # v7 라벨 · exp236~238 → label_candidates_v7.csv
    .venv/bin/python scripts/38_browning_candidates_v7.py --data v8 val train    # v8 라벨 · exp269~271 → label_candidates_v8.csv (v9 후보)

후보: 2개 이상 seed 가 확신도 0.50 이상으로 찾고(IoU 0.3 이상이면 같은 곳), 기존 갈변 라벨과 겹치지 않는 곳.
라벨은 바꾸지 않는다. 이미 사람이 판정한 곳(label_candidates_v6.csv, v8 이면 v7.csv 도)은 earlier 열에 적는다. Test · Bridge 는 읽지 않는다.
결과 → reports/06_browning/label_candidates_<data>.csv (claude · reason 열은 사진을 보고 나중에 적은 의견, decision 은 사람 판정)
"""
import argparse
import csv
import importlib.util
from pathlib import Path

import cv2
import numpy as np

ROOT = Path(__file__).resolve().parents[1]
_spec = importlib.util.spec_from_file_location("tiles_v6", ROOT / "scripts" / "31_browning_tiles_v6.py")
t31 = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(t31)
t23, B5, W, H = t31.t23, t31.B5, t31.W, t31.H
REPORT = ROOT / "reports" / "06_browning"
RUNS = {"v7": ("exp236_v7_megasynth_seed42", "exp237_v7_megasynth_seed123", "exp238_v7_megasynth_seed7"),
        "v8": ("exp269_v8_cp2ep80_megasynth_seed42", "exp270_v8_cp2ep80_megasynth_seed123", "exp271_v8_cp2ep80_megasynth_seed7")}


def overlap(a, b):
    """(IoU, 겹친 넓이 ÷ 작은 쪽 넓이)"""
    i = max(0, min(a[2], b[2]) - max(a[0], b[0])) * max(0, min(a[3], b[3]) - max(a[1], b[1]))
    s, t = (a[2] - a[0]) * (a[3] - a[1]), (b[2] - b[0]) * (b[3] - b[1])
    return i / max(s + t - i, 1e-9), i / max(min(s, t), 1e-9)


def group(found):
    """[(seed 번호, 확신도, 박스)] → [(seed 별 확신도, 대표 박스)]. 확신도가 높은 것부터 묶는다"""
    out = []
    for s, c, b in sorted(found, key=lambda x: -x[1]):
        g = next((g for g in out if overlap(g[1], b)[0] >= 0.3), None)
        if g is None:
            out.append(({s: c}, b))
        else:
            g[0].setdefault(s, c)
    return out


def main():
    ap = argparse.ArgumentParser(description="갈변 라벨 후보")
    ap.add_argument("splits", nargs="+", choices=["train", "val"])
    ap.add_argument("--device", default="0")
    ap.add_argument("--data", choices=sorted(RUNS), default="v7")
    a = ap.parse_args()
    out = REPORT / f"label_candidates_{a.data}.csv"
    if out.exists():   # 사람 판정을 덮어쓰지 않는다
        raise SystemExit(f"이미 있습니다: {out}")
    from src import registry
    from ultralytics import YOLO
    models = [YOLO(str(registry.find_weight(r))) for r in RUNS[a.data]]
    with (REPORT / "label_candidates_v6.csv").open(encoding="utf-8-sig") as f:
        judged = [(r["사진"], [float(r[k]) for k in ("x1", "y1", "x2", "y2")], r["판정(갈변/아님/애매)"]) for r in csv.DictReader(f)]
    if a.data != "v7":   # v7 후보 판정도 (갈변으로 넣은 곳은 이미 라벨이라 후보가 되지 않는다)
        with (REPORT / "label_candidates_v7.csv").open(encoding="utf-8-sig") as f:
            judged += [(r["stem"], [float(r[k]) for k in ("x1", "y1", "x2", "y2")], r["decision"]) for r in csv.DictReader(f)]
    y = ROOT / "data" / f"yolo_{a.data}"
    rows = []
    for split in a.splits:
        for ip in sorted((y / "images" / split).glob("*.jpg")):
            img = cv2.imread(str(ip))
            gb, gc = t23.read_gt(y / "labels" / split, ip, W, H)
            found = []
            for s, m in enumerate(models):
                parts = []
                for x0, y0, x1, y1 in t31.windows():
                    b, c, cl = t23.predict(m, img[y0:y1, x0:x1], t31.T, a.device)
                    k = cl == B5
                    parts.append((b[k] + np.array([x0, y0, x0, y0], np.float32), c[k], cl[k]))
                b, c, _ = t23.merge(parts)
                found += [(s, float(q), [float(v) for v in x]) for x, q in zip(b, c) if q >= 0.5]
            for conf, b in group(found):
                if len(conf) < 2 or any(overlap(b, g)[1] >= 0.3 for g in gb[gc == B5]):
                    continue
                other = sorted({t23.val_split()[2][int(c)] for g, c in zip(gb, gc) if c != B5 and overlap(b, g)[1] >= 0.5})
                rows.append({"no": len(rows) + 1, "split": split, "stem": ip.stem, **dict(zip(("x1", "y1", "x2", "y2"), (round(v) for v in b))),
                             "seeds": len(conf), "mean_conf": f"{np.mean(list(conf.values())):.3f}", "other_label": "·".join(other),
                             "earlier": next((v for n, j, v in reversed(judged) if n == ip.stem and overlap(b, j)[1] >= 0.3), ""), "decision": ""})
        print(split, len(rows), flush=True)
    with out.open("w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, fieldnames=["no", "split", "stem", "x1", "y1", "x2", "y2", "seeds", "mean_conf", "other_label", "earlier", "decision"])
        w.writeheader()
        w.writerows(rows)


if __name__ == "__main__":
    main()
