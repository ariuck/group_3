"""라벨 최종 점검 (v10 준비): kimchi_v9 Train · Val 에서 모델들이 '라벨에 없는데 있다'고 보는 곳과 '라벨은 있는데 아무도 못 찾는' 곳을 모은다.

    .venv/bin/python scripts/48_label_check_v9.py            # GPU 필요 (CPU 로는 돌리지 않는다)

공평하게: 갈변 후보는 석범 조합 A 의 갈변 전담(exp236~238, v7 라벨)과 우리 전담(exp269~271, v8 라벨) 6개 모두로 찾는다.
  같은 곳(IoU 0.3)을 묶어 가족별 확신도 = 모델 3개 확신도 합 ÷ 3 (WBF 와 같은 방식). 둘 중 하나라도 0.35 이상이면 후보.
나머지 Class: 석범 조합 A 의 기본 모델(soup3_v6_cp3 × 3, 전체 사진 2240)
  missing  = 3개 평균 확신도 0.50 이상인데 같은 Class 라벨이 없음
  orphan   = 라벨은 있는데 같은 Class 예측이 확신도 0.10 이상으로 하나도 겹치지 않음 (라벨 잘못 · 위치 어긋남 의심)
이미 판정한 갈변 후보(label_candidates_v6/v7/v8.csv)는 earlier 열에 적는다. 라벨은 바꾸지 않는다. Test · Bridge 는 읽지 않는다.
결과 → reports/06_browning/label_check_v9/candidates.csv + 확대 사진 crops/<no>.jpg
"""
import csv
import importlib.util
import sys
from pathlib import Path

import cv2
import numpy as np
import torch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
_spec = importlib.util.spec_from_file_location("tiles_v6", ROOT / "scripts" / "31_browning_tiles_v6.py")
t31 = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(t31)
t23, B5, W, H = t31.t23, t31.B5, t31.W, t31.H
REPORT = ROOT / "reports" / "06_browning"
OUT = REPORT / "label_check_v9"
Y = ROOT / "data" / "yolo_v9"
SB = Path("/tmp/claude-1000/s/429191555669/scratchpad/sb/ai/subject8/models/history/kimchi_v6")   # 석범 브랜치 soup3 (이 브랜치에 없음)
FAM = {"A": ("exp236_v7_megasynth_seed42", "exp237_v7_megasynth_seed123", "exp238_v7_megasynth_seed7"),
       "ours": ("exp269_v8_cp2ep80_megasynth_seed42", "exp270_v8_cp2ep80_megasynth_seed123", "exp271_v8_cp2ep80_megasynth_seed7")}
BASE = [SB / f"soup3_v6_cp3_seed{s}.pt" for s in (123, 7, 42)]
NAMES = {0: "잎/종이", 1: "플라스틱/돌/금속", 2: "나뭇가지", 3: "벌레", 5: "갈변", 6: "파/고추"}
B_THR, M_THR, O_THR = 0.35, 0.50, 0.10


def ov(a, b):
    i = max(0, min(a[2], b[2]) - max(a[0], b[0])) * max(0, min(a[3], b[3]) - max(a[1], b[1]))
    s, t = (a[2] - a[0]) * (a[3] - a[1]), (b[2] - b[0]) * (b[3] - b[1])
    return i / max(s + t - i, 1e-9), i / max(min(s, t), 1e-9)


def group(found, n_models):
    """[(model idx, conf, box)] → [(model별 최고 확신도 dict, 대표 박스)]"""
    out = []
    for m, c, b in sorted(found, key=lambda x: -x[1]):
        g = next((g for g in out if ov(g[1], b)[0] >= 0.3), None)
        if g is None:
            out.append(({m: c}, b))
        else:
            g[0][m] = max(g[0].get(m, 0), c)
    return out


def crop(img, box, path):
    x1, y1, x2, y2 = map(int, box)
    m = max(150, int(max(x2 - x1, y2 - y1)))
    X1, Y1 = max(0, x1 - m), max(0, y1 - m)
    c = img[Y1:min(H, y2 + m), X1:min(W, x2 + m)].copy()
    cv2.rectangle(c, (x1 - X1, y1 - Y1), (x2 - X1, y2 - Y1), (0, 0, 255), 2)
    s = 480 / max(c.shape[:2])
    cv2.imwrite(str(path), cv2.resize(c, None, fx=s, fy=s))


