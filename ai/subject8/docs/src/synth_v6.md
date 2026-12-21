# `subject8/src/synth_v6.py`

> kimchi_v6 합성 — 갈변 반점 붙이기, 배추 없는 G17 사진의 이물을 배추 위에 붙이기, 이물을 지운 정상 김치 사진 만들기.

[← 코드 문서 목차](../README.md) · [코드 보기](../../src/synth_v6.py)

## 주요 구성요소

| 이름 | 설명 |
|---|---|
| `load_objects(yolo_dir, stems)` · `cutout` · `vary` | G17 사진의 이물을 박스 안 배경과 구별해 오려 내고, 크기 0.9~1.3배 · 회전 · 밝기를 바꾼다 |
| `paste_objects(yolo_dir, stems, base_images, out_dir, workers=1)` | 사진마다 이물 2개(잎/종이 1 + 다른 Class 1)를 배추 위(채도 60 이상 60%)에 붙인다. `workers>1` 이면 여러 프로세스 |
| `spot_variant(patch, rng, size_px)` · `paste_spots(...)` | 갈변 반점을 오려 크기 · 모양 · 색을 바꿔 붙인다 (`11_train_v5.py` 의 make_synth2 와 같은 결과) |
| `paste_spots_parallel(picks, srcs, seed, workers, **cfg)` | 위를 여러 프로세스로. 사진마다 난수를 따로 정해 프로세스 수와 상관없이 결과가 같다 |
| `spot_sources(yolo_dir, max_px=200)` | 학습 중 즉석 합성용 반점 원천 (Train 갈변 중 긴 변 200px 미만, 박스보다 25% 넓게) |
| `erase_objects(yolo_dir, stems, out_dir, variants=4, workers=4)` | 이물 박스를 같은 사진의 깨끗한 배추 조각으로 덮어 빈 라벨의 정상 김치 사진을 만든다 |
| `_best_patch` | 덮을 조각 고르기: 박스 둘레 띠와 밝기 평균 · 편차가 가장 비슷한 자리 (1/4 크기에서 찾음, 차이 14 넘으면 그 박스는 건너뜀) |

## 의존성

- **사용하는 것**: `opencv-python`, `numpy`, `Pillow`
- **사용하는 곳**: `scripts/22_train_v6.py`, `scripts/11_train_v5.py` (make_synth2), [`src/online_synth`](online_synth.md)

## 주의사항

- 원천은 Train 뿐이다. Val · Frozen Test · Bridge 는 읽지 않는다.
- 정상 김치 사진은 Train 509장(G17 제외) × 4 중 덮을 조각을 못 찾은 사진을 빼고 1,468장, 라벨을 고친 6장의 20장을 지워 1,448장 (`data/yolo_v6_normal`, Git 제외). 눈으로 본 6장 중 2장에 옅은 네모 자국이 있었다.
- 여러 프로세스는 `cv2.setNumThreads(1)` 로 돌린다 (안 하면 오히려 느려졌다).
