# `subject8/scripts/profile_dataset.py`

> `kimchi_v5` 라벨로 데이터 특성표를 만든다 — Class별 사진·박스 수, 병해·갈변 박스 크기 분포, 갈변이 있는 촬영 묶음. 분할을 다시 정하거나 갈변 대응을 논의할 때 근거로 쓴다.

[← 코드 문서 목차](../README.md) · [코드 보기](../../scripts/profile_dataset.py) · [결과 보기](../../reports/01_data/data_profile_kimchi_v5.md)

## 사용법

```bash
cd ai/subject8
.venv/bin/python scripts/profile_dataset.py
```

| 입력 | 출력 (Git 에 올림) |
|---|---|
| `data/yolo/labels/{train,val,test}/`, `data/bridge_holdout/labels/` (로컬, Git 제외), `manifests/split_manifest.csv` | `reports/01_data/data_profile_kimchi_v5.md` |

## 주요 구성요소

| 이름 | 설명 |
|---|---|
| `size_bin(long_px)` | 갈변 박스 긴 변(px) → `small`(<100) · `medium`(100~300) · `large`(≥300) |
| `load_manifest()` | 사진 이름 → 촬영 묶음 · 이미지 유형 |
| `collect(info)` | 분할별 라벨을 읽어 Class별 사진·박스 수, 갈변 크기 분포, 묶음별 갈변 수를 센다 |
| `main()` | Markdown 보고서 작성 |

## 의존성

- **사용하는 것**: 표준 라이브러리만 (`csv` 는 매니페스트 읽기에만, `pathlib`, `collections`)
- **사용하는 곳**: 직접 실행

## 주의사항

- 왜 크기를 3구간으로 나누나: 실패 분석에서 Train 갈변(잎 전체)과 평가 쪽 갈변(작은 반점)의 크기 차이가 Recall 0의 주원인으로 나왔다. 100px 은 Val·Test 반점(중앙값 20~25px)과 Train 갈변(중앙값 200px 이상)을 가르는 값이다.
- px 은 모든 사진을 원본 해상도 4848×2704 로 보고 환산한다. 갈변이 있는 묶음은 모두 이 해상도의 김치 사진이다.
- 라벨을 읽기만 하고 데이터·분할은 바꾸지 않는다. 사진이 없어도 라벨 폴더만 있으면 실행된다.
