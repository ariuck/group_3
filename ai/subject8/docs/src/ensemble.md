# `subject8/src/ensemble.py`

> 여러 모델 × 네 방향 뒤집기의 예측을 WBF 로 합쳐 사진 한 장을 검사하는 검출기.

[← 코드 문서 목차](../README.md) · [코드 보기](../../src/ensemble.py)

## 사용 예

```python
from src.ensemble import EnsembleDetector
det = EnsembleDetector.from_config("configs/best_model_v6.yaml")
for d in det.predict(cv2.imread("사진.jpg")):
    print(d["class_name"], d["confidence"], d["box"])
```

## 주요 구성요소

| 이름 | 설명 |
|---|---|
| `EnsembleDetector(weights, imgsz=2240, flips, wbf_iou=0.7, conf=0.25, class_conf=None, device)` | 모델을 한 번 읽어 두고 사진마다 재사용 |
| `from_config(path)` | `configs/best_model_v6.yaml` 에서 모델 이름 · 뒤집기 · 기준 읽기 (이름은 [`registry`](registry.md) 로 Weight 위치를 찾는다) |
| `predict_raw(image)` | 모든 박스 (원본 좌표, WBF 후, 기준 적용 전) |
| `threshold(class_id)` | Class 별 판정 기준 (`class_conf` 에 없으면 `conf`) |
| `predict(image)` | 기준을 넘은 박스만 `dict` 목록으로 |

## 의존성

- **사용하는 것**: [`src/fusion`](fusion.md), [`src/registry`](registry.md), `ultralytics`, `torch`
- **사용하는 곳**: [`scripts/30_predict_best_v6`](../scripts/30_predict_best_v6.md)

## 주의사항

- 전처리는 Validation 채점과 같다 (긴 변 2240, 정사각형 채움, 줄이지 않음). 이전 팀 TTA 는 사진을 줄여서 성능이 떨어졌다.
- 모델 8개면 GPU 메모리 약 3GB, 사진 한 장 약 2초 (RTX 3060).
