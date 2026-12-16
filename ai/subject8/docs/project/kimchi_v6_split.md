# kimchi\_v6 Dataset 분할 기준

상태: **확정 (2026-12-15)** · 이전 기준: [kimchi\_v5\_split.md](kimchi_v5_split.md)

## 1. 목적

v5 분할에서 학습 데이터, 특히 갈변(Class 5) 작은 반점이 부족한 문제를 해결하기 위해 Test · Bridge를 다시 배정한다.

- v5 Test(82장)는 모델 개발 중 열람했으므로 독립 평가셋으로 쓰지 않는다. G07 · G14는 Train으로 옮긴다.
- v5 Bridge(156장)는 필요한 양보다 많다. 장비 연동 시험에 필요한 만큼만 남기고 나머지는 Train과 Test로 옮긴다.
- Val(104장)은 v5와 같다. 기존 실험과 같은 기준으로 비교할 수 있다.

## 2. 분할 결과

| 역할 | 촬영 묶음 | 이미지 | 용도 |
|---|---|---:|---|
| Train | v5 Train 558 + G07 26 · G14 50 (v5 Test) + G11 25 (v5 Bridge) | **659** | 학습 |
| Validation | G05 48 · G13 50 · G00 6 (v5와 같음) | **104** | 실험 비교 · 모델 선택 |
| Test | G12 75 · G00 6 (v5 Test 블록) | **81** | 최종 평가 1회 |
| Bridge Holdout | G10 50 · G00 6 (v5 Bridge 블록) | **56** | 장비 연동 시험 |
| 합계 | | **900** | |

변경 요약 (v5 → v6):

| 이동 | 묶음 | 이미지 | 이유 |
|---|---|---:|---|
| Test → Train | G07 · G14 | 76 | 열람한 Test. 작은 반점 14개 |
| Bridge → Train | G11 | 25 | 작은 반점 5개 |
| Bridge → Test | G12 | 75 | 6개 클래스를 모두 포함하는 미열람 묶음 |
| Test 유지 | G00 v5 Test 블록 | 6 | 파·고추 평가 |
| Bridge 유지 | G10 · G00 v5 Bridge 블록 | 56 | 미열람 · 6개 클래스 포함 |

## 3. 분할 원칙

1. **배정 단위는 촬영 묶음이다.** 촬영 간격 5분 초과 지점에서 나눈 18개 묶음(G00~G17)을 통째로 한 역할에 배정한다. 같은 묶음 안의 연속 사진은 같은 장면 · 같은 이물이다.
2. **예외는 G00 하나다.** 파·고추(Class 6) 255박스 중 250개가 G00에만 있다. v5와 같은 시간순 블록(Train 32 · Val 6 · Test 6 · Bridge 6)을 그대로 쓴다.
3. **Val은 고정한다.** 모델 선택 기준이 바뀌지 않게 하고, v5 학습 결과와 같은 Val로 비교한다.
4. **열람한 사진은 Train 또는 Test에만 둔다.** Bridge에는 한 번도 평가에 쓰지 않은 사진만 둔다.
5. **Test와 Bridge는 6개 클래스(0 · 1 · 2 · 3 · 5 · 6)를 모두 포함한다.**
6. **위 조건을 만족하는 배정 중 Train 갈변 작은 반점이 가장 많은 배정을 택한다.**

## 4. 배정 근거

### 4.1 묶음별 판단

대상은 v5 Test · Bridge에 있던 묶음이다. 박스 수는 클래스 0 · 1 · 2 · 3 · 5 · 6 순서다.

