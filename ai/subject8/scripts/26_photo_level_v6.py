"""사진 단위 판정 정확도 (Val 104장, 학습 없음).

박스 mAP 와 별개로, 서비스 판정 규칙(drf/kimchi/services.py)처럼 "사진에 그 Class 가 있다고 판단했는가"를 사진 단위로 채점한다.
  - 판정 기준 conf 0.50 = DecisionRule 기본 ng_threshold (확정 이물). Class 0~3 · 5 · 6 이 이물 (Class 4 미사용).
  - Val 104장은 모두 이물이 있는 사진이다 (정상 사진 0장). 그래서 "NG/OK 판정 정확도"는 오검출(정상을 NG)을 잴 수 없어 참고로만 둔다.
  - 대신 Class 별 "있음/없음" 정확도를 잰다: 그 Class 가 있는 사진은 찾았는지, 없는 사진에서는 잘못 띄우지 않았는지.

    .venv/bin/python scripts/26_photo_level_v6.py exp066_v6_s_imgsz2240_aug_seed123 exp072_v6_cp2_seed123 ...
    .venv/bin/python scripts/26_photo_level_v6.py --merge exp066_v6_s_imgsz2240_aug_seed123:exp072_v6_cp2_seed123 ...

예측(conf 0.25 이상)은 reports/06_browning/photo_preds/<실행>.json 에 저장해 다시 돌릴 때 재사용한다.
결과 → reports/06_browning/val_photo_metrics.csv
"""
import argparse
import csv
import json
import os
import sys
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
os.chdir(ROOT)
VAL_IMG = ROOT / "data" / "yolo_v6" / "images" / "val"
VAL_LBL = ROOT / "data" / "yolo_v6" / "labels" / "val"
PRED_DIR = ROOT / "reports" / "06_browning" / "photo_preds"
OUT = ROOT / "reports" / "06_browning" / "val_photo_metrics.csv"
CLASSES = {0: "leaf_paper", 1: "plastic_stone_metal", 2: "branch", 3: "insect", 5: "disease_browning", 6: "green_onion_pepper"}
NG_CONF = 0.50


def weight_for(run):
    for p in (ROOT / "models" / "history" / "kimchi_v6" / f"{run}.pt", ROOT / "models" / "improved" / f"{run}.pt",
              ROOT / "models" / "history" / f"{run}.pt", ROOT / "runs" / run / "weights" / "best.pt"):
        if p.is_file():
            return p
    raise FileNotFoundError(run)


def predict(run, device):
    out = PRED_DIR / f"{run}.json"
    if out.is_file():
        return json.loads(out.read_text())
    from ultralytics import YOLO
    model = YOLO(str(weight_for(run)))
    args = ROOT / "runs" / run / "args.yaml"  # 학습 때와 같은 imgsz 로 추론 (없으면 2240)
    imgsz = int(yaml.safe_load(args.read_text(encoding="utf-8"))["imgsz"]) if args.is_file() else 2240
    preds = {}
    for img in sorted(VAL_IMG.glob("*.jpg")):
        r = model.predict(str(img), imgsz=imgsz, conf=0.25, device=device, verbose=False)[0]
        preds[img.stem] = [[int(c), round(float(s), 4)] for c, s in zip(r.boxes.cls.tolist(), r.boxes.conf.tolist())]
    PRED_DIR.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(preds))
    return preds


def truth():
    gt = {}
    for f in sorted(VAL_LBL.glob("*.txt")):
        gt[f.stem] = {int(l.split()[0]) for l in f.read_text().splitlines() if l.strip()}
    return gt


def score(name, preds, gt):
    row = {"run": name, "images": len(gt), "conf": NG_CONF}
    pred_sets = {k: {c for c, s in preds.get(k, []) if s >= NG_CONF and c in CLASSES} for k in gt}
    # NG 판정 (참고): 정상 사진이 없으므로 = 이물 사진을 NG 로 본 비율
    row["ng_photo_recall"] = round(sum(1 for k in gt if pred_sets[k]) / len(gt), 4)
    accs = []
    for c, cname in CLASSES.items():
        pos = [k for k in gt if c in gt[k]]
        neg = [k for k in gt if c not in gt[k]]
        tp = sum(1 for k in pos if c in pred_sets[k])
        fp = sum(1 for k in neg if c in pred_sets[k])
        acc = (tp + len(neg) - fp) / len(gt)
        accs.append(acc)
        row[f"{cname}_acc"] = round(acc, 4)
        row[f"{cname}_found"] = f"{tp}/{len(pos)}"
        row[f"{cname}_false"] = f"{fp}/{len(neg)}"
    row["class_presence_acc_mean"] = round(sum(accs) / len(accs), 4)
    row["exact_match"] = round(sum(1 for k in gt if pred_sets[k] == (gt[k] & set(CLASSES))) / len(gt), 4)
    return row


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("runs", nargs="*")
    ap.add_argument("--merge", nargs="*", default=[], help="B실행:B+합성실행 — 갈변은 뒤 모델, 나머지 Class 는 앞 모델")
    ap.add_argument("--device", default="cpu")
    a = ap.parse_args()
    gt = truth()
    rows = []
    for run in a.runs:
        rows.append(score(run, predict(run, a.device), gt))
        print(rows[-1], flush=True)
    for pair in a.merge:
        b, cp = pair.split(":")
        pb, pc = predict(b, a.device), predict(cp, a.device)
        merged = {k: [p for p in pb.get(k, []) if p[0] != 5] + [p for p in pc.get(k, []) if p[0] == 5] for k in gt}
        rows.append(score(f"merge[{b}+{cp}]", merged, gt))
        print(rows[-1], flush=True)
    old = []
    if OUT.is_file():
        names = {r["run"] for r in rows}
        old = [r for r in csv.DictReader(OUT.open(encoding="utf-8")) if r["run"] not in names]
    allrows = old + rows
    with OUT.open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
        w.writeheader()
        w.writerows(allrows)
    print("→", OUT.relative_to(ROOT))


if __name__ == "__main__":
    sys.exit(main())
