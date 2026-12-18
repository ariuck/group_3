"""학습 없이 추론 방식만 바꿔 Val 104장으로 채점: TTA · 여러 seed 모델 앙상블.

    .venv/bin/python scripts/27_eval_tta_ensemble_v6.py --tta exp074_v6_cp2 ...
    .venv/bin/python scripts/27_eval_tta_ensemble_v6.py --ensemble exp072_v6_cp2_seed123 exp073_v6_cp2_seed7 exp074_v6_cp2 [--tta]

- TTA: ultralytics augment=True (좌우반전 · 크기 0.83 · 0.67 세 번 추론을 합침).
- 앙상블: ultralytics Ensemble — 모델마다 예측한 박스를 모두 모아 NMS 한 번 (모델 수만큼 느려진다).
결과 → reports/06_browning/val_infer_metrics.csv (run 칸에 방식 표시). Test · Bridge 는 읽지 않는다.
"""
import argparse
import csv
import os
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
os.chdir(ROOT)
DATA_YAML = ROOT / "configs" / "dataset_v6.yaml"
OUT = ROOT / "reports" / "06_browning" / "val_infer_metrics.csv"
FIELDS = ["run", "imgsz", "class_id", "class_name", "images", "instances", "precision", "recall", "map50", "map50_95", "ms_per_image"]


def weight(run):
    """보관 Weight. 다른 사람 브랜치에만 있는 Weight 는 EXTRA_WEIGHTS 폴더에 꺼내 두고 쓴다 (git show origin/main:<경로> > 폴더/파일)."""
    p = ROOT / "models" / "history" / "kimchi_v6" / f"{run}.pt"
    extra = os.environ.get("EXTRA_WEIGHTS")
    if not p.is_file() and extra and (Path(extra) / f"{run}.pt").is_file():
        return Path(extra) / f"{run}.pt"
    return p


def rows_from(metrics, name, imgsz, ms):
    out = [{"run": name, "imgsz": imgsz, "class_id": "all", "class_name": "all", "images": 104, "instances": int(sum(metrics.nt_per_class)),
            "precision": round(float(metrics.box.mp), 4), "recall": round(float(metrics.box.mr), 4),
            "map50": round(float(metrics.box.map50), 4), "map50_95": round(float(metrics.box.map), 4), "ms_per_image": ms}]
    idx = {int(c): i for i, c in enumerate(metrics.box.ap_class_index)}
    for cid, cname in metrics.names.items():
        if cid not in idx:
            continue
        p, r, a50, a = metrics.box.class_result(idx[cid])
        out.append({"run": name, "imgsz": imgsz, "class_id": cid, "class_name": cname, "images": int(metrics.nt_per_image[cid]),
                    "instances": int(metrics.nt_per_class[cid]), "precision": round(float(p), 4), "recall": round(float(r), 4),
                    "map50": round(float(a50), 4), "map50_95": round(float(a), 4), "ms_per_image": ms})
    return out


def run_val(model_or_path, name, imgsz, augment):
    from ultralytics import YOLO
    from ultralytics.models.yolo.detect import DetectionValidator
    t0 = time.perf_counter()
    if isinstance(model_or_path, (str, Path)):
        m = YOLO(str(model_or_path)).val(data=str(DATA_YAML), split="val", imgsz=imgsz, batch=1, augment=augment,
                                         plots=False, verbose=False, project=str(ROOT / "runs" / "eval"), name=f"infer_{name}", exist_ok=True)
    else:
        v = DetectionValidator(args=dict(data=str(DATA_YAML), split="val", imgsz=imgsz, batch=1, augment=augment, plots=False,
                                         verbose=False, project=str(ROOT / "runs" / "eval"), name=f"infer_{name}", exist_ok=True))
        v(model=model_or_path)
        m = v.metrics
    ms = round((time.perf_counter() - t0) / 104 * 1000)
    return rows_from(m, name, imgsz, ms)


def save(rows):
    names = {r["run"] for r in rows}
    old = [r for r in csv.DictReader(OUT.open(encoding="utf-8"))] if OUT.is_file() else []
    old = [r for r in old if r["run"] not in names]
    with OUT.open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=FIELDS)
        w.writeheader()
        w.writerows(old + rows)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--tta", nargs="*", default=None, help="TTA 로 채점할 실행들 (--ensemble 과 함께 쓰면 앙상블에 TTA)")
    ap.add_argument("--ensemble", nargs="*", default=None)
    ap.add_argument("--imgsz", type=int, default=2240)
    a = ap.parse_args()
    rows = []
    if a.ensemble:
        from ultralytics.nn.tasks import load_checkpoint, Ensemble
        import torch
        ens = Ensemble()
        for r in a.ensemble:
            ens.append(load_checkpoint(str(weight(r)), device="cpu")[0].float().eval())
        ens.stride = ens[-1].stride
        ens.names = ens[-1].names
        ens.nc = ens[-1].nc
        ens.yaml = ens[-1].yaml
        ens.args = ens[-1].args
        aug = a.tta is not None
        name = "ens[" + "+".join(r[:6] for r in a.ensemble) + "]" + ("+tta" if aug else "")
        rows += run_val(ens, name, a.imgsz, aug)
    elif a.tta:
        for r in a.tta:
            rows += run_val(weight(r), f"{r}+tta", a.imgsz, True)
            save(rows)
    save(rows)
    for r in rows:
        if r["class_name"] in ("all", "disease_browning", "leaf_paper"):
            print(r["run"], r["class_name"], r["map50_95"], "R", r["recall"], f"{r['ms_per_image']}ms", flush=True)


if __name__ == "__main__":
    sys.exit(main())
