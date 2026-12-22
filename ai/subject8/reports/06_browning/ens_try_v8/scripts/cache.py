"""Val 104장 예측 캐시: 모델마다 (전체 사진 imgsz × 뒤집기 4) · (원본 1408 조각 × 뒤집기 4) 를 원본 좌표로 저장.
python cache.py <view: full|tile|full2880> <model name> ...
저장: cache/<model>__<view>_<flip>.pkl = [(box, conf, cls) per image]  (sorted val image order)
Test 는 읽지 않는다.
"""
import pickle
import sys
from pathlib import Path

WT = Path("/tmp/claude-1000/s/429191555669/scratchpad/sb/ai/subject8")
sys.path.insert(0, str(WT))
import cv2  # noqa: E402
import numpy as np  # noqa: E402
import torch  # noqa: E402
from torchvision.ops import batched_nms  # noqa: E402
from ultralytics.data.augment import LetterBox  # noqa: E402
from ultralytics.nn.tasks import load_checkpoint  # noqa: E402
from ultralytics.utils.nms import non_max_suppression  # noqa: E402

from src import registry  # noqa: E402
from src.ensemble import tile_windows  # noqa: E402
from src.fusion import FLIPS, flip_images, unflip_boxes  # noqa: E402

OUT = Path(__file__).parent / "cache"
OUT.mkdir(exist_ok=True)
VAL = WT / "data" / "yolo_v8" / "images" / "val"
DEV = torch.device("cuda")
NMS_IOU, NMS_CONF, MAX_DET, TILE, MERGE_IOU = 0.7, 0.001, 300, 1408, 0.6


def load(name):
    p = Path(name) if name.endswith(".pt") else registry.find_weight(name)
    return load_checkpoint(str(p), device="cpu")[0].float().fuse(verbose=False).eval().to(DEV)


def nms(o):
    return non_max_suppression(o, NMS_CONF, NMS_IOU, multi_label=True, max_det=MAX_DET)


@torch.inference_mode()
def full(m, im, imgsz):
    h0, w0 = im.shape[:2]
    r = imgsz / max(h0, w0)
    if r != 1:
        im = cv2.resize(im, (min(int(np.ceil(w0 * r)), imgsz), min(int(np.ceil(h0 * r)), imgsz)), interpolation=cv2.INTER_LINEAR)
    h, w = im.shape[:2]
    px, py = round((imgsz - w) / 2 - 0.1), round((imgsz - h) / 2 - 0.1)
    im = LetterBox((imgsz, imgsz), auto=False, scaleup=False)(image=im)
    x = torch.from_numpy(np.ascontiguousarray(im[..., ::-1].transpose(2, 0, 1)))[None].to(DEV).float() / 255
    res = {}
    for f in FLIPS:
        o = nms(m(flip_images(x, f)))[0].cpu()
        b = unflip_boxes(o[:, :4], f, imgsz, imgsz).numpy()
        b = (b - [px, py, px, py]) / [w / w0, h / h0, w / w0, h / h0]
        res[f] = (np.clip(b, 0, [w0, h0, w0, h0]).astype(np.float32), o[:, 4].numpy(), o[:, 5].numpy().astype(int))
    return res


@torch.inference_mode()
def tile(m, im):
    h0, w0 = im.shape[:2]
    wins = tile_windows(w0, h0, TILE)
    x = np.full((len(wins), TILE, TILE, 3), 114, np.uint8)
    for i, (x0, y0) in enumerate(wins):
        part = im[y0:y0 + TILE, x0:x0 + TILE]
        x[i, :part.shape[0], :part.shape[1]] = part
    x = torch.from_numpy(np.ascontiguousarray(x[..., ::-1].transpose(0, 3, 1, 2))).to(DEV).float() / 255
    res = {}
    for f in FLIPS:
        outs = nms(m(flip_images(x, f)))
        found = []
        for o, (x0, y0) in zip(outs, wins):
            o = o.cpu()
            o[:, :4] = unflip_boxes(o[:, :4], f, TILE, TILE).clamp(0, TILE) + torch.tensor([x0, y0, x0, y0])
            found.append(o)
        o = torch.cat(found)
        o = o[batched_nms(o[:, :4], o[:, 4], o[:, 5], MERGE_IOU)[:MAX_DET]]
        res[f] = (np.clip(o[:, :4].numpy(), 0, [w0, h0, w0, h0]).astype(np.float32), o[:, 4].numpy(), o[:, 5].numpy().astype(int))
    return res


def main():
    view, names = sys.argv[1], sys.argv[2:]
    images = sorted(VAL.glob("*.jpg"))
    ims = None
    for name in names:
        stem = Path(name).stem
        if all((OUT / f"{stem}__{view}_{f}.pkl").exists() for f in FLIPS):
            print("skip", stem, view, flush=True)
            continue
        if ims is None:
            ims = [cv2.imread(str(p)) for p in images]
        m = load(name)
        per = {f: [] for f in FLIPS}
        for im in ims:
            r = tile(m, im) if view == "tile" else full(m, im, 2880 if view == "full2880" else 2240)
            for f in FLIPS:
                per[f].append(r[f])
        for f in FLIPS:
            pickle.dump(per[f], open(OUT / f"{stem}__{view}_{f}.pkl", "wb"))
        print("done", stem, view, flush=True)
        del m
        torch.cuda.empty_cache()


if __name__ == "__main__":
    main()
