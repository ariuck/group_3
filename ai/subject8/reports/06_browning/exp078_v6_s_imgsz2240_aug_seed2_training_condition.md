# kimchi_v6 exp078 (B) 학습 조건 (`exp078_v6_s_imgsz2240_aug_seed2`)

> 자동 생성: `train_detector.py` · 2026-12-15 16:33

## 학습 조건

| 항목 | 값 |
|---|---|
| Model | YOLO11s (`yolo11s.pt`, COCO 사전학습) |
| Dataset Version | `kimchi_v6` |
| Train / Val Manifest | `manifests/train_v6.csv` 659장 (sha256 b73c864f6fe6) / `manifests/val_v6.csv` 104장 (sha256 20ca28dc2280) |
| Data 설정 | `configs/dataset_v6.yaml` |
| Epoch | 50 |
| Batch | 2 |
| Image Size | 2240 |
| Seed | 2 (deterministic=True) |
| Optimizer | AdamW |
| Learning Rate (lr0) | 0.001 |
| Augmentation | 기본 + 상하반전 flipud 0.5 (기본 0) · 밝기 hsv_v 0.6 (기본 0.4) — exp007 과 같음 |

## 실행 환경

| 항목 | 값 |
|---|---|
| PC (host) | DESKTOP-9NRVOPM |
| OS | Ubuntu 26.04.1 LTS (kernel 6.18.58.1-microsoft-standard-WSL2) |
| CPU / RAM | 12th Gen Intel(R) Core(TM) i7-12700 / 15 GB |
| GPU | NVIDIA GeForce RTX 3060 (device 0, 드라이버 610.88) |
| GPU 최대 사용 메모리 | 6.7 GB |
| Python | 3.14.4 |
| Ultralytics | 8.4.175 |
| PyTorch / CUDA | 2.14.1+cu130 / 13.0 |
| 학습 시작 | 2026-12-15 15:17:49 |
| 학습 종료 | 2026-12-15 16:33:17 |
| 걸린 시간 | 75분 28초 |
| 실행 폴더 | `runs/exp078_v6_s_imgsz2240_aug_seed2` |

## 학습 점검 (가이드 17.4)

| 항목 | 결과 | 내용 |
|---|:---:|---|
| best.pt 생성 | ✅ | `runs/exp078_v6_s_imgsz2240_aug_seed2/weights/best.pt` |
| last.pt 생성 | ✅ | `runs/exp078_v6_s_imgsz2240_aug_seed2/weights/last.pt` |
| results.csv 생성 | ✅ | 50 epoch 기록 |
| 매 Epoch Validation 실행 | ✅ | metrics/mAP50(B) 칸이 모든 epoch 에 있음 |
| Loss NaN/inf 없음 | ✅ | 이상 값 0칸 |
| Weight 별도 보관 | ✅ | `models/history/kimchi_v6/exp078_v6_s_imgsz2240_aug_seed2.pt` (sha256 d2c9dd368703) |

## 메모

- Test(81장) · Bridge(56장)는 학습 · 검증에 쓰지 않았다. 학습 전 data/yolo_v6 train · val 이 manifests/*_v6.csv 와 같은지 확인했다.
- 분할 기준: docs/project/kimchi_v6_split.md
- 비교 대상: exp050_v5 (v5 Train, 같은 조건 · 같은 seed).
- B 조건(exp050 과 같음)을 v6 Train 으로 학습. seed 2.
- 참고: best epoch 47 학습 중 Validation P 0.949 · R 0.819 · mAP50 0.849 · mAP50-95 0.756
- 번호 변경: 학습할 때 이름은 `exp073_v6_s_imgsz2240_aug_seed2` 였다. `feat/subject8-v6-round7` 의 실험 등록 번호에 맞춰 exp078 로 바꿨다 (조건 · Weight 는 그대로). `runs/exp078_v6_s_imgsz2240_aug_seed2/args.yaml` 에는 학습 당시 이름이 남아 있다.
