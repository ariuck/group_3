# kimchi\_v8 Dataset 변경 안내

상태: **Train · Val · Test 라벨 보정 완료 (2026-12-18, 지혜성 판정) · 팀 확인 필요** · 이전 버전: [kimchi\_v7\_labels.md](kimchi_v7_labels.md)

## 1. 한 줄 요약

**kimchi\_v7에, v7 모델이 찾은 후보 중 사람이 맞다고 한 갈변과 나뭇가지를 더했다. Test는 팀원이 눈으로 검수한 갈변을 더했다.** 사진과 분할은 v6 · v7과 같다. 사진 수를 늘리는 증강은 하지 않았다.

## 2. 바뀐 내용 (v7 대비)

| 구분 | 사진 | 라벨이 바뀐 사진 | 갈변 박스 v7 → v8 | 나뭇가지 박스 v7 → v8 |
|---|---:|---:|---:|---:|
| Train | 659 | 78 | 322 → **403** (+81) | 627 → 631 (+4) |
| Val | 104 | 19 | 41 → **61** (+20) | 그대로 |
| Test | 81 | 66 | 6 → **229** (+223, 사람 검수) | 그대로 |
| Bridge | 56 | – | 넣지 않음 | – |

- 추가한 박스 105개 목록: [`manifests/label_changes_v8.csv`](../../manifests/label_changes_v8.csv)
- 후보 140곳과 판정: [`reports/06_browning/label_candidates_v7.csv`](../../reports/06_browning/label_candidates_v7.csv) (`decision` 열)
- Test 추가 223개 목록: [`manifests/label_changes_v8_test.csv`](../../manifests/label_changes_v8_test.csv) · 검수 기록: [`reports/06_browning/test_review_v8/`](../../reports/06_browning/test_review_v8/README.md)
- 바뀐 사진의 라벨 파일: `data/label_fixes/kimchi_v8/` (train · val · test)

### 후보는 어떻게 찾았나

v7로 학습한 갈변 전담 모델 3개(exp236~238) 중 2개 이상이 확신도 0.50 이상으로 찾았는데, v7 라벨에 갈변이 없던 곳이다 (`scripts/38_browning_candidates_v7.py`). 라벨은 사람이 사진을 보고 정했다.

- 갈변으로 넣지 않은 것: 잎 조각, 시들거나 마른 잎, 너무 옅은 것, 빨간 조각(플라스틱으로 추정), 나뭇가지 조각
- 나뭇가지로 넣은 것: 확실하다고 한 4곳(후보 55 · 56 · 57 · 59)만. "아마도"인 49 · 52번과 플라스틱 추정 25 · 27 · 101번은 넣지 않았다.

## 3. 내 PC에서 만드는 방법

사진은 회사 자료라 Git에 없다. `data/yolo_v6`가 있는 PC에서 아래 두 줄을 차례로 실행한다. v6 · v7 폴더는 바뀌지 않는다.

```bash
cd ai/subject8
git pull                                          # feat/hyesung (또는 main 에 합쳐진 뒤 main)
.venv/bin/python scripts/35_build_kimchi_v7.py   # data/yolo_v7 이 이미 있으면 건너뛴다
.venv/bin/python scripts/39_build_kimchi_v8.py   # 마지막에 V8_BUILD_OK
.venv/bin/python scripts/42_build_kimchi_v8_test.py   # Test 라벨. 마지막에 V8_TEST_BUILD_OK
```

결과는 `data/yolo_v8`, 설정 파일은 `configs/dataset_v8.yaml`(학습용, Test 없음)과 `configs/dataset_v8_test.yaml`(마지막 Test 채점용)이다.

### 학습할 때

- `scripts/22_train_v6.py` · `scripts/33_mega_synth_v6.py` 앞에 `KIMCHI_DATA=v8`을 붙이면 v8로 학습한다.
- 실행 이름에 `_v8_`을 넣는다 (예: `exp161_v8_...`). 이름과 데이터 버전이 다르면 학습이 멈춘다.
- 번호는 사람별 구간을 쓴다. exp240~248은 지혜성이 v8 3-seed 재학습에 임시로 쓰고 있다.
- **지금 v6 · v7로 학습 중이면 끝난 뒤에 받는다.** 결과는 그대로 유효하다.

## 4. 실험을 기록할 때

- 구글 시트 `실험일지` 탭 한 곳에 적고, "데이터셋 버전" 칸에 `kimchi_v8`이라고 적는다.
- **v6 · v7 점수와 바로 비교하지 않는다.** Val 정답이 다르다. 비교할 모델은 v8 Val로 다시 채점한다:
  `.venv/bin/python scripts/31_browning_tiles_v6.py eval --data v8 <실행>` (결과 `reports/06_browning/val_v8_metrics.csv`)
- 너무 작거나 흐린 갈변을 뺀 점수: `.venv/bin/python scripts/37_visible_browning_eval.py eval --data v8 <실행>`. 기준은 v7과 같고, v8 Val 갈변 61개 중 28개가 해당한다.

## 5. 기존 모델을 v8 Val로 다시 채점한 결과

v8 Val(갈변 61개)로 채점. 숫자는 3-seed 평균, "전체 / 갈변" mAP50-95. 결과 파일 `reports/06_browning/val_v8_metrics.csv`, `val_v8_visible_metrics.csv`.

