# `subject8/scripts/31_find_missing_labels_v6.py`

> 라벨이 빠졌을 수 있는 이물 찾기 — 모델이 높은 신뢰도로 찾았는데 어떤 라벨 박스와도 겹치지 않는 박스를 후보로 모으고, 사람이 확인한 것만 Train 라벨에 넣는다.

[← 코드 문서 목차](../README.md) · [코드 보기](../../scripts/31_find_missing_labels_v6.py)

## 사용법

```bash
cd ai/subject8
.venv/bin/python scripts/31_find_missing_labels_v6.py --split train --device cpu     # 후보 찾기 (Train)
.venv/bin/python scripts/31_find_missing_labels_v6.py --split val --device cpu       # 후보 찾기 (Val, 보고만)
.venv/bin/python scripts/31_find_missing_labels_v6.py --apply                        # 확인한 추가분을 Train 라벨에 넣기
```

| 입력 | 출력 |
|---|---|
| `models/history/kimchi_v6/soup3_v6_cp3_seed123.pt`, `data/yolo_v6` Train · Val | `reports/06_browning/missing_label_candidates_<split>.csv` · `.jpg` (후보 확대 모음, 번호 `#n`) |
| `reports/06_browning/label_additions_v6_train.csv` (사람이 확인한 박스) | `data/yolo_v6/labels/train/*.txt` 에 줄 추가, 원본 `data/label_fixes/kimchi_v6/before/` |

## 주요 구성요소

| 이름 | 설명 |
|---|---|
| `CONF` · `FREE_IOU` | 후보 기준: 신뢰도 0.4 이상, 모든 라벨 박스와 IoU 0.1 미만 |
| `apply_additions()` | 추가 표의 박스를 Train 라벨에 넣는다. 같은 줄은 다시 넣지 않고, 그 사진으로 만든 정상 김치 사진을 지운다 |

## 결과 (2026-12-17)

| 구분 | 후보 | 판정 |
|---|---|---|
| Train 659장 | 30개 | 6개 추가 (갈변 3 · 대파 3) · 10개 팀 확인 필요 (`label_review_v6_train.csv`) · 14개 배추 조각 오검출 |
| Val 104장 | 13개 | 보고만 (Val 을 바꾸면 지난 실험과 비교할 수 없다) |

## 주의사항

- 후보는 모델의 추측이다. 기존 라벨과 나란히 놓고 같은 모양인 것만 넣었다.
- `--apply` 는 Train 라벨만 바꾼다. Val · Frozen Test · Bridge 는 바꾸지 않는다.
- 추가한 6개는 Train 박스 약 3,000개의 0.2% 이다. exp213 부터 이 라벨로 학습했다 (exp212 까지는 이전 라벨).
