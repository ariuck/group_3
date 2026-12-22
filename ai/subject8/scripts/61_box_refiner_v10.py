"""2단계 박스 보정 모델: 탐지된 박스 주변을 원본 해상도로 잘라 네 변의 위치를 다시 맞추고, 얼마나 정확한지(IoU)도 예측한다.

    .venv/bin/python scripts/61_box_refiner_v10.py crops                       Train 박스 조각 저장
    .venv/bin/python scripts/61_box_refiner_v10.py train <이름> [--seed 0] [--epochs 40] [--full]
학습은 kimchi_v10 Train 라벨만 쓴다. --full 이 없으면 Train 의 약 1/6 (촬영 순서 묶음) 을 빼 두고 확인한다. Val · Test 는 읽지 않는다.
박스 라벨의 일정한 치우침(60번)은 빼고 학습하고, 쓸 때 다시 더한다 (뒤집기 · 회전 증강을 쓰기 위해).
"""
import argparse
import os
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import cv2
import numpy as np
import torch
import torch.nn as nn
import torch.nn.functional as F
import torchvision

ROOT = Path(__file__).resolve().parents[1]
CACHE = ROOT / "data/yolo_v10_cache"
SHIFT = np.array([-0.46, -0.84, -0.75, -0.95], np.float32)   # 60번 (갈변 제외)
WIDE, PATCH, SIZE, CTX, PAD = 2.2, 384, 256, 1.5, 12          # 저장 범위(배) · 저장 크기 · 입력 크기 · 입력 범위(배) · 최소 여백 px
MEAN, STD = torch.tensor([0.485, 0.456, 0.406]), torch.tensor([0.229, 0.224, 0.225])


def region(box, k, pad):
    """박스를 가운데 두고 k 배 (작으면 양쪽 pad px 이상 여유) 로 넓힌 영역"""
    c, s = (box[..., :2] + box[..., 2:]) / 2, box[..., 2:] - box[..., :2]
    if torch.is_tensor(box):
        s = torch.maximum(s * k, s + 2 * pad)
        return torch.cat([c - s / 2, c + s / 2], -1)
    s = np.maximum(s * k, s + 2 * pad)
    return np.concatenate([c - s / 2, c + s / 2], -1)


def cut(im, reg, size):
    """원본에서 reg 영역을 size×size 로 (영역이 사진 밖이면 가장자리 복제). 크게 줄일 때는 먼저 흐리지 않고 AREA 로"""
    x0, y0, x1, y1 = reg
    kx, ky = (x1 - x0) / size, (y1 - y0) / size
    if max(kx, ky) > 1.5:                                     # 영역을 정수 px 로 자른 뒤 AREA 축소 → 정확한 위치는 affine 으로
        n = int(np.ceil(max(kx, ky)))
        big = cut_affine(im, reg, size * n)
        return cv2.resize(big, (size, size), interpolation=cv2.INTER_AREA)
    return cut_affine(im, reg, size)


def cut_affine(im, reg, size):
    x0, y0, x1, y1 = reg
    kx, ky = (x1 - x0) / size, (y1 - y0) / size
    m = np.array([[kx, 0, x0 + kx / 2 - 0.5], [0, ky, y0 + ky / 2 - 0.5]], np.float64)
    return cv2.warpAffine(im, m, (size, size), flags=cv2.INTER_LINEAR | cv2.WARP_INVERSE_MAP, borderMode=cv2.BORDER_REPLICATE)


