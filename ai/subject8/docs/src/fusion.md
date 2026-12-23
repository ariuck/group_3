# `subject8/src/fusion.py`

> 학습 없이 모델을 합치는 두 함수 — 가중치 평균과 WBF(Weighted Box Fusion).

[← 코드 문서 목차](../README.md) · [코드 보기](../../src/fusion.py)

## 주요 구성요소

| 이름 | 설명 |
|---|---|
| `average_weights(paths, out)` | 같은 Weight 에서 이어 학습한 모델들의 가중치를 평균해 모델 1개로 저장. 재료 이름은 파일 안 `averaged_from` 에 남긴다 |
| `weighted_box_fusion(preds, iou=0.7, max_det=300)` | 모델별 `(박스, 신뢰도, Class)` → 같은 Class 의 겹친 박스를 신뢰도로 가중 평균 |
| `FLIPS` · `flip_images(img, flip)` · `unflip_boxes(boxes, flip, h, w)` | 네 방향 뒤집기(`none` · `h` · `v` · `hv`)와 예측 박스 되돌리기 (입력은 바꾸지 않는다) |
| `start_weight(ckpt)` | 학습을 시작한 Weight 이름 (PC 마다 폴더가 달라 이름만 비교) |

## 의존성

- **사용하는 것**: `numpy`, `torch`
- **사용하는 곳**: [`scripts/29_fuse_models_v6`](../scripts/29_fuse_models_v6.md), [`src/ensemble`](ensemble.md), [`tests/test_fusion`](../tests/test_fusion.md)

## 주의사항

- 시작 Weight 가 다르거나 COCO 사전학습에서 바로 시작한 모델은 평균하지 않고 오류를 낸다. seed 가 다른 모델을 평균했을 때 Val mAP50-95 가 0.05 · 0.09 로 무너졌다.
- 시작 Weight 는 **이름으로만** 비교한다. 이름이 같고 내용이 다른 파일은 구별하지 못하므로 만든 뒤 꼭 Val 로 채점한다.
- 이미 있는 파일은 덮어쓰지 않는다.
- WBF 신뢰도 = 모델마다 가장 높은 신뢰도의 합 / 전체 모델 수. 3개 중 1개만 찾은 0.9 박스는 0.3 이 된다.
