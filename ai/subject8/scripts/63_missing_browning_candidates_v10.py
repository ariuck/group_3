"""Train · Val 에서 라벨이 빠진 갈변 후보를 모은다 (사람 판정용). Test · Bridge 는 읽지 않는다.

    .venv/bin/python scripts/63_missing_browning_candidates_v10.py <train|val>
두 가지로 찾는다: ① 갈변 전담 모델 2개가 낮은 신뢰도(0.01 이상)로라도 본 곳 ② 모델 없이, 주변보다 뚜렷하게 어두운 갈색 작은 얼룩.
저장: data/yolo_v10_cache/miss_<split>.pkl = (사진, 박스, 신뢰도(②는 0), 진하기, 크기 px)
"""
import importlib.util
import os
import pickle
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
os.chdir(ROOT)
import cv2  # noqa: E402
import numpy as np  # noqa: E402
import torch  # noqa: E402
from torchvision.ops import nms  # noqa: E402

MODELS = ("exp236_v7_megasynth_seed42", "exp269_v8_cp2ep80_megasynth_seed42")
MIN_PX, MAX_PX, MIN_CONTRAST = 12, 120, 18


def blobs(im):
    """배추 위의 어두운 갈색 얼룩: 주변(41px 중앙값)보다 L 이 18 이상 어둡고, 초록이 아닌 것"""
    s = cv2.resize(im, None, fx=0.5, fy=0.5, interpolation=cv2.INTER_AREA)
    lab = cv2.cvtColor(s, cv2.COLOR_BGR2LAB).astype(np.int16)
    bg = cv2.medianBlur(lab[..., 0].astype(np.uint8), 41).astype(np.int16)
    m = ((bg - lab[..., 0] >= MIN_CONTRAST) & (lab[..., 1] >= 120) & (bg > 120)).astype(np.uint8)
    n, _, st, _ = cv2.connectedComponentsWithStats(cv2.dilate(m, np.ones((3, 3), np.uint8)))
    b = st[1:]
    b = b[(b[:, 4] >= 12) & (np.maximum(b[:, 2], b[:, 3]) * 2 >= MIN_PX) & (np.maximum(b[:, 2], b[:, 3]) * 2 <= MAX_PX)]
    return np.stack([b[:, 0], b[:, 1], b[:, 0] + b[:, 2], b[:, 1] + b[:, 3]], 1).astype(np.float32) * 2 if len(b) else np.zeros((0, 4), np.float32)


def contrast(L, x):
    x = x.astype(int)
    p = max(6, (x[2] - x[0]) // 2)
    a, i = L[max(0, x[1] - p):x[3] + p, max(0, x[0] - p):x[2] + p], L[x[1]:x[3], x[0]:x[2]]
    return float(np.median(a) - np.percentile(i, 20)) if i.size else 0.0


@torch.inference_mode()
def main(split):
    s = importlib.util.spec_from_file_location("b58", ROOT / "scripts/58_base_search_v10.py")
    b58 = importlib.util.module_from_spec(s)
    s.loader.exec_module(b58)
    from src import registry
    from src.ensemble import EnsembleDetector
    ms = [EnsembleDetector([registry.find_weight(n)], 2240, ["none"]).models[0] for n in MODELS]
    files, out, t = sorted((ROOT / f"data/yolo_v10/images/{split}").glob("*.jpg")), [], time.time()
    with ThreadPoolExecutor(4) as ex:
        for k in range(0, len(files), 8):
            ims = list(ex.map(lambda p: cv2.imread(str(p)), files[k:k + 8]))
            for f, im, bl in zip(files[k:k + 8], ims, ex.map(blobs, ims)):
                h, w = im.shape[:2]
                P = [r for m in ms for _, r in b58.tiles(m, im, ["none"])]
                b = np.concatenate([p[0][(p[2] == 5) & (p[1] >= 0.01)] for p in P] + [bl])
                c = np.concatenate([p[1][(p[2] == 5) & (p[1] >= 0.01)] for p in P] + [np.zeros(len(bl))])
                rows = [list(map(float, r.split())) for r in (ROOT / f"data/yolo_v10/labels/{split}/{f.stem}.txt").read_text().splitlines() if r.strip()]
                a = np.array(rows).reshape(-1, 5)
                g = np.stack([(a[:, 1] - a[:, 3] / 2) * w, (a[:, 2] - a[:, 4] / 2) * h, (a[:, 1] + a[:, 3] / 2) * w, (a[:, 2] + a[:, 4] / 2) * h], 1)
                keep = nms(torch.tensor(b).float(), torch.tensor(c).float(), 0.2).numpy() if len(b) else []
                L = cv2.cvtColor(im, cv2.COLOR_BGR2LAB)[..., 0]
                for j in keep:
                    x = b[j]
                    size = max(x[2] - x[0], x[3] - x[1])
                    hit = len(g) and ((np.minimum(x[2], g[:, 2]) > np.maximum(x[0], g[:, 0])) & (np.minimum(x[3], g[:, 3]) > np.maximum(x[1], g[:, 1]))).any()
                    v = contrast(L, x)
                    if not hit and MIN_PX <= size <= MAX_PX and v >= MIN_CONTRAST:
                        out.append((f.stem, x, float(c[j]), v, float(size)))
            if k % 80 == 0:
                print(k, len(out), round(time.time() - t), "초", flush=True)
    pickle.dump(out, open(ROOT / f"data/yolo_v10_cache/miss_{split}.pkl", "wb"))
    c = np.array([o[2] for o in out])
    print(split, len(files), "장 · 후보", len(out), "| 모델이 본 것", {q: int((c >= q).sum()) for q in (0.01, 0.03, 0.05, 0.1, 0.2)}, "| 얼룩만", int((c == 0).sum()), round(time.time() - t), "초")


if __name__ == "__main__":
    main(sys.argv[1])
