# `subject8/scripts/30_predict_best_v6.py`

> 최고 성능 조합(평균 모델 3개 × 네 방향 뒤집기 → WBF, 갈변은 전담 모델 3개)으로 사진을 검사하거나 Validation 104장으로 채점한다.

[← 코드 문서 목차](../README.md) · [코드 보기](../../scripts/30_predict_best_v6.py)

## 사용법

```bash
cd ai/subject8
.venv/bin/python scripts/30_predict_best_v6.py predict 사진1.jpg 사진2.jpg      # 사진 검사 → JSON (박스는 원본 좌표)
.venv/bin/python scripts/30_predict_best_v6.py check-val                       # kimchi_v10 Val 104장 채점 + Class 별 판정 기준 표
.venv/bin/python scripts/30_predict_best_v6.py check-test                      # 최종 모델로 Test 81장 채점. 한 번만: reports/final_test_v10.txt 가 있으면 멈춤
.venv/bin/python scripts/30_predict_best_v6.py --config configs/best_model_v6.yaml --data v6 check-val    # 갈변 교체 전 조합 · 이전 라벨
```

| 입력 | 출력 |
|---|---|
| `configs/best_model_v10_2.yaml` (모델 목록 · 뒤집기 · 갈변 전담 모델 · Class 별 기준), 사진 | `predict`: 사진마다 `class_id` · `class_name` · `confidence` · `box` JSON (화면) / `check-val`: 전체 · Class 별 mAP, 갈변 기준별 찾은 박스 · 찾은 사진 · 잘못 알린 사진 (화면) |

## 주요 구성요소

| 이름 | 설명 |
|---|---|
| `check_val(det)` | Val 사진을 [`EnsembleDetector`](../src/ensemble.md) 로 검사해 Ultralytics 와 같은 방식(`ap_per_class`)으로 채점 |
| `read_labels(path, w, h)` | YOLO 라벨 → 원본 좌표 박스 |

## 결과 (2026-12-18, kimchi_v8 Val 104장)

전체 mAP50-95 **0.8659** · mAP50 0.9654 · 1.49초/장

| Class | mAP50-95 | 기준 | 찾은 박스 | 찾은 사진 | 없는데 표시된 사진 |
|---|---|---|---|---|---|
| 잎/종이 | 0.895 | 0.25 | 177/192 | 55/56 | 0/48 |
| 플라스틱·돌·금속 | 0.874 | 0.25 | 259/265 | 73/73 | 2/31 |
| 나뭇가지 | 0.916 | 0.25 | 22/23 | 22/23 | 0/81 |
| 벌레 | 0.905 | 0.25 | 16/16 | 14/14 | 0/90 |
| 갈변 | 0.705 | 0.35 | 56/61 | 45/48 | 15/56 |
| 대파·고추 | 0.901 | 0.25 | 30/30 | 6/6 | 0/98 |

갈변 기준도 같은 Val 을 보고 골랐고, v8 Val 의 갈변 후보를 이 전담 모델들이 찾았다. 새 사진에서는 이보다 낮을 수 있다.

## 의존성

- **사용하는 것**: [`src/ensemble`](../src/ensemble.md), `ultralytics`, `opencv-python`
- **사용하는 곳**: 직접 실행. 서비스는 같은 설정 파일을 `AI_ENSEMBLE_CONFIG` 로 읽는다 (`ai-server/main.py`).

## 주의사항

- `check-test` 말고는 Test 를 읽지 않는다. Bridge Holdout 은 읽지 않는다.
- 사진 한 장에 추론 36번이다 (모델 3개 × 뒤집기 4번 + 갈변 전담 3개 × 조각 8개). RTX 3060 에서 약 1.5초 걸린다 (모델 1개는 약 0.07초).
- `--config` · `--data` 는 `predict` · `check-val` 앞에 쓴다. 기본 Val 은 `data/yolo_v10` 이다 (`50_build_kimchi_v10.py` 로 만든다).
- 갈변 전담 모델이 없는 설정(`best_model_v6.yaml`)의 점수는 [`29_fuse_models_v6.py`](29_fuse_models_v6.md) `eval --flip` 과 같아야 한다. 다르면 전처리가 어긋난 것이다.
- WBF 는 신뢰도를 낮추므로 판정 기준은 `class_conf` 로 Class 마다 따로 정한다 (v8 설정: 갈변 0.35, 나머지 0.25).
