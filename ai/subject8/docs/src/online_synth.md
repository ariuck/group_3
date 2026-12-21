# `subject8/src/online_synth.py`

> 학습 중 즉석 합성 — 학습 사진을 불러올 때마다 갈변 반점과 이물을 그 자리에서 붙인다 (epoch 마다 다른 합성 사진).

[← 코드 문서 목차](../README.md) · [코드 보기](../../src/online_synth.py)

## 주요 구성요소

| 이름 | 설명 |
|---|---|
| `OnlineSynth(yolo_dir, no_cabbage_stems, prob=0.9, spots=3, size_px=(18, 45), objects=True)` | 반점 원천(Train 갈변 중 긴 변 200px 미만) · 이물 원천(배추 없는 G17 사진)을 읽어 둔다 |
| `OnlineSynth.eligible(label)` | 배추가 있고 갈변이 없는 실제 Train 사진만 합성 (정상 김치 사진 · G17 · 갈변 사진은 그대로) |
| `OnlineSynth.__call__(label)` | 사진 복사본에 반점 `spots`개 + 이물 2개(잎/종이 1 + 다른 Class 1)를 붙이고 박스를 더한다 |
| `SynthYOLODataset` | `update_labels_info` 전에 합성하는 `YOLODataset` (Dataloader 프로세스가 다시 불러올 수 있게 모듈 최상위) |

## 의존성

- **사용하는 것**: [`src/synth_v6`](synth_v6.md) (`spot_sources` · `spot_variant` · `load_objects` · `vary`), `ultralytics`, `opencv-python`
- **사용하는 곳**: [`scripts/22_train_v6.py`](../../scripts/22_train_v6.py) 의 `online_synth_setting` (`data.online` 이 있는 실험만, 학습용 데이터셋만)

## 주의사항

- 불러온 사진은 긴 변 2240 으로 줄어 있으므로 반점 크기 · 여백을 그 배율에 맞춘다.
- 원본 배열은 바꾸지 않는다 (mosaic 버퍼가 같은 배열을 다시 쓴다).
- 미리 3만 장을 만들면 이 PC 에서 9시간 넘게 · 90GB 가 들어 즉석 합성으로 바꿨다. 학습은 epoch 당 약 70분 (목록 3.3만 줄).
- **결과 (exp213, 2026-12-18): 채택하지 않음.** exp200 에서 10 epoch, Val mAP50-95 0.764 (진짜 사진만 exp203 0.784), 잎/종이 0.851 · 갈변 0.247. 평균 모델 · 8개 조합에 넣어도 0.8125 → 0.8124~0.8131 로 차이가 없었다.
- 난수는 Dataloader 프로세스마다 다르므로 같은 seed 로 다시 학습해도 합성 사진은 똑같지 않다.