def crops():
    files = sorted((ROOT / "data/yolo_v10/images/train").glob("*.jpg"), key=lambda p: p.stem)

    def one(a):
        i, f = a
        lab = ROOT / "data/yolo_v10/labels/train" / f"{f.stem}.txt"
        rows = [list(map(float, t.split())) for t in lab.read_text().splitlines() if t.strip()] if lab.exists() else []
        if not rows:
            return []
        im = cv2.imread(str(f))
        h, w = im.shape[:2]
        out = []
        for c, x, y, bw, bh in rows:
            g = np.array([(x - bw / 2) * w, (y - bh / 2) * h, (x + bw / 2) * w, (y + bh / 2) * h], np.float32)
            if min(g[2] - g[0], g[3] - g[1]) < 3:
                continue
            if c != 5:
                g = g - SHIFT
            reg = region(g, WIDE, PAD * 2)
            out.append((cut(im, reg, PATCH)[..., ::-1].transpose(2, 0, 1).copy(), g, reg.astype(np.float32), int(c), i, (w, h)))
        return out
    with ThreadPoolExecutor(8) as ex:
        R = [r for q in ex.map(one, enumerate(files)) for r in q]
    torch.save({"x": torch.from_numpy(np.stack([r[0] for r in R])), "g": torch.from_numpy(np.stack([r[1] for r in R])),
                "reg": torch.from_numpy(np.stack([r[2] for r in R])), "c": torch.tensor([r[3] for r in R]),
                "img": torch.tensor([r[4] for r in R]), "wh": torch.tensor([r[5] for r in R])}, CACHE / "refine_train.pt")
    print(len(R), "개")


