"""학습 없이 모델을 합쳐 Validation 104장으로 채점한다: 가중치 평균 · 앙상블(WBF).

    # 1) 가중치 평균: 같은 모델에서 이어 학습한 모델들 → 모델 1개 (추론 속도는 단일 모델과 같다)
    .venv/bin/python scripts/29_fuse_models_v6.py average                     # seed 5개 전부 (아래 SOUPS)
    .venv/bin/python scripts/29_fuse_models_v6.py average --only soup3_v6_seed1

    # 2) 채점: 실행 1개면 그대로, 2개 이상이면 박스를 합친다 (느리다: 모델 수만큼)
    .venv/bin/python scripts/29_fuse_models_v6.py eval soup3_v6_seed1
    .venv/bin/python scripts/29_fuse_models_v6.py eval soup3_v6_seed42 soup3_v6_seed1 soup3_v6_seed2 [--method wbf|nms]

    # 3) 뒤집기: 모델마다 사진을 원본 · 좌우 · 상하 · 둘 다 뒤집어 네 번 보고 합친다 (모델 1개에도 쓸 수 있다. 추론 4배)
    .venv/bin/python scripts/29_fuse_models_v6.py eval soup3_v6_seed1 --flip

다른 사람 브랜치에만 있는 Weight 는 EXTRA_WEIGHTS 폴더에 <실행>.pt 로 꺼내 두면 찾는다 (27_eval_tta_ensemble_v6.py 와 같은 방식).

결과:
    models/history/kimchi_v6/soup3_v6_seed*.pt             평균 Weight
    reports/06_browning/val_fusion_metrics.csv             방식 × Class 지표 (같은 조합은 새 값으로 바꾼다)
Frozen Test · Bridge Holdout 은 읽지 않는다 (split="val" 고정).
"""
import argparse
import csv
import os
import sys
import time
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))
os.chdir(PROJECT_ROOT)

import numpy as np  # noqa: E402
import torch  # noqa: E402
from torchvision.ops import batched_nms  # noqa: E402
from ultralytics.models.yolo.detect import DetectionValidator  # noqa: E402
from ultralytics.utils.metrics import ap_per_class, box_iou  # noqa: E402

from src import registry  # noqa: E402
from src.fusion import FLIPS, average_weights, flip_images, unflip_boxes, weighted_box_fusion  # noqa: E402

DATA_YAML = PROJECT_ROOT / "configs" / "dataset_v6.yaml"
OUT_CSV = PROJECT_ROOT / "reports" / "06_browning" / "val_fusion_metrics.csv"
DATA_TAG = "v6"   # eval --data v8 이면 kimchi_v8 Val (갈변 61개) 로 채점하고 val_v8_fusion_metrics.csv 에 적는다
FIELDS = ["models", "method", "n_models", "imgsz", "images", "class_id", "class_name", "instances",
          "precision", "recall", "map50", "map50_95", "ms_per_image"]
IMGSZ = 2240
NMS_IOU = 0.7  # ultralytics val 기본값

# seed 마다 같은 B+합성 모델에서 마무리 조건만 바꾼 3개: 실제 사진만 · 실제+합성 50장 · 거기에 box 손실 10
SOUPS = {f"soup3_v6_seed{s}": [f"exp{100 + i}_v6_cp2_ftreal{x}", f"exp{105 + i}_v6_cp2_ftsyn50{x}", f"exp{110 + i}_v6_cp2_ftsyn50_box10{x}"]
         for i, (s, x) in enumerate([(123, "_seed123"), (7, "_seed7"), (42, ""), (1, "_seed1"), (2, "_seed2")])}

# exp200~202 (반점 합성 보완 + 이물 배추 위 합성) 를 같은 세 조건으로 마무리한 3개
SOUPS.update({f"soup3_v6_cp3_seed{s}": [f"exp{203 + i}_v6_cp3_ftreal{x}", f"exp{206 + i}_v6_cp3_ftsyn50{x}", f"exp{209 + i}_v6_cp3_ftsyn50_box10{x}"]
              for i, (s, x) in enumerate([(123, "_seed123"), (7, "_seed7"), (42, "")])})

# exp200 seed123 에서 마무리한 것 전부: 위 3개 + 즉석 합성(exp213), + 합성 3000장(exp212)
SOUPS["soup4_v6_cp3_seed123"] = ["exp203_v6_cp3_ftreal_seed123", "exp206_v6_cp3_ftsyn50_seed123", "exp209_v6_cp3_ftsyn50_box10_seed123",
                                 "exp213_v6_cp3_ftonline_seed123"]
