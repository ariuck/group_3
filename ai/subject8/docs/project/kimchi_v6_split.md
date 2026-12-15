# kimchi_v6 데이터 분할 기준 및 팀 공유 안내

- 작성일: 2026-12-15
- 작업 브랜치: `feat/hyesung`
- 대상 프로젝트: `ai/subject8`
- 기존 버전: `kimchi_v5`
- 신규 버전: `kimchi_v6`

## 1. 변경 목적

기존 `kimchi_v5`의 Test 82장은 2026-10-16에 이미 확인하고 모델 개선 과정에서 참고했기 때문에, 더 이상 독립적인 최종 평가 데이터로 보기 어렵다. 이를 학습 데이터로 재활용해 Train의 작은 갈변 반점 사례를 늘린다.

동시에 기존 Bridge Holdout 156장은 전부 학습에 사용하지 않는다. Bridge의 절반 정도는 후속 교과/팀 평가를 위해 보존하고, 나머지 일부 촬영 묶음만 v6의 새 Test로 사용한다.

## 2. 최종 분할

| 역할 | 구성 | 이미지 수 | 용도 |
|---|---|---:|---|
| Train | v5 Train 558 + v5 Test 76 | **634** | 모델 학습 |
| Val | v5 Val 전체 | **104** | 실험 비교, 하이퍼파라미터/모델 선택 |
| 새 Test | Bridge G12 75 + Bridge G00 6 + 기존 Test G00 6 | **87** | 최종 평가 전용 |
| Bridge 보존 | Bridge G10 50 + G11 25 | **75** | 후속 교과/팀의 별도 평가 데이터 |

총합은 900장이다. 기존 Test 82장은 전부 Train으로 옮긴 것이 아니라, G00의 6장만 새 Test에 남기고 나머지 76장을 Train으로 이동했다.

## 3. 촬영 묶음 및 누수 방지 원칙

1. 사진을 무작위로 섞어 분할하지 않고 `capture_group` 촬영 묶음과 연속 촬영 관계를 기준으로 분리한다.
2. 기존 Test의 G00 6장(19~21번, 44~46번)은 Bridge의 G00 6장과 수 초 간격으로 촬영된 유사 장면이므로 두 묶음의 12장을 모두 새 Test에 둔다.
3. 위 G00 12장을 Train에 포함하면 사실상 같은 장면이 Train/Test 양쪽에 들어갈 수 있어 평가 누수 위험이 있다.
4. Bridge의 G12 75장은 새 Test에 배치한다.
5. Bridge의 G10 50장과 G11 25장은 이번 v6 Train/Val/Test에 넣지 않고 원본 Bridge 영역에 보존한다.
6. v5의 기존 Train과 Val은 유지한다. Val은 모델 선택에 계속 사용한다.

## 4. 작은 갈변 반점 데이터 변화

원본 이미지 기준으로 Class 5(갈변) 박스의 긴 변이 100px 미만인 사례를 집계했다.

| Split | 갈변 박스 전체 | 작은 갈변 박스(<100px) |
|---|---:|---:|
| Train | 225 | **22** |
| Val | 15 | 15 |
| 새 Test | 6 | 6 |

v5 Train의 작은 갈변 사례 8개에서 v6 Train 22개로 증가했다. 다만 새 Test의 갈변 박스는 6개뿐이므로 갈변 Recall/AP는 표본 수가 적다는 점을 명시하고 해석해야 한다.

## 5. 클래스별 객체 수

| Split | 잎/종이 | 플라스틱/돌/금속 | 가지 | 벌레 | 고무장갑 | 갈변 | 파/고추 |
|---|---:|---:|---:|---:|---:|---:|---:|
| Train | 331 | 1,260 | 627 | 334 | 0 | 225 | 165 |
| Val | 192 | 265 | 23 | 16 | 0 | 15 | 30 |
| 새 Test | 196 | 153 | 33 | 19 | 0 | 6 | 60 |

Class 6(파/고추)는 G00에서만 확보되므로, 새 Test의 파/고추 지표는 **학습에서 본 촬영 묶음에 대한 성능(seen-group performance)** 으로 별도 표기한다. 독립 촬영 묶음 일반화 성능으로 해석하면 안 된다.

## 6. 평가 및 실험 규칙

- 모델 학습과 실험 비교는 Train/Val만 사용한다.
- 새 Test는 최종 보고용 평가로만 사용한다. 새 Test 결과를 확인한 뒤 모델/하이퍼파라미터를 다시 고르면 Test가 사실상 Validation이 되므로 금지한다.
- 기존 v5 Test 기반 결과(예: exp050의 mAP50-95 0.639)는 데이터 구성이 다르므로 v6 Test 점수와 직접적인 증감 비교를 하지 않는다.
- exp050은 동일한 기존 Weight를 v6 새 Test에 적용해 새 기준점을 얻을 수 있다. 이 결과는 v6 기준 평가값으로 별도 기록한다.
- G10/G11의 보존 Bridge 75장은 이번 교과/실험의 학습·튜닝·평가에 사용하지 않는다. 후속 평가 주체와 사용 시점을 팀에서 별도로 합의한다.

## 7. 생성된 파일

- `configs/dataset_v6.yaml`: v6 YOLO 데이터셋 설정
- `manifests/split_manifest_v6.csv`: 전체 900장 분할 기록
- `manifests/train_v6.csv`, `val_v6.csv`, `test_v6.csv`, `bridge_holdout_v6.csv`: 역할별 Manifest
- `data/yolo_v6/`: v6 Train/Val/Test 이미지 및 라벨 복사본 (로컬 데이터, Git 미포함)
- `scripts/18_build_kimchi_v6.py`: v6 생성 스크립트
- `scripts/19_validate_kimchi_v6.py`: 파일/라벨/설정 검증 스크립트
- `scripts/20_evaluate_kimchi_v6_test.py`: v6 새 Test 전용 평가 스크립트

## 8. 재현 및 실행

데이터 원본은 기존 데이터 복원 절차로 로컬에 준비한 뒤 실행한다.

```bash
cd ai/subject8
.venv/bin/python scripts/18_build_kimchi_v6.py
.venv/bin/python scripts/19_validate_kimchi_v6.py
```

exp050을 v6 새 Test에서 평가할 때:

```bash
cd ai/subject8
.venv/bin/python scripts/20_evaluate_kimchi_v6_test.py \
  --model exp050_v5_s_imgsz2240_aug_seed2 \
  --confirm-v6-test
```

평가 결과는 `reports/07_kimchi_v6_test/`에 저장된다. 이미 결과 파일이 있으면 스크립트가 덮어쓰지 않고 중단한다.

## 9. 데이터 및 Git 정책

- v5 원본 Manifest, 데이터 폴더, 실험 결과는 수정하지 않는다.
- v6 이미지/라벨은 NDA 원본 데이터이므로 Git에 추가하지 않는다.
- Git에는 설정, Manifest, 스크립트, 분할 기준 문서만 반영한다.
- 팀/강사 승인 여부와 별개로, 이 브랜치의 v6 변경은 검토 후 병합한다.
