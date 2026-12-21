"""갈변을 두 가지로 채점한다 (kimchi_v7 Val): 전체 갈변, 그리고 너무 작거나 흐린 것을 뺀 "눈에 띄는 갈변".

기준 (2026-12-17, v7 모델 점수를 보기 전에 정함). 원본 px 로 잰다.
    긴 변 100 이상 → 포함 · 짧은 변 20 이상이면서 둘레보다 10%p 이상 어두움 → 포함 · 15 ~ 19 이면서 20%p 이상 → 포함
빠진 갈변은 없는 셈 치지 않고 무시한다. 모델이 찾아도 맞음 · 틀림 어느 쪽으로도 세지 않고, 못 찾아도 놓침이 아니다.

    .venv/bin/python scripts/37_visible_browning_eval.py count                      # 기준에 맞는 라벨 수만 (GPU 안 씀)
    .venv/bin/python scripts/37_visible_browning_eval.py eval <기본 실행>[:<전담 실행>] ...

결과 → reports/06_browning/val_<v7|v8>_visible_metrics.csv (--data, 기본 v7). Val 만 읽는다 (Test · Bridge 는 읽지 않는다).
"""
import argparse
import csv
import importlib.util
import sys
from pathlib import Path

import cv2
import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
_spec = importlib.util.spec_from_file_location("tiles_v6", ROOT / "scripts" / "31_browning_tiles_v6.py")
t31 = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(t31)
t23, B5, W, H = t31.t23, t31.B5, t31.W, t31.H
from src import registry  # noqa: E402
from ultralytics.utils.metrics import ap_per_class, box_iou  # noqa: E402

V7 = ROOT / "data" / "yolo_v7"   # --data 로 바뀐다
OUT = ROOT / "reports" / "06_browning" / "val_v7_visible_metrics.csv"


def use(ver):
    global V7, OUT
    V7, OUT = ROOT / "data" / f"yolo_{ver}", ROOT / "reports" / "06_browning" / f"val_{ver}_visible_metrics.csv"


