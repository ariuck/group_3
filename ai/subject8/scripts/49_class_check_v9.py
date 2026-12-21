"""다른 Class 라벨 점검 (v10 준비): 석범 조합 기본 모델(soup3_v6_cp3 x3, 2240)의 예측과 기존 라벨을 비교한다. GPU 전용.

    .venv/bin/python scripts/49_class_check_v9.py

종류 (갈변 제외, Train · Val, Test 안 읽음):
  다른Class = 라벨 Class 와 다른 Class 를 모델 3개 평균 0.30 이상으로 같은 자리(IoU 0.5)에 예측하고, 라벨 Class 확신도는 그 절반 미만
  못찾음    = 라벨은 있는데 같은 Class 예측이 0.10 이상으로 겹치지 않음
  라벨없음  = 모델 3개 평균 0.50 이상인데 그 자리에 같은 Class 라벨이 없음
결과 → reports/06_browning/class_check_v9/<Class>/<종류>/ 확대 사진 + 시트, candidates.csv
"""
import csv, importlib.util, sys
from pathlib import Path
import cv2, numpy as np, torch
ROOT = Path(__file__).resolve().parents[1]; sys.path.insert(0, str(ROOT))
_s = importlib.util.spec_from_file_location("t23", ROOT / "scripts" / "23_eval_tiles_v6.py"); t23 = importlib.util.module_from_spec(_s); _s.loader.exec_module(t23)
Y = ROOT / "data" / "yolo_v9"; OUT = ROOT / "reports" / "06_browning" / "class_check_v9"
SB = Path("/tmp/claude-1000/s/429191555669/scratchpad/sb/ai/subject8/models/history/kimchi_v6")
NAMES = {0: "잎_종이", 1: "플라스틱_돌_금속", 2: "나뭇가지", 3: "벌레", 6: "파_고추"}
W, H = 4848, 2704

def iou(a, b):
    i = max(0, min(a[2], b[2]) - max(a[0], b[0])) * max(0, min(a[3], b[3]) - max(a[1], b[1]))
    return i / max((a[2]-a[0])*(a[3]-a[1]) + (b[2]-b[0])*(b[3]-b[1]) - i, 1e-9)

def fused(preds, cls, box):
    """모델별 같은 Class · IoU 0.5 이상 최고 확신도의 평균"""
    return sum(max([q for x, q, k in zip(*p) if k == cls and iou(x, box) >= 0.5] or [0]) for p in preds) / len(preds)

def main():
    if not torch.cuda.is_available():
        raise SystemExit("GPU 가 없습니다. CPU 로는 돌리지 않습니다.")
    from ultralytics import YOLO
    models = [YOLO(str(SB / f"soup3_v6_cp3_seed{s}.pt")) for s in (123, 7, 42)]
    rows = []
    for split in ("val", "train"):
        for ip in sorted((Y / "images" / split).glob("*.jpg")):
            img = cv2.imread(str(ip)); gb, gc = t23.read_gt(Y / "labels" / split, ip, W, H)
            preds = [t23.predict(m, img, 2240, "0") for m in models]
            for g, c in zip(gb, gc):
                if c not in NAMES: continue
                same = fused(preds, c, g)
                alt = max(((fused(preds, k, g), k) for k in NAMES if k != c), default=(0, None))
                if alt[0] >= 0.30 and same < alt[0] / 2:
                    rows.append((split, ip, img, c, g, "다른Class", f"모델은 {NAMES[alt[1]]} {alt[0]:.2f} · 라벨Class {same:.2f}"))
                elif not any(k == c and q >= 0.10 and iou(x, g) >= 0.1 for p in preds for x, q, k in zip(*p)):
                    rows.append((split, ip, img, c, g, "못찾음", ""))
            for c in NAMES:
                seen = []
                for p in preds:
                    for x, q, k in zip(*p):
                        if k != c or q < 0.3 or any(iou(x, s) >= 0.5 for s in seen): continue
                        seen.append(x); f = fused(preds, c, x)
                        if f >= 0.5 and not any(k2 == c and iou(x, g) >= 0.3 for g, k2 in zip(gb, gc)):
                            rows.append((split, ip, img, c, x, "라벨없음", f"모델 {f:.2f}"))
            print(split, ip.stem, len(rows), flush=True)
    OUT.mkdir(parents=True, exist_ok=True)
    with (OUT / "candidates.csv").open("w", encoding="utf-8-sig", newline="") as f:
        w = csv.writer(f); w.writerow(["no", "class", "kind", "split", "stem", "x1", "y1", "x2", "y2", "note", "decision"])
        groups = {}
        for i, (split, ip, img, c, b, kind, note) in enumerate(rows, 1):
            x1, y1, x2, y2 = map(int, b); w.writerow([i, NAMES[c], kind, split, ip.stem, x1, y1, x2, y2, note, ""])
            m = max(60, int(1.0 * max(x2-x1, y2-y1))); X1, Y1 = max(0, x1-m), max(0, y1-m)
            cr = img[Y1:min(H, y2+m), X1:min(W, x2+m)].copy()
            cv2.rectangle(cr, (x1-X1-3, y1-Y1-3), (x2-X1+3, y2-Y1+3), (0, 0, 255), 2)
            s = 300 / max(cr.shape[:2]); cr = cv2.resize(cr, None, fx=s, fy=s); cr = cv2.copyMakeBorder(cr, 0, 300-cr.shape[0], 0, 300-cr.shape[1], 0)
            cv2.putText(cr, str(i), (5, 34), 0, 1.1, (0, 0, 0), 6); cv2.putText(cr, str(i), (5, 34), 0, 1.1, (0, 255, 255), 3)
            groups.setdefault((NAMES[c], kind), []).append(cr)
    for (cn, kind), tiles in groups.items():
        d = OUT / cn / kind; d.mkdir(parents=True, exist_ok=True)
        for k, i in enumerate(range(0, len(tiles), 30)):
            t = tiles[i:i+30]
            while len(t) < 30: t.append(np.zeros_like(t[0]))
            cv2.imwrite(str(d / f"시트{k+1}.jpg"), np.vstack([np.hstack(t[j:j+6]) for j in range(0, 30, 6)]), [cv2.IMWRITE_JPEG_QUALITY, 90])
    from collections import Counter
    print("완료", len(rows), Counter((NAMES[r[3]], r[5]) for r in rows))

if __name__ == "__main__":
    main()