| 모델 | 학습 라벨 | 전체 | 갈변 |
|---|---|---|---|
| B (exp066~068) | v6 | 0.749 | 0.148 |
| cp2 (exp072~074) | v6 | 0.766 | 0.272 |
| cp3 (exp200~202) | v6 | 0.770 | 0.258 |
| cp2 (exp230~232) | v7 | 0.783 | 0.342 |
| 갈변 전담 교체 (exp196~198) | v6 | 0.800 | 0.496 |
| 갈변 전담 교체 (exp220, 1개) | v6 | 0.820 | 0.582 |
| 갈변 전담 교체 (exp236~238) | v7 | **0.821** | **0.606** |

- v7 전담(exp236~238)은 v6 전담(exp196~198)보다 +0.021 · +0.111, 세 seed 모두 높아 채택 기준(+0.02)을 넘는다.
- 단 v8 후보를 exp236~238이 찾았으므로 유리할 수 있고, 같은 방식의 exp220(v6 라벨)도 0.820 · 0.582라 라벨 효과만으로 보긴 어렵다. 최종 판단은 v8 재학습(exp240~248) 결과로 한다.

### 5-1. v8 라벨로 다시 학습한 결과 (exp240~248, 3-seed, v8 Val)

| 모델 | seed42 | seed123 | seed7 | 평균 전체 · 갈변 | v7 라벨 학습(재채점)과 차이 |
|---|---|---|---|---|---|
| cp2 기본 (exp240~242) | 0.790 · 0.412 | 0.794 · 0.372 | 0.788 · 0.370 | 0.791 · 0.385 | +0.008 · +0.043 |
| 마무리 (exp243~245) | 0.791 · 0.413 | 0.798 · 0.413 | 0.792 · 0.371 | 0.793 · 0.399 | – |
| 갈변 전담 교체 (exp246~248) | 0.827 · 0.643 | 0.826 · 0.595 | 0.828 · 0.593 | **0.827 · 0.610** | +0.006 · +0.004 |

- 갈변 전담 교체가 kimchi\_v8 Val 최고다(전체 0.827 · 갈변 0.610).
- 다만 v7 라벨로 학습한 전담(exp236~238)과 차이가 작고 seed마다 엇갈려서 채택 기준(+0.02)에 못 미친다. 라벨 81개를 더한 효과는 기본 모델 갈변(+0.043)에서만 뚜렷하다.
- 확신도 0.50에서 전담 모델의 갈변 오검출이 32~61개로 많다. 다음 개선은 찾는 수보다 오검출을 줄이는 쪽이 우선이다.

## 6. Test 라벨 (사람 검수 확정)

- 팀원들이 Test 81장을 사람 눈으로 보고 갈변이 있는 칸을 메모했다. 그 메모를 보고 상자 313곳을 그렸다(`manifests/label_changes_v7_test_draft.csv`). 모델 예측은 쓰지 않았다.
- 검수 기록(팀원 메모 원본 · 313곳 판정표): [`reports/06_browning/test_review_v8/`](../../reports/06_browning/test_review_v8/README.md)
- 2026-12-18 판정: 빨강("갈변으로 그릴 것") **223곳만 넣고**, 파랑("애매") **90곳은 모두 뺐다**. 확정 목록은 `manifests/label_changes_v8_test.csv`.
- 결과: Test 갈변 6 → **229개** (66장 바뀜). 다른 Class는 그대로다. v6 Test(`data/yolo_v6`)는 바꾸지 않았다.
- 만드는 법: `.venv/bin/python scripts/42_build_kimchi_v8_test.py` → `data/yolo_v8/{images,labels}/test`, `configs/dataset_v8_test.yaml`. 학습용 `dataset_v8.yaml`에는 Test가 없다.
- **Test 점수는 모든 실험이 끝난 뒤 최종 모델로 한 번만 낸다.** Test 결과를 보고 학습을 바꾸지 않는다.
- 남은 확인: 메모가 없던 T01~03 · T11 · T12 · T15를 사람이 봤는지, 위치를 못 찾은 칸(`확인용_갈변박스/00_먼저_읽어주세요.txt`)은 갈변 없이 두었다.

## 7. 한계

- 후보를 모델로 찾았으므로 모델이 놓친 갈변은 아직 빠져 있을 수 있다. Val 104장을 모델 결과 없이 사람이 훑는 일은 아직 하지 않았다.
- v6 모델(exp196~198)과 v7 모델(exp236~238)이 찾은 후보를 모두 판정했으므로, v7 때보다는 두 모델 사이의 비교가 공정하다. 다만 후보를 찾은 전담 모델 쪽이 기본 모델보다 유리할 수 있다.

## 8. 변경 기록

| 날짜 | 내용 |
|---|---|
| 2026-12-18 | v7 후보 140곳 판정 → kimchi\_v8 (갈변 +101 · 나뭇가지 +4). v8 3-seed 재학습 시작 (exp240~248, 임시 번호) |
| 2026-12-18 | 기존 모델 v8 Val 재채점 결과 추가. 구글 시트 실험일지를 날짜순으로 정렬 |
| 2026-12-18 | Test 검수 확정: 빨강 223곳 넣고 파랑(애매) 90곳 제외 → Test 갈변 6 → 229 (scripts/42) |
| 2026-12-18 | v8 재학습 exp240~248 결과 추가 (전담 교체 0.827 · 0.610). 주말 실험 exp250~274 대기 |