def darkness(img, box):
    """둘레 밝기(중앙값) − 박스 안 어두운 쪽 밝기(하위 20%), %p"""
    x1, y1, x2, y2 = (int(round(float(v))) for v in box)
    m = max(8, min(x2 - x1, y2 - y1) // 2)
    X1, Y1, X2, Y2 = max(0, x1 - m), max(0, y1 - m), min(img.shape[1], x2 + m), min(img.shape[0], y2 + m)
    v = cv2.cvtColor(img[Y1:Y2, X1:X2], cv2.COLOR_BGR2HSV)[..., 2] / 2.55
    inside = np.zeros(v.shape, bool)
    inside[max(0, y1 - Y1):y2 - Y1, max(0, x1 - X1):x2 - X1] = True
    return float(np.median(v[~inside]) - np.percentile(v[inside], 20))


def is_visible(img, box):
    w, h = round(float(box[2] - box[0])), round(float(box[3] - box[1]))
    if max(w, h) >= 100:
        return True
    if min(w, h) < 15:
        return False
    return darkness(img, box) >= (10 if min(w, h) >= 20 else 20)


def match_visible(pred, gt, vis):
    """갈변 예측(확신도 무관)과 갈변 정답 → (맞음, 무시). 둘 다 [예측, IoU 기준 10개]"""
    cls = lambda n: np.full(n, B5)  # noqa: E731
    hit = t23.match(pred, cls(len(pred)), gt[vis], cls(int(vis.sum())))
    if len(pred) == 0 or vis.all():
        return hit, np.zeros_like(hit)
    import torch
    iou = box_iou(torch.from_numpy(gt[~vis]).float(), torch.from_numpy(pred).float()).numpy().max(0)
    return hit, (iou[:, None] >= t23.IOUV[None]) & ~hit


def visible_ap(stats):
    """[(맞음, 무시, 확신도, 정답 수)] → 갈변 AP50, AP50-95"""
    hit, ign = np.concatenate([s[0] for s in stats]), np.concatenate([s[1] for s in stats])
    conf, n = np.concatenate([s[2] for s in stats]), sum(s[3] for s in stats)
    ap = []
    for i in range(hit.shape[1]):
        k = ~ign[:, i]
        if n == 0 or not hit[k, i].any():
            ap.append(0.0)
            continue
        r = ap_per_class(hit[k][:, [i]], conf[k], np.zeros(int(k.sum())), np.zeros(n))
        ap.append(float(r[5][0, 0]))
    return ap[0], float(np.mean(ap))


def val_set(limit=None):
    imgs = sorted((V7 / "images" / "val").glob("*.jpg"))
    if len(imgs) != 104:
        sys.exit(f"{V7} 가 없습니다. scripts/35_build_kimchi_v7.py · 39_build_kimchi_v8.py 를 먼저 실행하세요.")
    for p in imgs[:limit]:
        img = cv2.imread(str(p))
        gb, gc = t23.read_gt(V7 / "labels" / "val", p, W, H)
        b = gb[gc == B5]
        yield img, gb, gc, b, np.array([is_visible(img, x) for x in b], bool)


def evaluate(pairs, device, limit):
    from ultralytics import YOLO
    names, data, rows = t23.val_split()[2], None, []
    for pair in pairs:
        base_run, _, tile_run = pair.partition(":")
        base = YOLO(str(registry.find_weight(base_run)))
        tile = YOLO(str(registry.find_weight(tile_run))) if tile_run else None
        modes = ("base", "add") if tile else ("base",)
        full, vis, cnt = {m: [] for m in modes}, {m: [] for m in modes}, {m: np.zeros(3, int) for m in modes}
        n_img = 0
        for img, gb, gc, b, v in val_set(limit):
            n_img += 1
            p = t23.predict(base, img, 2240, device)
            parts = []
            for x0, y0, x1, y1 in (t31.windows() if tile else []):
                q, c, cl = t23.predict(tile, img[y0:y1, x0:x1], t31.T, device)
                k = cl == B5
                parts.append((q[k] + np.array([x0, y0, x0, y0], np.float32), c[k], cl[k]))
            for m in modes:
                q = p if m == "base" else t23.merge([p] + parts)
                full[m].append((t23.match(q[0], q[2], gb, gc), q[1], q[2], gc))
                k = q[2] == B5
                hit, ign = match_visible(q[0][k], b, v)
                vis[m].append((hit, ign, q[1][k], int(v.sum())))
                s = q[1][k] >= 0.5
                cnt[m] += [hit[s, 0].sum(), (~hit[s, 0] & ~ign[s, 0]).sum(), ign[s, 0].sum()]
        for m in modes:
            r = {x["class_id"]: x for x in t23.score(full[m], names)}
            ap50, ap = visible_ap(vis[m])
            cls = {c: x["map50_95"] for c, x in r.items() if c != "all"}
            rows.append({"base_run": base_run, "tile_run": tile_run, "mode": m, "images": n_img,
                         "all_map50_95": f"{r['all']['map50_95']:.4f}", "browning_map50_95": f"{cls.get(B5, 0):.4f}",
                         "browning_n": r.get(B5, {}).get("instances", 0),
                         "all_map50_95_visible": f"{np.mean([*(a for c, a in cls.items() if c != B5), ap]):.4f}",
                         "visible_map50": f"{ap50:.4f}", "visible_map50_95": f"{ap:.4f}", "visible_n": sum(s[3] for s in vis[m]),
                         "visible_tp50": cnt[m][0], "visible_fp50": cnt[m][1], "visible_ignored50": cnt[m][2]})
            print(rows[-1], flush=True)
    if limit:
        return
    old, key = [], lambda r: (r["base_run"], r["tile_run"], r["mode"])
    if OUT.is_file():
        with OUT.open(encoding="utf-8") as f:
            old = [r for r in csv.DictReader(f) if key(r) not in {key(x) for x in rows}]
    with OUT.open("w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(old + rows)


def main():
    ap = argparse.ArgumentParser(description="눈에 띄는 갈변 채점")
    ap.add_argument("cmd", choices=["count", "eval"])
    ap.add_argument("items", nargs="*")
    ap.add_argument("--device", default="0")
    ap.add_argument("--limit", type=int, help="앞 N장만 시험 (CSV 에 남기지 않음)")
    ap.add_argument("--data", choices=["v7", "v8"], default="v7", help="채점할 Val 라벨")
    a = ap.parse_args()
    use(a.data)
    if a.cmd == "eval":
        if not a.items:
            ap.error("채점할 실행 이름이 필요합니다.")
        return evaluate(a.items, a.device, a.limit)
    v = np.concatenate([s[4] for s in val_set(a.limit)])
    print(f"Val 갈변 {len(v)}개 중 눈에 띄는 갈변 {int(v.sum())}개")


if __name__ == "__main__":
    main()
