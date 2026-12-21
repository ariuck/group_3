# kimchi_v6 exp209 (exp200 계열 → 실제 사진 + 합성 50장, box 손실 10 10 epoch 마무리) 학습 조건 (`exp209_v6_cp3_ftsyn50_box10_seed123`)

> 자동 생성: `train_detector.py` · 2026-12-17 13:09

## 학습 조건

| 항목 | 값 |
|---|---|
| Model | YOLO11s (`models/history/kimchi_v6/exp200_v6_cp3_seed123.pt` 에서 이어 학습) |
| Dataset Version | `kimchi_v6` |
| Train / Val Manifest | `manifests/train_v6.csv` 659장 (sha256 b73c864f6fe6) / `manifests/val_v6.csv` 104장 (sha256 20ca28dc2280) |
| Data 설정 | `data/yolo_v6_aug_obj/exp209_v6_cp3_ftsyn50_box10_seed123.yaml` |
| Epoch | 10 |
| Batch | 2 |
| Image Size | 2240 |
| Seed | 123 (deterministic=True) |
| Optimizer | AdamW |
| Learning Rate (lr0) | 0.0002 |
| Augmentation | 기본 + 상하반전 flipud 0.5 (기본 0) · 밝기 hsv_v 0.6 (기본 0.4) — exp007 과 같음 |

## 실행 환경

| 항목 | 값 |
|---|---|
| PC (host) | DESKTOP-BC30EOV |
| OS | Ubuntu 26.04.1 LTS (kernel 6.18.58.1-microsoft-standard-WSL2) |
| CPU / RAM | 12th Gen Intel(R) Core(TM) i7-12700 / 15 GB |
| GPU | NVIDIA GeForce RTX 3060 (device 0, 드라이버 610.88) |
| GPU 최대 사용 메모리 | 6.7 GB |
| Python | 3.14.4 |
| Ultralytics | 8.4.175 |
| PyTorch / CUDA | 2.14.1+cu130 / 13.0 |
| 학습 시작 | 2026-12-17 12:53:27 |
| 학습 종료 | 2026-12-17 13:09:50 |
| 걸린 시간 | 16분 23초 |
| 실행 폴더 | `runs/exp209_v6_cp3_ftsyn50_box10_seed123` |

## 학습 점검 (가이드 17.4)

| 항목 | 결과 | 내용 |
|---|:---:|---|
| best.pt 생성 | ✅ | `runs/exp209_v6_cp3_ftsyn50_box10_seed123/weights/best.pt` |
| last.pt 생성 | ✅ | `runs/exp209_v6_cp3_ftsyn50_box10_seed123/weights/last.pt` |
| results.csv 생성 | ✅ | 10 epoch 기록 |
| 매 Epoch Validation 실행 | ✅ | metrics/mAP50(B) 칸이 모든 epoch 에 있음 |
| Loss NaN/inf 없음 | ✅ | 이상 값 0칸 |
| Weight 별도 보관 | ✅ | `models/history/kimchi_v6/exp209_v6_cp3_ftsyn50_box10_seed123.pt` (sha256 ba69b9bc1460) |

## 메모

- Test(81장) · Bridge(56장)는 학습 · 검증에 쓰지 않았다. 학습 전 data/yolo_v6 train · val 이 manifests/*_v6.csv 와 같은지 확인했다.
- 분할 기준: docs/project/kimchi_v6_split.md
- 비교 대상: exp200_v6_cp3_seed123 (시작 모델, 같은 seed).
- exp200_v6_cp3_seed123 Weight 에서 시작해 v6 Train 실제 사진 + 합성 50장, box 손실 10으로 10 epoch 이어 학습 (lr0 0.0002, warmup 없음). seed 123.
- 변형 반점 합성 150장 × 3개 (seed 0, `data/yolo_v6_aug_obj/synth2`, Git 제외) 중 앞 50장만 사용.
- 이물 합성: 위 사진마다 G17 이물 2개(잎/종이 1 + 다른 Class 1)를 배추 위에 붙임 (seed 0, `data/yolo_v6_aug_obj/synth3`, Git 제외).
- 참고: best epoch 9 학습 중 Validation P 0.890 · R 0.898 · mAP50 0.897 · mAP50-95 0.788