SOUPS["soup5_v6_cp3_seed123"] = SOUPS["soup4_v6_cp3_seed123"] + ["exp212_v6_cp3_ftsyn3000_seed123"]


def find_weight(run):
    extra = os.environ.get("EXTRA_WEIGHTS")
    if not registry.weight_path(run).is_file() and extra and (Path(extra) / f"{run}.pt").is_file():
        return Path(extra) / f"{run}.pt"
    return registry.find_weight(run)


class CaptureValidator(DetectionValidator):
    """채점은 그대로 하면서 사진마다 예측과 정답을 남긴다"""

    flip = "none"

    def preprocess(self, batch):
        batch = super().preprocess(batch)
        batch["img"] = flip_images(batch["img"], self.flip)
        self.hw = batch["img"].shape[2:]
        return batch

    def postprocess(self, preds):
        out = super().postprocess(preds)
        for o in out:
            o["bboxes"] = unflip_boxes(o["bboxes"], self.flip, *self.hw)
        return out

    def init_metrics(self, model):
        super().init_metrics(model)
        self.captured = {}

    def update_metrics(self, preds, batch):
        for i, p in enumerate(preds):
            gt = self._prepare_batch(i, batch)
            self.captured[Path(batch["im_file"][i]).name] = (
                tuple(p[k].float().cpu().numpy() for k in ("bboxes", "conf", "cls")), (gt["bboxes"].float().cpu(), gt["cls"].cpu()))
        super().update_metrics(preds, batch)


CACHE_DIR = PROJECT_ROOT / "runs" / "eval" / "fuse_cache"   # 모델 · 뒤집기별 Val 예측 (Weight 크기 · 시각이 바뀌면 다시 계산)


def predict_val(run, flip="none"):
    """→ {사진: (예측, 정답)}, Class 이름, 추론 시간(ms/장), 채점기. 같은 Weight · 뒤집기는 캐시에서 읽는다."""
    w = find_weight(run)
    st = w.stat()
    cache = CACHE_DIR / f"{'' if DATA_TAG == 'v6' else DATA_TAG + '_'}{run}_{flip}_{st.st_size}_{int(st.st_mtime)}.pt"   # 정답이 들어 있어 데이터 버전별
    if cache.is_file():
        c = torch.load(cache, weights_only=False)
        v = CaptureValidator(args=dict(data=str(DATA_YAML), split="val", iou=NMS_IOU))   # 맞추기(match_predictions)에만 쓴다
        return c["captured"], c["names"], c["ms"], v
    v = CaptureValidator(args=dict(data=str(DATA_YAML), split="val", imgsz=IMGSZ, batch=1, rect=False, iou=NMS_IOU, plots=False,
                                   verbose=False, project=str(PROJECT_ROOT / "runs" / "eval"), name=f"fuse_{run}", exist_ok=True))
    v.flip = flip
    v(model=str(w))
    ms = sum(v.metrics.speed[k] for k in ("preprocess", "inference", "postprocess"))
    CACHE_DIR.mkdir(parents=True, exist_ok=True)
    torch.save({"captured": v.captured, "names": v.names, "ms": ms}, cache)
    return v.captured, v.names, ms, v


def nms_merge(preds):
    b, c, cl = (torch.from_numpy(np.concatenate([p[i] for p in preds])) for i in range(3))
    keep = batched_nms(b, c, cl.long(), NMS_IOU)[:300]
    return b[keep].numpy(), c[keep].numpy(), cl[keep].numpy()


