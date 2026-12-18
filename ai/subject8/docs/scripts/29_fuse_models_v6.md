# `subject8/scripts/29_fuse_models_v6.py`

> 학습 없이 모델을 합쳐 Validation 104장으로 채점한다 — 가중치 평균(모델 1개로 합치기) · WBF(여러 모델의 박스 합치기).

[← 코드 문서 목차](../README.md) · [코드 보기](../../scripts/29_fuse_models_v6.py)

## 사용법

```bash
cd ai/subject8
python scripts/29_fuse_models_v6.py average                          # 평균 모델 5개 만들기 (이미 있으면 건너뜀)
python scripts/29_fuse_models_v6.py eval soup3_v6_seed1              # 모델 1개 채점
python scripts/29_fuse_models_v6.py eval soup3_v6_seed42 soup3_v6_seed1 soup3_v6_seed2    # 3개 결합 채점 (기본 wbf)
python scripts/29_fuse_models_v6.py eval soup3_v6_seed1 --flip       # 네 방향 뒤집기(원래 · 좌우 · 상하 · 둘 다)까지 WBF 로 합쳐 채점
```

재료(exp100~114)가 이 브랜치에 없으면 다른 폴더에 `<실행>.pt` 로 꺼내고 `EXTRA_WEIGHTS=<폴더>` 를 앞에 붙인다.

| 입력 | 출력 |
|---|---|
| `models/history/kimchi_v6/*.pt`, `configs/dataset_v6.yaml` 의 Validation | `models/history/kimchi_v6/soup3_v6_seed*.pt`, `reports/06_browning/val_fusion_metrics.csv` (조합 × Class, 같은 조합은 새 값으로 바꿈) |

## 주요 구성요소

| 이름 | 설명 |
|---|---|
| `SOUPS` | seed 별 재료 3개: 실제 사진 마무리(exp100~104) · 실제+합성 50장(exp105~109) · + box 손실 10(exp110~114). `soup3_v6_cp3_seed{123,7,42}` 는 exp200~202 에서 같은 세 가지로 마무리한 exp203~211 |
| `CaptureValidator` | Ultralytics 채점을 그대로 하면서 사진마다 예측을 남긴다 (모델 1개일 때 `21_eval_val_classes.py` 와 같은 값) |
| `evaluate(runs, method, flips)` | 모델별 · 뒤집기별 예측 → 합치기(`wbf` · `nms`) → 전체 · Class 별 지표와 ms/장 |

## 결과 (2026-12-17, Val mAP50-95)

| 방식 | 전체 | 잎/종이 | 갈변 | ms/장 (RTX 3060) |
|---|---|---|---|---|
| 재료 모델 15개 평균 (exp100~114) | 0.773 | 0.858 | 0.290 | 약 74 |
| **평균 모델, seed 5개 평균** | **0.780** | 0.868 | 0.303 | 약 74 |
| 평균 모델 3개 NMS (seed 42·1·2) | 0.790 | 0.894 | 0.311 | 221 |
| **평균 모델 3개 WBF (seed 42·1·2)** | **0.800** | 0.901 | 0.341 | 226 |
| 평균 모델 3개 WBF (seed 123·7·42) | 0.794 | 0.888 | 0.310 | 224 |
| exp200~202 3개 WBF | 0.798 | 0.886 | 0.324 | 228 |

### 뒤집기 · 평균 모델 여러 개 (2026-12-17)

| 방식 | 전체 | 갈변 |
|---|---|---|
| 평균 모델 1개, seed 5개 평균 | 0.780 | — |
| 평균 모델 1개 + 뒤집기 4방향, seed 5개 평균 | 0.796 | — |
| 평균 모델 3개(exp203~211) 1개씩 평균 | 0.787 | — |
| **평균 모델 8개(soup3_v6 5개 + soup3_v6_cp3 3개) + 뒤집기 4방향** | **0.8125** | 0.386 |
| 참고: 팀 최고 10개 NMS | 0.7998 | — |

- 뒤집기 효과(평균 모델 1개): +0.015, Val 사진 300번 다시 뽑기에서 95% 구간 [+0.006, +0.022] (모두 0 초과).
- 8개+뒤집기 vs 팀 10개 NMS: +0.013, 95% 구간 [+0.000, +0.028].
- 모델을 17개까지 늘려도 0.81 근처에서 더 오르지 않았다.
- 2026-12-18: exp213(즉석 합성)을 넣은 평균 모델 `soup4_v6_cp3_seed123` · `soup5_v6_cp3_seed123` 로 바꾸거나 더해도 0.8116~0.8131 이라 8개 조합을 그대로 쓴다. `30_predict_best_v6.py check-val` 은 0.8124 로 같은 점수를 냈다. 설정은 `configs/best_model_v6.yaml`, 사진 검사는 [`30_predict_best_v6.py`](30_predict_best_v6.md).

2026-12-18 에 CPU 로 미리 계산한 예측(캐시 `runs/eval/fuse_cache`)을 쓴 줄은 `val_fusion_metrics.csv` 의 ms/장이 수백~수만으로 크다 (CPU 시간). 속도는 GPU 로 잰 줄만 본다.

ms/장은 전처리 · 추론 · 후처리 · 합치기의 합이다 (사진 읽기 제외). 다른 문서의 ms/장과 재는 방법이 다르다.

## 의존성

- **사용하는 것**: [`src/fusion`](../src/fusion.md) (평균 · WBF · 뒤집기), [`src/registry`](../src/registry.md), `ultralytics`
- **사용하는 곳**: 직접 실행 (최종 조건 결정용). 서비스(ai-server)에는 아직 연결하지 않았다.

## 주의사항

- Frozen Test · Bridge 는 읽지 않는다. 같은 Val 을 여러 실험 비교에 썼으므로 실제 성능은 이보다 낮을 수 있다.
- **WBF 는 신뢰도를 낮춘다.** 서비스 판정 기준(conf 0.50)을 그대로 쓰면 놓침이 늘어나므로 기준을 다시 정해야 한다.
- FP16 추론(`half=True`)은 빠르지만 평균 모델 3개에서 mAP50-95 가 0.012~0.015 떨어졌다. 채점은 FP32 로 한다.
- 최종 재학습(Train+Val)에 쓰려면 평균 모델 1개마다 B+합성 1번 + 마무리 3번을 학습해야 한다.
