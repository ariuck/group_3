"""작은 박스용 NWD 손실 (Wang et al., A Normalized Gaussian Wasserstein Distance for Tiny Object Detection, arXiv 2110.13389).

이유: Val 갈변은 입력 2240 기준 한 변 중앙값 11px 이다. 이 크기는 박스가 2~3px 만 어긋나도 IoU 가 절반 아래로 떨어져,
학습 때 정답 칸 배정과 박스 손실이 작은 반점에서 거의 배울 신호를 주지 못한다. NWD 는 두 박스를 2차원 정규분포로 보고 거리를 재서 완만하다.
작은 정답 박스(한 변 TINY_PX 미만)에만 CIoU 와 반반 섞고, 큰 물체(잎 등)의 손실은 그대로 둔다.
"""
from contextlib import contextmanager

import torch

TINY_PX = 32.0   # 이보다 작은 정답 박스에만 적용 (학습 입력 px)
C = 12.8         # 논문의 정규화 상수 (작은 물체 평균 크기)
RATIO = 0.5      # NWD 비중 (나머지는 CIoU)


def nwd(a, b):
    """xyxy 박스 짝 (N, 4) 의 NWD (N,), 0 ~ 1. 단위는 입력 px"""
    ca, cb = (a[:, :2] + a[:, 2:]) / 2, (b[:, :2] + b[:, 2:]) / 2
    wa, wb = a[:, 2:] - a[:, :2], b[:, 2:] - b[:, :2]
    w2 = ((ca - cb) ** 2).sum(1) + ((wa - wb) ** 2).sum(1) / 4
    return torch.exp(-torch.sqrt(w2 + 1e-7) / C)


def is_tiny(box):
    return (box[:, 2:] - box[:, :2]).clamp(min=0).prod(1) < TINY_PX ** 2


@contextmanager
def nwd_setting(on):
    """켜면 이 실행 동안만 Ultralytics 의 정답 배정(TAL)과 박스 손실에 NWD 를 섞는다."""
    if not on:
        yield
        return
    from ultralytics.utils import loss, tal
    old_iou, old_forward = tal.TaskAlignedAssigner.iou_calculation, loss.BboxLoss.forward

    def iou_calculation(self, gt, pd):
        iou = old_iou(self, gt, pd)
        mixed = (1 - RATIO) * iou + RATIO * nwd(gt.float(), pd.float()).to(iou.dtype)
        return torch.where(is_tiny(gt), mixed, iou)

    def forward(self, pred_dist, pred_bboxes, anchor_points, target_bboxes, target_scores, target_scores_sum, fg_mask, imgsz, stride):
        box, dfl = old_forward(self, pred_dist, pred_bboxes, anchor_points, target_bboxes, target_scores, target_scores_sum, fg_mask, imgsz, stride)
        b, a = fg_mask.nonzero(as_tuple=True)
        s = stride[a].float()
        pred, target = pred_bboxes[b, a].float() * s, target_bboxes[b, a].float() * s
        tiny = is_tiny(target)
        if not tiny.any():
            return box, dfl
        pred, target, weight = pred[tiny], target[tiny], target_scores[b, a].sum(-1)[tiny]
        iou = loss.bbox_iou(pred, target, xywh=False, CIoU=True).squeeze(-1)
        # (1 - CIoU) 를 (1 - 섞은 값) 으로 바꾼 만큼만 더한다
        return box + RATIO * ((iou - nwd(pred, target)) * weight).sum() / target_scores_sum, dfl

    tal.TaskAlignedAssigner.iou_calculation, loss.BboxLoss.forward = iou_calculation, forward
    try:
        yield
    finally:
        tal.TaskAlignedAssigner.iou_calculation, loss.BboxLoss.forward = old_iou, old_forward
