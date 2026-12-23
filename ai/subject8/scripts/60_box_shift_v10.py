"""모델 박스와 사람 라벨 사이의 일정한 치우침(px)을 Train 사진에서만 잰다 → 최종 조합의 박스 보정값.

    .venv/bin/python scripts/60_box_shift_v10.py [사진 수=120]
기본 모델 3개 × 네 방향 뒤집기 (뒤집기를 평균하므로 모델이 한쪽으로 미는 버릇은 상쇄되고, 라벨 쪽 치우침만 남는다).
Val · Test 는 읽지 않는다.
"""
import os
import pickle
import random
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

from src import registry  # noqa: E402
from src.ensemble import EnsembleDetector  # noqa: E402

NAMES = {0: "잎/종이", 1: "플라스틱", 2: "나뭇가지", 3: "벌레", 5: "갈변", 6: "파/고추"}


def main(n):
    files = sorted((ROOT / "data/yolo_v10/images/train").glob("*.jpg"))
    files = sorted(random.Random(0).sample(files, n))
    det = EnsembleDetector([registry.find_weight(f"soup3_v6_cp3_seed{s}") for s in (123, 7, 42)], wbf_iou=0.8)
    rows = []
    with ThreadPoolExecutor(3) as ex:
        for k in range(0, n, 6):
            for f, im in zip(files[k:k + 6], ex.map(lambda p: cv2.imread(str(p)), files[k:k + 6])):
                b, c, cl = det.predict_raw(im)
                h, w = im.shape[:2]
                lab = ROOT / "data/yolo_v10/labels/train" / f"{f.stem}.txt"
                for t in lab.read_text().splitlines():
                    if not t.strip():
                        continue
                    v = list(map(float, t.split()))
                    g = np.array([(v[1] - v[3] / 2) * w, (v[2] - v[4] / 2) * h, (v[1] + v[3] / 2) * w, (v[2] + v[4] / 2) * h])
                    m = (cl == int(v[0])) & (c >= 0.2)
                    if m.any():
                        u = box_iou(torch.tensor(g[None]), torch.tensor(b[m], dtype=torch.float64))[0]
                        if u.max() > 0.6:
                            rows.append((int(v[0]), *(g - b[m][int(u.argmax())])))
    a = np.array(rows)
    pickle.dump(a, open(ROOT / "data/yolo_v10_cache/train_shift.pkl", "wb"))
    print("정답 − 예측 (px, 중앙값) 왼쪽 위 오른쪽 아래")
    for c, name in NAMES.items():
        q = a[a[:, 0] == c, 1:]
        if len(q):
            print(f"  {name:6s} {len(q):4d}개", np.median(q, 0).round(2))
    q = a[a[:, 0] != 5, 1:]
    rng = np.random.default_rng(0)
    bs = np.array([np.median(q[rng.integers(0, len(q), len(q))], 0) for _ in range(500)])
    print("  갈변 외 전체", len(q), np.median(q, 0).round(2), "90% 구간", np.percentile(bs, [5, 95], 0).round(2).tolist())


if __name__ == "__main__":
    main(int(sys.argv[1]) if len(sys.argv) > 1 else 120)
