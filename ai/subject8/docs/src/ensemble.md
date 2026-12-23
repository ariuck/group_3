# `subject8/src/ensemble.py`

> 여러 모델 × 네 방향 뒤집기의 예측을 WBF 로 합쳐 사진 한 장을 검사하는 검출기. 갈변은 전담 모델 결과로 바꿀 수 있다.

[← 코드 문서 목차](../README.md) · [코드 보기](../../src/ensemble.py)

## 사용 예

```python
from src.ensemble import EnsembleDetector
det = EnsembleDetector.from_config("configs/best_model_v10_2.yaml")
for d in det.predict(cv2.imread("사진.jpg")):
    print(d["class_name"], d["confidence"], d["box"])
```

## 주요 구성요소

| 이름 | 설명 |
|---|---|
| `EnsembleDetector(weights, imgsz=2240, flips, wbf_iou=0.7, conf=0.25, class_conf=None, device, specialist=None)` | 모델을 한 번 읽어 두고 사진마다 재사용 |
| `from_config(path)` | `configs/best_model_v10_2.yaml` 에서 모델 이름 · 뒤집기 · 전담 모델 · 도우미 모델(`helper`) · 박스 보정(`box_shift`) · 기준 읽기 (이름은 [`registry`](registry.md) 로 Weight 위치를 찾는다) |
| `predict_raw(image)` | 모든 박스 (원본 좌표, WBF 후, 기준 적용 전) |
| `specialist` 설정 | `class_id` · `models` · `tile` · `merge_iou` · `wbf_iou`. 이 Class 는 전담 모델 박스만 쓰고 나머지 모델의 박스는 버린다. 없으면 예전과 같다 |
| `_predict_specialist(image)` | 줄이지 않은 원본을 1408 조각으로 잘라 전담 모델마다 예측 → 조각끼리 NMS → 모델끼리 WBF |
| `tile_windows(w, h, tile)` | 사진을 덮는 조각 자리 (4848×2704 는 4×2, 전담 모델 채점 때와 같다) |
| `replace_class(base, special, class_id)` | 한 Class 의 박스만 바꾼다 |
| `threshold(class_id)` | Class 별 판정 기준 (`class_conf` 에 없으면 `conf`) |
| `predict(image)` | 기준을 넘은 박스만 `dict` 목록으로 |

## 의존성

- **사용하는 것**: [`src/fusion`](fusion.md), [`src/registry`](registry.md), `ultralytics`, `torch`
- **사용하는 곳**: [`scripts/30_predict_best_v6`](../scripts/30_predict_best_v6.md), [`scripts/31_find_missing_labels_v6`](../scripts/31_find_missing_labels_v6.md), `ai-server/main.py` (`AI_ENSEMBLE_CONFIG`), [`tests/test_ensemble`](../tests/test_ensemble.md)

## 주의사항

- 전처리는 Validation 채점과 같다 (긴 변 2240, 정사각형 채움, 줄이지 않음). 이전 팀 TTA 는 사진을 줄여서 성능이 떨어졌다.
- `best_model_v10_2.yaml`(최종 모델: 기본 3개 + 갈변 전담 6개 + 잎/종이 도우미 3개)은 사진 한 장 약 2초 (RTX 3060).
- `best_model_v8.yaml`(모델 3개 + 갈변 전담 3개)은 사진 한 장 약 1.5초 (RTX 3060). FP16 은 빠르지만 갈변이 0.705 → 0.689 로 떨어져 쓰지 않는다.