| 묶음 | 이미지 | 클래스 박스 | 갈변 작은 반점 (<100px) | 배정 | 근거 |
|---|---:|---|---:|---|---|
| G07 | 26 | 10 · 90 · 21 · 13 · 3 · 0 | 2 | Train | 열람한 Test |
| G14 | 50 | 13 · 50 · 179 · 10 · 13 · 0 | 12 | Train | 열람한 Test. 작은 반점이 가장 많은 묶음 |
| G11 | 25 | 0 · 127 · 0 · 0 · 7 · 0 | 5 | Train | 클래스 2종뿐이라 평가셋으로 부적합. 작은 반점 5개 |
| G12 | 75 | 196 · 153 · 33 · 19 · 6 · 0 | 6 | Test | 미열람 묶음 중 유일하게 클래스 0 · 1 · 2 · 3 · 5를 모두 충분히 포함 |
| G10 | 50 | 6 · 46 · 248 · 10 · 3 · 0 | 2 | Bridge | 미열람 · 클래스 0 · 1 · 2 · 3 · 5 포함. 작은 반점 2개로 Train 기여가 작음 |
| G00 (v5 Test 블록) | 6 | 0 · 0 · 0 · 0 · 0 · 30 | 0 | Test | 열람 사진이라 Bridge에 둘 수 없음 |
| G00 (v5 Bridge 블록) | 6 | 0 · 0 · 0 · 0 · 0 · 30 | 0 | Bridge | Bridge의 Class 6 |

G10 · G11에는 촬영 간격 90초 이상의 경계가 없어 나누지 않는다. G12는 Train과 나누면 같은 묶음이 학습과 평가에 걸치므로 통째로 배정한다.

### 4.2 후보 비교

| 후보 | Train | Test | Bridge | Train 작은 반점 | Test 갈변 | 판정 |
|---|---:|---:|---:|---:|---:|---|
| v5 | 558 | 82 | 156 | 8 | 16 | 기준선 |
| 초안 (Test = G12 + G00 12, Bridge = G10 + G11) | 634 | 87 | 75 | 22 | 6 | 기각: G11 반점 5개가 Bridge에 묶임 · Bridge에 Class 6 없음 |
| Bridge 절반 유지 (G12를 Test 50 · Bridge 25로 분할) | 634 | 81 | 81 | 22 | 11 | 기각: G12를 두 역할로 나눔 · Train 반점 증가 없음 |
| G10도 Train (Bridge = G00 6) | 709 | 81 | 6 | 29 | 6 | 기각: Bridge가 Class 6만 남아 장비 시험 불가 |
| Test = G10, Bridge = G12 | 659 | 56 | 81 | 27 | 3 | 기각: Test 갈변 3 · 클래스 0 6박스 |
| Val 재구성 (G13 → Train) | 709 이상 | | | 39 | | 기각: Val 갈변 15 → 3으로 모델 선택 불가 · 기존 실험과 비교 불가 |
| **채택** | **659** | **81** | **56** | **27** | **6** | 조건을 모두 만족하는 배정 중 Train 반점 최대 |

## 5. 분포

### 5.1 클래스 박스 수

| 역할 | 0 잎·종이 | 1 플라스틱·돌·금속 | 2 가지 | 3 벌레 | 5 갈변 | 6 파·고추 |
|---|---:|---:|---:|---:|---:|---:|
| Train | 331 | 1,387 | 627 | 334 | 232 | 165 |
| Validation | 192 | 265 | 23 | 16 | 15 | 30 |
| Test | 196 | 153 | 33 | 19 | 6 | 30 |
| Bridge | 6 | 46 | 248 | 10 | 3 | 30 |

Class 4(고무장갑)는 전체 0박스로 학습 · 평가 대상이 아니다.

### 5.2 갈변 크기 (박스 긴 변 기준)

| 역할 | < 50px | < 100px | < 200px | ≥ 200px | 중앙값 |
|---|---:|---:|---:|---:|---:|
| v5 Train | 4 | 8 | 56 | 153 | |
| **v6 Train** | **18** | **27** | **79** | 153 | 248px |
| Validation | 12 | 15 | 15 | 0 | 25px |
| Test | 1 | 6 | 6 | 0 | 58px |
| Bridge | 2 | 2 | 2 | 1 | 40px |

Val 갈변 15개는 모두 100px 미만이고 12개가 50px 미만이다. v5 Train의 갈변은 대부분 G09의 넓은 갈변(200px 이상)이었다. v6에서 50px 미만 반점이 4개에서 18개로 늘어 Train과 Val의 갈변 크기 차이가 줄어든다.

