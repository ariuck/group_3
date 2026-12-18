# kimchi_v6 exp069 (P2 + 변형 반점 합성) 학습 조건 (`exp069_v6_p2_cp2_seed123`)

> 자동 생성: `train_detector.py` · 2026-12-15 19:37

## 학습 조건

| 항목 | 값 |
|---|---|
| Model | YOLO11s-p2 (`configs/yolo11s-p2.yaml`, COCO `yolo11s.pt` 에서 맞는 층만) |
| Dataset Version | `kimchi_v6` |
| Train / Val Manifest | `manifests/train_v6.csv` 659장 (sha256 b73c864f6fe6) / `manifests/val_v6.csv` 104장 (sha256 20ca28dc2280) |
| Data 설정 | `data/yolo_v6_aug/exp069_v6_p2_cp2_seed123.yaml` |
| Epoch | 50 |
| Batch | 1 |
| Image Size | 2240 |
| Seed | 123 (deterministic=True) |
| Optimizer | AdamW |
| Learning Rate (lr0) | 0.001 |
| Augmentation | 기본 + 상하반전 flipud 0.5 (기본 0) · 밝기 hsv_v 0.6 (기본 0.4) — exp007 과 같음 |

## 실행 환경

| 항목 | 값 |
|---|---|
| PC (host) | DESKTOP-HUOM76A |
| OS | Ubuntu 22.04.5 LTS (kernel 6.18.58.1-microsoft-standard-WSL2) |
| CPU / RAM | 12th Gen Intel(R) Core(TM) i7-12700 / 15 GB |
| GPU | NVIDIA GeForce RTX 3060 (device 0, 드라이버 610.88) |
| GPU 최대 사용 메모리 | 5.2 GB |
| Python | 3.14.8 |
| Ultralytics | 8.4.175 |
| PyTorch / CUDA | 2.14.1+cu130 / 13.0 |
| 학습 시작 | 2026-12-15 17:17:09 |
| 학습 종료 | 2026-12-15 19:37:42 |
| 걸린 시간 | 140분 33초 |
| 실행 폴더 | `runs/exp069_v6_p2_cp2_seed123` |

## 학습 점검 (가이드 17.4)

| 항목 | 결과 | 내용 |
|---|:---:|---|
| best.pt 생성 | ✅ | `runs/exp069_v6_p2_cp2_seed123/weights/best.pt` |
| last.pt 생성 | ✅ | `runs/exp069_v6_p2_cp2_seed123/weights/last.pt` |
| results.csv 생성 | ✅ | 50 epoch 기록 |
| 매 Epoch Validation 실행 | ✅ | metrics/mAP50(B) 칸이 모든 epoch 에 있음 |
| Loss NaN/inf 없음 | ✅ | 이상 값 0칸 |
| Weight 별도 보관 | ✅ | `models/history/kimchi_v6/exp069_v6_p2_cp2_seed123.pt` (sha256 cf4b9819741e) |

## 메모

- Test(81장) · Bridge(56장)는 학습 · 검증에 쓰지 않았다. 학습 전 data/yolo_v6 train · val 이 manifests/*_v6.csv 와 같은지 확인했다.
- 분할 기준: docs/project/kimchi_v6_split.md
- 비교 대상: exp063_v5 (v5 Train, 같은 조건 · 같은 seed).
- P2 검출층 + 변형 반점 합성. 합성 원천은 v6 Train 갈변(긴 변 200px 미만). seed 123.
- 변형 반점 합성 150장 × 3개 (seed 0, `data/yolo_v6_aug/synth2`, Git 제외).
- 모델 구조: `configs/yolo11s-p2.yaml` (YOLO11s + P2 검출층), COCO `yolo11s.pt` 에서 이름 · 모양이 같은 층만 이어받음.
- 참고: best epoch 49 학습 중 Validation P 0.759 · R 0.703 · mAP50 0.792 · mAP50-95 0.667