class Refiner(nn.Module):
    """ConvNeXt-tiny + 위로 합치기(stride 4) → 변마다 위치 분포(1차원) 의 평균 + IoU 예측"""

    def __init__(self, pretrained=True, dim=128, bins=SIZE // 4):
        super().__init__()
        w = torchvision.models.ConvNeXt_Tiny_Weights.DEFAULT if pretrained else None
        self.body = torchvision.models.convnext_tiny(weights=w).features
        self.lat = nn.ModuleList([nn.Conv2d(c, dim, 1) for c in (96, 192, 384, 768)])
        self.out = nn.Sequential(nn.Conv2d(dim, dim, 3, padding=1), nn.GroupNorm(8, dim), nn.GELU(), nn.Conv2d(dim, dim, 3, padding=1), nn.GroupNorm(8, dim), nn.GELU())
        self.cls = nn.Embedding(7, dim)
        self.att = nn.Conv2d(dim, 4, 1)                       # 변마다 어느 줄을 볼지
        self.edge = nn.ModuleList([nn.Sequential(nn.Conv1d(dim, dim, 5, padding=2), nn.GELU(), nn.Conv1d(dim, 1, 5, padding=2)) for _ in range(4)])
        self.iou = nn.Sequential(nn.Linear(768 + dim, 256), nn.GELU(), nn.Dropout(0.2), nn.Linear(256, 1))
        self.register_buffer("pos", (torch.arange(bins) + 0.5) / bins)

    def forward(self, x, c):
        f = []
        for i, m in enumerate(self.body):
            x = m(x)
            if i % 2:
                f.append(x)
        y = self.lat[3](f[3])
        for i in (2, 1, 0):
            y = F.interpolate(y, scale_factor=2, mode="bilinear", align_corners=False) + self.lat[i](f[i])
        e = self.cls(c)
        y = self.out(y + e[..., None, None])
        a, logit = self.att(y), []
        for k in range(4):                                    # 0 왼쪽 1 위 2 오른쪽 3 아래
            d = 2 if k % 2 == 0 else 3                         # x 변은 세로로, y 변은 가로로 모은다
            logit.append(self.edge[k]((y * a[:, k:k + 1].softmax(d)).sum(d))[:, 0])
        logit = torch.stack(logit, 1)
        return logit, (logit.softmax(-1) * self.pos).sum(-1), self.iou(torch.cat([f[3].mean((2, 3)), e], 1))[:, 0]


def pair_iou(a, b):
    lt, rb = torch.maximum(a[:, :2], b[:, :2]), torch.minimum(a[:, 2:], b[:, 2:])
    i = (rb - lt).clamp(0).prod(1)
    return i / ((a[:, 2:] - a[:, :2]).clamp(0).prod(1) + (b[:, 2:] - b[:, :2]).prod(1) - i + 1e-6)


def norm(x):
    return (x - MEAN.to(x)[:, None, None]) / STD.to(x)[:, None, None]


def batch(D, i, train, gen):
    """저장한 조각에서 '조금 틀린 박스' 를 만들어 그 주변을 자른다 → 입력, 정답 변 위치(0~1), 영역"""
    g, reg = D["g"][i], D["reg"][i]
    wh = (g[:, 2:] - g[:, :2]).repeat(1, 2)
    s = torch.exp(torch.empty(len(i), 1, device=g.device).uniform_(np.log(0.005), np.log(0.09), generator=gen))
    px = torch.empty(len(i), 1, device=g.device).uniform_(0.2, 1.2, generator=gen)
    b = g + torch.randn(g.shape, device=g.device, generator=gen) * (wh * s + px)
    b = torch.cat([torch.minimum(b[:, :2], b[:, 2:] - 2), torch.maximum(b[:, 2:], b[:, :2] + 2)], 1)
    r = region(b, CTX, PAD)
    if train:                                                 # 입력 범위도 조금씩 바꾼다
        r = r + torch.randn(r.shape, device=r.device, generator=gen) * 0.02 * (r[:, 2:] - r[:, :2]).repeat(1, 2)
    RS, rs = (reg[:, 2:] - reg[:, :2]), (r[:, 2:] - r[:, :2])
    k, t = rs / RS, ((r[:, :2] + r[:, 2:]) - (reg[:, :2] + reg[:, 2:])) / RS
    th = torch.zeros(len(i), 2, 3, device=g.device)
    th[:, 0, 0], th[:, 1, 1], th[:, 0, 2], th[:, 1, 2] = k[:, 0], k[:, 1], t[:, 0], t[:, 1]
    x = D["x"][i].float() / 255
    x = F.grid_sample(x, F.affine_grid(th, (len(i), 3, SIZE, SIZE), align_corners=False), align_corners=False, padding_mode="border")
    y = (g - r[:, :2].repeat(1, 2)) / rs.repeat(1, 2)
    if train:
        q = torch.rand(3, device=g.device, generator=gen)
        if q[0] < 0.5:
            x, y = x.flip(3), torch.stack([1 - y[:, 2], y[:, 1], 1 - y[:, 0], y[:, 3]], 1)
        if q[1] < 0.5:
            x, y = x.flip(2), torch.stack([y[:, 0], 1 - y[:, 3], y[:, 2], 1 - y[:, 1]], 1)
        if q[2] < 0.5:
            x, y = x.transpose(2, 3), y[:, [1, 0, 3, 2]]
        n = len(i)
        u = lambda lo, hi, *sh: torch.empty(n, *sh, device=g.device).uniform_(lo, hi, generator=gen)  # noqa: E731
        m = x.mean((2, 3), keepdim=True)
        x = ((x - m) * u(0.7, 1.35, 1, 1, 1) + m * u(0.75, 1.25, 1, 1, 1) * u(0.93, 1.07, 3, 1, 1)).clamp(0, 1)
        if torch.rand(1, device=g.device, generator=gen) < 0.3:
            x = (x + torch.randn(x.shape, device=x.device, generator=gen) * 0.02).clamp(0, 1)
    return norm(x), y, r, b


def train(name, seed, epochs, full, lr=2e-4, bs=48):
    torch.manual_seed(seed)
    D = {k: v.cuda() for k, v in torch.load(CACHE / "refine_train.pt").items()}
    gen = torch.Generator("cuda").manual_seed(seed)
    n_img = int(D["img"].max()) + 1
    hold = (D["img"] * 48 // n_img) % 6 == 5                  # 촬영 순서로 이은 묶음 8곳
    tr, va = torch.where(~hold | full)[0], torch.where(hold)[0]
    freq = torch.bincount(D["c"], minlength=7).float()
    w = (freq[D["c"][tr]].clamp(min=1) ** -0.5)
    m = Refiner().cuda()
    ema = torch.optim.swa_utils.AveragedModel(m, multi_avg_fn=torch.optim.swa_utils.get_ema_multi_avg_fn(0.998), use_buffers=True)
    new = [p for k, p in m.named_parameters() if not k.startswith("body")]
    opt = torch.optim.AdamW([{"params": m.body.parameters(), "lr": lr}, {"params": new, "lr": lr * 5}], weight_decay=0.05)
    steps = epochs * (len(tr) // bs)
    sch = torch.optim.lr_scheduler.OneCycleLR(opt, [lr, lr * 5], steps, pct_start=0.1)
    pos, t0 = m.pos, time.time()
    for ep in range(epochs):
        m.train()
        idx, tot = tr[torch.multinomial(w, len(tr), True, generator=gen)], 0
        for k in range(len(tr) // bs):
            i = idx[k * bs:(k + 1) * bs]
            x, y, r, _ = batch(D, i, True, gen)
            with torch.autocast("cuda", torch.bfloat16):
                logit, p, q = m(x, D["c"][i])
            logit, p, q = logit.float(), p.float(), q.float()
            sig = 1.0 / len(pos)
            tgt = torch.exp(-0.5 * ((pos - y[..., None]) / sig) ** 2)
            tgt = tgt / tgt.sum(-1, keepdim=True).clamp(min=1e-6)
            u = pair_iou(p, y)
            loss = 0.2 * -(tgt * logit.log_softmax(-1)).sum(-1).mean() + 3 * (1 - u).mean() + 8 * (p - y).abs().mean() \
                + 0.5 * F.binary_cross_entropy_with_logits(q, ((u.detach() - 0.5) * 2).clamp(0, 1))
            opt.zero_grad(set_to_none=True)
            loss.backward()
            nn.utils.clip_grad_norm_(m.parameters(), 5.0)
            opt.step(), sch.step(), ema.update_parameters(m)
            tot += float(loss.detach())
        if (ep + 1) % 5 == 0 or ep == 0:
            ema.eval()
            g2, res = torch.Generator("cuda").manual_seed(1), []
            with torch.inference_mode(), torch.autocast("cuda", torch.bfloat16):
                for i in va.split(96):
                    x, y, r, b = batch(D, i, False, g2)
                    rs = (r[:, 2:] - r[:, :2]).repeat(1, 2)
                    res.append(torch.stack([D["c"][i].float(), pair_iou((b - r[:, :2].repeat(1, 2)) / rs, y), pair_iou(ema(x, D["c"][i])[1].float(), y)], 1))
            res = torch.cat(res)
            print(f"{ep + 1:3d} loss {tot / (len(tr) // bs):.3f} {time.time() - t0:.0f}초 | 빼 둔 Train IoU 전→후 " + " ".join(
                f"{c}:{res[res[:, 0] == c, 1].mean():.3f}→{res[res[:, 0] == c, 2].mean():.3f}" for c in (0, 1, 2, 3, 5, 6) if (res[:, 0] == c).any()), flush=True)
    (CACHE / "refiner").mkdir(exist_ok=True)
    torch.save({k: v.half() if v.is_floating_point() else v for k, v in ema.module.state_dict().items()}, CACHE / "refiner" / f"{name}.pt")


if __name__ == "__main__":
    os.chdir(ROOT)
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("cmd", choices=["crops", "train"])
    ap.add_argument("name", nargs="?")
    ap.add_argument("--seed", type=int, default=0)
    ap.add_argument("--epochs", type=int, default=40)
    ap.add_argument("--full", action="store_true")
    a = ap.parse_args()
    crops() if a.cmd == "crops" else train(a.name, a.seed, a.epochs, a.full)