### 5.3 촬영 날짜별 이미지 수

| 날짜 | Train | Val | Test | Bridge |
|---|---:|---:|---:|---:|
| 0410 | 132 | 6 | 6 | 6 |
| 0411 | 202 | 48 | 0 | 0 |
| 0424 | 175 | 50 | 75 | 50 |
| 0513 | 150 | 0 | 0 | 0 |

## 6. 검증 (`scripts/19_validate_kimchi_v6.py`)

| 항목 | 기준 | 결과 |
|---|---|---|
| 역할별 이미지 수 | 659 / 104 / 81 / 56 | 일치 |
| 묶음 배정 | 여러 역할에 걸치는 묶음은 G00뿐 | 일치 |
| 이미지 · 라벨 짝, 라벨 형식, 좌표 범위 | 오류 0 | 900장 · 4,397박스 오류 0 |
| 완전 중복 (sha256) | 역할 간 0 | 0 |
| 근사 중복 (dHash 256bit 거리 ≤ 40) | 역할 간 0쌍 | 0쌍. 최소 거리 Val↔Train 73 · Test↔Train 73 · Bridge↔Train 71 · Test↔Bridge 76 |
| 평가 사진 ↔ Train 최근접 촬영 간격 | G00 외 300초 초과 | Val G05 2,091초 · Val G13 1,677초 · Test G12 3,693초 · Bridge G10 817초. G00은 36~52초 |
| Ultralytics 데이터 설정 | `check_det_dataset` 통과 | 통과 |

## 7. 학습 · 평가 절차

1. **실험 비교는 Validation으로 한다.** 클래스별 지표는 `scripts/21_eval_val_classes.py`로 기록한다.
2. **조건마다 seed 3개(123 · 7 · 42)로 학습하고 평균으로 비교한다.** 채택 기준은 기존과 같이 mAP50-95 +0.02 이상이다.
3. **첫 실험은 `scripts/22_train_v6.py`에 정의된 두 조건이다.**

   | 실험 | 조건 | seed 123 · 7 · 42 | 비교 대상 (v5) |
   |---|---|---|---|
   | exp066~068 | B (YOLO11s · imgsz 2240 · batch 2 · 증강, Final exp050과 같은 조건) | exp066 · 067 · 068 | exp018 · 016 · 015 |
   | exp069~071 | P2 검출층 + 변형 반점 합성 (합성 원천 = v6 Train) | exp069 · 070 · 071 | exp063 · 062 · 061 |

   이어서 등록한 실험 (전체 목록은 `scripts/22_train_v6.py` 맨 위 설명과 `RUNS`):

   | 실험 | 조건 | seed | 비교 대상 | 담당 |
   |---|---|---|---|---|
   | exp072~076 | B + 변형 반점 합성 (P2 없음). v5 exp057에서 갈변 0.094 → 0.226, 전체도 상승 | 123 · 7 · 42 · 1 · 2 | 같은 seed의 v6 B | 강동연 · 지혜성 · 김동훈 |
   | exp077 · 078 | B | 1 · 2 | exp049 · 050 | 김동훈 (완료) |
   | exp120 | B + 변형 반점 합성 **2배** (합성 사진 150 → 300장, `data/yolo_v6_aug_x2`) | 123 | exp072 | 김동훈 |
   | exp140 | **P2 검출층만** (합성 없음) — P2와 합성의 효과 구분 | 123 | exp066 · 069 | 이후영 |
   | exp180 · 181 | **서비스 모델 exp050에서 이어 학습** + 변형 반점 합성 (20 epoch, lr0 0.0002, warmup 없음) | 123 · 7 | exp050 (다른 Class 유지 여부) | 지혜성 |

   - **타일 추론 채점 (학습 없음)**: `scripts/23_eval_tiles_v6.py <실행 …>` — Val 사진을 2×2로 겹치게 잘라 추론한 결과를 전체 사진 추론과 합쳐 다시 채점한다 (`reports/06_browning/val_tile_metrics.csv`). 추론 시간도 함께 기록한다.
   - **실험 번호는 사람별 구간을 쓴다** (PC 여러 대가 동시에 학습해도 겹치지 않게): 강동연 exp100~119 · 김동훈 exp120~139 · 이후영 exp140~159 · 손상우 exp160~179 · 지혜성 exp180~199. exp079~099는 쓰지 않는다. 학습 전에 `RUNS`에 먼저 등록해 main에 올리고, 결과를 올릴 때 같은 경로 파일이 main에 없는지 확인한다.

