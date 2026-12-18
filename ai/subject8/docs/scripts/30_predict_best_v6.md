# `subject8/scripts/30_predict_best_v6.py`

> 최고 성능 조합(평균 모델 여러 개 × 네 방향 뒤집기 → WBF)으로 사진을 검사하거나 Validation 104장으로 채점한다.

[← 코드 문서 목차](../README.md) · [코드 보기](../../scripts/30_predict_best_v6.py)

## 사용법

```bash
cd ai/subject8
.venv/bin/python scripts/30_predict_best_v6.py predict 사진1.jpg 사진2.jpg      # 사진 검사 → JSON (박스는 원본 좌표)
.venv/bin/python scripts/30_predict_best_v6.py check-val                       # Val 104장 채점 + Class 별 판정 기준 표
.venv/bin/python scripts/30_predict_best_v6.py check-val --config configs/best_model_v6.yaml
```

| 입력 | 출력 |
|---|---|
| `configs/best_model_v6.yaml` (모델 목록 · 뒤집기 · WBF IoU · Class 별 기준), 사진 | `predict`: 사진마다 `class_id` · `class_name` · `confidence` · `box` JSON (화면) / `check-val`: 전체 · Class 별 mAP, 갈변 기준별 찾은 박스 · 찾은 사진 · 잘못 알린 사진 (화면) |

## 주요 구성요소

| 이름 | 설명 |
|---|---|
| `check_val(det)` | Val 사진을 [`EnsembleDetector`](../src/ensemble.md) 로 검사해 Ultralytics 와 같은 방식(`ap_per_class`)으로 채점 |
| `read_labels(path, w, h)` | YOLO 라벨 → 원본 좌표 박스 |

## 의존성

- **사용하는 것**: [`src/ensemble`](../src/ensemble.md), `ultralytics`, `opencv-python`
- **사용하는 곳**: 직접 실행. 서비스(ai-server)에는 아직 연결하지 않았다.

## 주의사항

- Frozen Test · Bridge Holdout 은 읽지 않는다.
- 모델 8개 × 뒤집기 4번 = 사진 한 장에 추론 32번이다. RTX 3060 에서 사진 한 장에 약 2초 걸린다 (모델 1개는 약 0.07초).
- `check-val` 점수는 [`29_fuse_models_v6.py`](29_fuse_models_v6.md) `eval --flip` 과 같아야 한다. 다르면 전처리가 어긋난 것이다.
- WBF 는 신뢰도를 낮추므로 판정 기준은 `class_conf` 로 Class 마다 따로 정한다 (갈변 0.10, 나머지 0.25).