def evaluate(runs, method, flips=("none",)):
    caps, ms = [], 0.0
    for r, f in ((r, f) for r in runs for f in flips):
        cap, names, t, v = predict_val(r, f)
        caps.append(cap)
        ms += t
    merge = None if len(caps) == 1 else weighted_box_fusion if method == "wbf" else nms_merge
    tp, conf, cls, gts, fuse_s = [], [], [], [], 0.0
    for img, (pred, (gt_box, gt_cls)) in caps[0].items():
        if merge:
            t0 = time.perf_counter()
            pred = merge([c[img][0] for c in caps])
            fuse_s += time.perf_counter() - t0
        box, cf, cl = (torch.as_tensor(x) for x in pred)
        hit = np.zeros((len(box), 10), bool)
        if len(box) and len(gt_cls):
            hit = v.match_predictions(cl, gt_cls, box_iou(gt_box, box)).cpu().numpy()
        tp.append(hit); conf.append(cf.numpy()); cls.append(cl.numpy()); gts.append(gt_cls.numpy())  # noqa: E702
    gts = np.concatenate(gts)
    p, r, _, ap, ids = ap_per_class(np.concatenate(tp), np.concatenate(conf), np.concatenate(cls), gts)[2:7]
    base = {"models": "+".join(runs), "method": (method if merge else "single") + (f"+flip{len(flips)}" if len(flips) > 1 else ""), "n_models": len(runs), "imgsz": IMGSZ,
            "images": len(caps[0]), "ms_per_image": round(ms + fuse_s / len(caps[0]) * 1000)}
    num = lambda x: round(float(x), 4)  # noqa: E731
    rows = [{**base, "class_id": "all", "class_name": "all", "instances": len(gts), "precision": num(p.mean()), "recall": num(r.mean()),
             "map50": num(ap[:, 0].mean()), "map50_95": num(ap.mean())}]
    return rows + [{**base, "class_id": int(c), "class_name": names[int(c)], "instances": int((gts == c).sum()), "precision": num(p[i]),
                    "recall": num(r[i]), "map50": num(ap[i, 0]), "map50_95": num(ap[i].mean())} for i, c in enumerate(ids)]


def save(rows):
    key = lambda r: (r["models"], r["method"])  # noqa: E731
    new = {key(r) for r in rows}
    old = []
    if OUT_CSV.exists():
        with OUT_CSV.open(encoding="utf-8") as f:
            old = [r for r in csv.DictReader(f) if key(r) not in new]
    with OUT_CSV.open("w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=FIELDS)
        w.writeheader()
        w.writerows(old + rows)


def main():
    ap = argparse.ArgumentParser(description="모델 합치기 (학습 없음): 가중치 평균 · 앙상블")
    sub = ap.add_subparsers(dest="cmd", required=True)
    a = sub.add_parser("average", help="가중치 평균 모델 만들기")
    a.add_argument("--only", nargs="+", choices=list(SOUPS), default=list(SOUPS))
    e = sub.add_parser("eval", help="Val 104장 채점")
    e.add_argument("runs", nargs="+")
    e.add_argument("--method", choices=["wbf", "nms"], default="wbf", help="2개 이상일 때 박스를 합치는 방법")
    e.add_argument("--flip", action="store_true", help="모델마다 네 방향(원본 · 좌우 · 상하 · 둘 다)으로 보고 합친다")
    e.add_argument("--data", choices=["v6", "v8"], default="v6", help="채점할 Val 라벨 (v8: 작은 갈변까지 다시 라벨링, 갈변 15 → 61개)")
    args = ap.parse_args()
    if getattr(args, "data", "v6") != "v6":
        global DATA_YAML, OUT_CSV, DATA_TAG
        DATA_TAG = args.data
        DATA_YAML = PROJECT_ROOT / "configs" / f"dataset_{args.data}.yaml"
        OUT_CSV = OUT_CSV.with_name(f"val_{args.data}_fusion_metrics.csv")
    if args.cmd == "average":
        for name in args.only:
            out = registry.weight_path(name)
            if out.exists():
                print(f" 건너뜀 (이미 있음): {name}")
                continue
            average_weights([find_weight(r) for r in SOUPS[name]], out)
            print(f" {name} ← {' + '.join(SOUPS[name])}")
        return
    if len(set(args.runs)) != len(args.runs):
        ap.error("같은 실행을 두 번 넣었습니다.")
    rows = evaluate(args.runs, args.method, tuple(FLIPS) if args.flip else ("none",))
    save(rows)
    by = {r["class_id"]: r for r in rows}
    print(f"{rows[0]['method']} · {' + '.join(args.runs)}\n 전체 {by['all']['map50_95']:.4f} · 잎/종이 {by[0]['map50_95']:.4f} · "
          f"갈변 {by[5]['map50_95']:.4f} (Recall {by[5]['recall']:.3f}) · {rows[0]['ms_per_image']} ms/장\n"
          f"기록: {OUT_CSV.relative_to(PROJECT_ROOT)}")


if __name__ == "__main__":
    main()