def main():
    if not torch.cuda.is_available():
        raise SystemExit("GPU 가 없습니다. CPU 로는 돌리지 않습니다.")
    from src import registry
    from ultralytics import YOLO
    spec = {k: [YOLO(str(registry.find_weight(r))) for r in v] for k, v in FAM.items()}
    base = [YOLO(str(p)) for p in BASE]
    judged = []
    for name, sk, dk in (("v6", "사진", "판정(갈변/아님/애매)"), ("v7", "stem", "decision"), ("v8", "stem", "decision")):
        with (REPORT / f"label_candidates_{name}.csv").open(encoding="utf-8-sig") as f:
            judged += [(name, r[sk], [float(r[k]) for k in ("x1", "y1", "x2", "y2")], r[dk]) for r in csv.DictReader(f)]
    (OUT / "crops").mkdir(parents=True, exist_ok=True)
    rows = []

    def add(kind, split, ip, img, cls, box, conf, **extra):
        prev = [f"{v}: {d}" for v, s, j, d in judged if cls == B5 and s == ip.stem and ov(box, j)[1] >= 0.3]
        rows.append({"no": len(rows) + 1, "kind": kind, "class": NAMES[cls], "split": split, "stem": ip.stem,
                     **dict(zip(("x1", "y1", "x2", "y2"), (round(float(v)) for v in box))), "conf": f"{conf:.3f}",
                     **extra, "earlier": " / ".join(prev), "claude": "", "decision": ""})
        crop(img, box, OUT / "crops" / f"{len(rows):04d}.jpg")

    for split in ("val", "train"):
        for ip in sorted((Y / "images" / split).glob("*.jpg")):
            img = cv2.imread(str(ip))
            gb, gc = t23.read_gt(Y / "labels" / split, ip, W, H)
            # 갈변: 전담 6개, 원본 1408 조각
            found = []
            for fam, models in spec.items():
                for j, m in enumerate(models):
                    parts = []
                    for x0, y0, x1, y1 in t31.windows():
                        b, c, cl = t23.predict(m, img[y0:y1, x0:x1], t31.T, "0")
                        k = (cl == B5) & (c >= 0.05)
                        parts.append((b[k] + np.array([x0, y0, x0, y0], np.float32), c[k], cl[k]))
                    b, c, _ = t23.merge(parts)
                    found += [((fam, j), float(q), [float(v) for v in x]) for x, q in zip(b, c)]
            for confs, b in group(found, 6):
                fa = {f: sum(v for (ff, _), v in confs.items() if ff == f) / 3 for f in FAM}
                if max(fa.values()) < B_THR or any(ov(b, g)[1] >= 0.3 for g in gb[gc == B5]):
                    continue
                other = "·".join(sorted({NAMES.get(int(c), str(c)) for g, c in zip(gb, gc) if c != B5 and ov(b, g)[1] >= 0.5}))
                add("missing", split, ip, img, B5, b, max(fa.values()), conf_A=f"{fa['A']:.3f}", conf_ours=f"{fa['ours']:.3f}", other_label=other)
            # 나머지 Class: soup3 × 3, 전체 사진
            preds = [t23.predict(m, img, 2240, "0") for m in base]
            for cls in (0, 1, 2, 3, 6):
                fnd = [(j, float(q), [float(v) for v in x]) for j, (b, c, cl) in enumerate(preds) for x, q, k in zip(b, c, cl) if k == cls and q >= 0.05]
                for confs, b in group(fnd, 3):
                    f = sum(confs.values()) / 3
                    if f >= M_THR and not any(ov(b, g)[1] >= 0.3 for g in gb[gc == cls]):
                        other = "·".join(sorted({NAMES.get(int(c), str(c)) for g, c in zip(gb, gc) if ov(b, g)[1] >= 0.5}))
                        add("missing", split, ip, img, cls, b, f, conf_A=f"{f:.3f}", conf_ours="", other_label=other)
                for g in gb[gc == cls]:
                    if not any(ov(g, x)[0] >= 0.1 for _, q, x in fnd if q >= O_THR):
                        add("orphan", split, ip, img, cls, g, 0.0, conf_A="", conf_ours="", other_label="")
            print(split, ip.stem, len(rows), flush=True)
    with (OUT / "candidates.csv").open("w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)
    print("완료", len(rows))


if __name__ == "__main__":
    main()