4. **최종 조건을 정한 뒤 Train + Val(763장)로 한 번 재학습한다** (`--refit`). 같은 조건 · 같은 epoch이며, 마지막 epoch Weight를 쓴다. Val 반점 15개까지 학습에 넣기 위한 단계다. 재학습 모델은 Val로 평가하지 않는다.
5. **Test는 재학습 모델로 한 번만 평가한다** (`scripts/20_evaluate_kimchi_v6_test.py`). Test 결과를 보고 조건을 바꾸지 않는다.
6. **Bridge는 장비 연동 시험에만 쓴다.** 학습 · 선택 · 평가에 쓰지 않는다.

## 8. 해석 시 주의

| 항목 | 내용 |
|---|---|
| Test 갈변 6박스 | 박스 1개가 Recall 약 17%p에 해당한다. 갈변은 지표와 함께 검출 수(n/6)를 기록한다. 갈변 성능 판단은 Val(15박스) 3-seed 평균을 기준으로 한다. |
| G00 | Test · Val · Bridge의 G00 6장은 Train과 같은 촬영 묶음이다. Test는 전체 81장과 독립 Test 75장(G12)을 따로 기록한다. |
| Val 낙관 편향 | Val은 v5부터 모델 선택에 써 왔다. 최종 성능은 Test로 보고한다. |
| Test 구성 | G12는 마른 잎 장면(클래스 0 196박스)이 많다. v5 Test와 구성이 달라 점수를 직접 비교하지 않는다. |
| 촬영 날짜 | 평가 사진은 모두 Train과 같은 날짜에 촬영된 사진이 있다 (v5와 같음). 날짜 단위 분리는 클래스 0 주제 묶음이 모두 0424에 있어 불가능하다. |

## 9. 재현

사전 조건: v5 원본 데이터 `data/yolo`(train · val · test)와 `data/bridge_holdout`이 있어야 한다 (`scripts/00_setup.py`). v6 이미지 · 라벨(`data/yolo_v6`)과 합성 데이터(`data/yolo_v6_aug`)는 Git에 넣지 않는다.

```bash
cd ai/subject8
.venv/bin/python scripts/18_build_kimchi_v6.py        # data/yolo_v6 · manifests/*_v6.csv · configs/dataset_v6.yaml
.venv/bin/python scripts/19_validate_kimchi_v6.py     # V6_VALIDATION_OK 확인

.venv/bin/python scripts/22_train_v6.py --run exp066 exp067 exp068
.venv/bin/python scripts/21_eval_val_classes.py exp066_v6_s_imgsz2240_aug_seed123 exp067_v6_s_imgsz2240_aug_seed7 exp068_v6_s_imgsz2240_aug

.venv/bin/python scripts/22_train_v6.py --refit <최종 실험 번호>
.venv/bin/python scripts/20_evaluate_kimchi_v6_test.py --model <최종 실행명>_refit --confirm-v6-test
```

| 산출물 | 위치 |
|---|---|
| 분할 목록 | `manifests/split_manifest_v6.csv` · `train_v6.csv` · `val_v6.csv` · `test_v6.csv` · `bridge_holdout_v6.csv` |
| 데이터 설정 | `configs/dataset_v6.yaml` |
| Weight | `models/history/kimchi_v6/<실행>.pt` |
| 학습 조건 기록 | `reports/06_browning/<실행>_training_condition.md` |
| Val 클래스별 지표 | `reports/06_browning/val_class_metrics.csv` |
| Test 결과 | `reports/07_kimchi_v6_test/` |
