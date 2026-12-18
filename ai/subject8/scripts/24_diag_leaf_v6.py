"""Val 104장에서 잎/종이(Class 0) 정답 박스가 B 와 B+합성에서 각각 어떻게 처리되는지 비교 (학습 없음, CPU).
정답 박스마다: 맞음(같은 Class IoU>=0.5) / 다른 Class 로 검출(어느 Class) / 놓침 / 위치만 어긋남(IoU 0.1~0.5).
예측 박스마다: Class 0 오검출이 어디에 생겼는지.

    .venv/bin/python scripts/24_diag_leaf_v6.py 0.25 exp066_v6_s_imgsz2240_aug_seed123 exp072_v6_cp2_seed123
    (첫 인자 = conf, 나머지 = models/history/kimchi_v6/<실행>.pt). CPU 로 추론한다 (학습 중 GPU 를 쓰지 않게).
결과는 화면에 실행별 JSON 한 줄. 정리본: reports/06_browning/leaf_drop_diagnosis.md
Test · Bridge 는 읽지 않는다 (data/yolo_v6 val 만).
"""
import sys, json
from pathlib import Path
import numpy as np
from ultralytics import YOLO

ROOT = Path(__file__).resolve().parents[1]
VAL = ROOT / "data" / "yolo_v6" / "images" / "val"
LBL = ROOT / "data" / "yolo_v6" / "labels" / "val"
NAMES = {0: "leaf", 1: "plastic", 2: "branch", 3: "insect", 4: "c4", 5: "browning", 6: "onion"}
CONF = float(sys.argv[1]) if len(sys.argv) > 1 else 0.25
runs = sys.argv[2:]


def iou(a, b):
    x1, y1 = np.maximum(a[:2], b[:, :2]).T
    x2, y2 = np.minimum(a[2:], b[:, 2:]).T
    inter = np.clip(x2 - x1, 0, None) * np.clip(y2 - y1, 0, None)
    return inter / ((a[2] - a[0]) * (a[3] - a[1]) + (b[:, 2] - b[:, 0]) * (b[:, 3] - b[:, 1]) - inter)


imgs = sorted(VAL.glob("*.jpg"))
out = {}
for run in runs:
    m = YOLO(str(ROOT / "models" / "history" / "kimchi_v6" / f"{run}.pt"))
    st = {"tp": 0, "wrong_cls": {}, "loc": 0, "miss": 0, "gt": 0, "fp0": 0, "fp0_on_other": {}, "fp5_on_leaf": 0,
          "miss_sizes": [], "hit_sizes": []}
    for p in imgs:
        r = m.predict(str(p), imgsz=2240, conf=CONF, device="cpu", verbose=False)[0]
        H, W = r.orig_shape
        pb = r.boxes.xyxy.numpy(); pc = r.boxes.cls.numpy().astype(int)
        gt = []
        lf = LBL / f"{p.stem}.txt"
        for line in (lf.read_text().split("\n") if lf.exists() else []):
            if not line.strip():
                continue
            c, x, y, w, h = map(float, line.split())
            gt.append((int(c), np.array([(x - w / 2) * W, (y - h / 2) * H, (x + w / 2) * W, (y + h / 2) * H])))
        gb = np.array([g[1] for g in gt]) if gt else np.zeros((0, 4)); gc = np.array([g[0] for g in gt], int)
        for c, b in gt:
            if c != 0:
                continue
            st["gt"] += 1
            size = float(max(b[2] - b[0], b[3] - b[1]))
            if len(pb) == 0:
                st["miss"] += 1; st["miss_sizes"].append(size); continue
            io = iou(b, pb)
            same = io[pc == 0]
            if len(same) and same.max() >= 0.5:
                st["tp"] += 1; st["hit_sizes"].append(size); continue
            st["miss_sizes"].append(size)
            other = [(io[i], pc[i]) for i in range(len(pb)) if pc[i] != 0 and io[i] >= 0.3]
            if other:
                k = NAMES[max(other)[1]]; st["wrong_cls"][k] = st["wrong_cls"].get(k, 0) + 1
            elif len(same) and same.max() >= 0.1:
                st["loc"] += 1
            else:
                st["miss"] += 1
        # 예측 쪽
        for i in range(len(pb)):
            io = iou(pb[i], gb) if len(gb) else np.zeros(0)
            if pc[i] == 0 and not (len(io) and (io[gc == 0] >= 0.5).any() if (gc == 0).any() else False):
                st["fp0"] += 1
                if len(io) and io.max() >= 0.3:
                    k = NAMES[gc[io.argmax()]]; st["fp0_on_other"][k] = st["fp0_on_other"].get(k, 0) + 1
            if pc[i] == 5 and len(io) and (gc == 0).any() and io[gc == 0].max() >= 0.1:
                st["fp5_on_leaf"] += 1
    ms, hs = st.pop("miss_sizes"), st.pop("hit_sizes")
    st["miss_size_median_px"] = float(np.median(ms)) if ms else None
    st["hit_size_median_px"] = float(np.median(hs)) if hs else None
    out[run] = st
    print(run, json.dumps(st, ensure_ascii=False), flush=True)
