"""기본 모델(갈변 외 5개 Class) 조합 탐색: 사진 전체를 본 예측을 모델마다 한 번만 저장한다. Val 만 읽는다.

    .venv/bin/python scripts/58_base_search_v10.py <imgsz> <flips: none,h,v,hv> <실행 이름> ...
    imgsz 자리에 t1408 을 쓰면 원본 1408 조각으로 본다 (모든 Class)
저장: data/yolo_v10_cache/base/<실행>__<imgsz>_<flip>.pkl = 사진마다 (박스 원본 좌표, 신뢰도, Class)
"""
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

OUT = ROOT / "data/yolo_v10_cache/base"


def tiles(m, im, flips):
    """원본 1408 조각 → 원본 좌표. 조각끼리 NMS (IoU 0.6)"""
    from src.ensemble import MAX_DET, NMS_CONF, NMS_IOU, tile_windows
    from src.fusion import flip_images, unflip_boxes
    from torchvision.ops import batched_nms
    from ultralytics.utils.nms import non_max_suppression
    T, wins = 1408, tile_windows(im.shape[1], im.shape[0], 1408)
    x = torch.from_numpy(np.stack([im[y:y + T, a:a + T] for a, y in wins])[..., ::-1].transpose(0, 3, 1, 2).copy()).cuda().float() / 255
    for f in flips:
        raw = torch.cat([r[0] if isinstance(r, (tuple, list)) else r for r in (m(flip_images(q, f)) for q in x.split(4))])
        found = []
        for o, (a, y) in zip(non_max_suppression(raw, NMS_CONF, NMS_IOU, multi_label=True, max_det=MAX_DET), wins):
            o = o.cpu()
            o[:, :4] = unflip_boxes(o[:, :4], f, T, T).clamp(0, T) + torch.tensor([a, y, a, y])
            found.append(o)
        o = torch.cat(found)
        o = o[batched_nms(o[:, :4], o[:, 4], o[:, 5], 0.6)[:MAX_DET]].numpy()
        yield f, (o[:, :4].astype(np.float32), o[:, 4], o[:, 5].astype(int))


@torch.inference_mode()
def main(imgsz, flips, names):
    from src import registry
    from src.ensemble import MAX_DET, NMS_CONF, NMS_IOU, EnsembleDetector
    from src.fusion import flip_images, unflip_boxes
    from ultralytics.utils.nms import non_max_suppression
    OUT.mkdir(parents=True, exist_ok=True)
    path = lambda n, f: OUT / f"{n}__{imgsz}_{f}.pkl"  # noqa: E731
    names = [n for n in names if not all(path(n, f).exists() for f in flips)]
    if not names:
        return
    files = sorted((ROOT / "data/yolo_v10/images/val").glob("*.jpg"))
    dets = {n: EnsembleDetector([registry.find_weight(n)], 2240 if imgsz == "t1408" else imgsz, ["none"]) for n in names}
    res = {(n, f): [] for n in names for f in flips}
    t = time.time()
    with ThreadPoolExecutor(3) as ex:                      # 사진은 한 번만 읽고 모든 모델이 같이 쓴다
        for k in range(0, len(files), 6):
            for im in ex.map(lambda p: cv2.imread(str(p)), files[k:k + 6]):
                if imgsz == "t1408":
                    for n, d in dets.items():
                        for f, r in tiles(d.models[0], im, flips):
                            res[n, f].append(r)
                    continue
                h0, w0 = im.shape[:2]
                x, (px, py), (rx, ry) = next(iter(dets.values()))._prepare(im)
                for n, d in dets.items():
                    for f in flips:
                        o = non_max_suppression(d.models[0](flip_images(x, f)), NMS_CONF, NMS_IOU, multi_label=True, max_det=MAX_DET)[0].cpu()
                        b = (unflip_boxes(o[:, :4], f, imgsz, imgsz).numpy() - [px, py, px, py]) / [rx, ry, rx, ry]
                        res[n, f].append((np.clip(b, 0, [w0, h0, w0, h0]).astype(np.float32), o[:, 4].numpy(), o[:, 5].numpy().astype(int)))
    for (n, f), r in res.items():
        pickle.dump(r, open(path(n, f), "wb"))
    print("저장", imgsz, len(names), "모델", round(time.time() - t), "초", flush=True)


if __name__ == "__main__":
    if len(sys.argv) < 4:
        sys.exit(__doc__)
    main(sys.argv[1] if sys.argv[1] == "t1408" else int(sys.argv[1]), sys.argv[2].split(","), sys.argv[3:])
