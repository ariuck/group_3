# kimchi_v10 exp298 (석범 soup3_v6_cp3 를 v10 라벨로 10 epoch 이어 학습) 학습 조건 (`exp298_v10_soup3cp3_ftsyn50_seed42`)

> 자동 생성: `train_detector.py` · 2026-12-21 14:14

## 학습 조건

| 항목 | 값 |
|---|---|
| Model | YOLO11s (`/tmp/claude-1000/s/429191555669/scratchpad/sb/ai/subject8/models/history/kimchi_v6/soup3_v6_cp3_seed42.pt` 에서 이어 학습) |
| Dataset Version | `kimchi_v10` |
| Train / Val Manifest | `manifests/train_v6.csv` 659장 (sha256 b73c864f6fe6) / `manifests/val_v6.csv` 104장 (sha256 20ca28dc2280) |
| Data 설정 | `data/yolo_v10_aug/exp298_v10_soup3cp3_ftsyn50_seed42.yaml` |
| Epoch | 10 |
| Batch | 2 |
| Image Size | 2240 |
| Seed | 42 (deterministic=True) |
| Optimizer | AdamW |
| Learning Rate (lr0) | 0.0002 |
| Augmentation | 기본 + 상하반전 flipud 0.5 (기본 0) · 밝기 hsv_v 0.6 (기본 0.4) — exp007 과 같음 |

## 실행 환경

| 항목 | 값 |
|---|---|
| PC (host) | DESKTOP-761SQI1 |
| OS | Ubuntu 26.04.1 LTS (kernel 6.18.58.1-microsoft-standard-WSL2) |
| CPU / RAM | 12th Gen Intel(R) Core(TM) i7-12700 / 15 GB |
| GPU | NVIDIA GeForce RTX 3060 (device 0, 드라이버 610.88) |
| GPU 최대 사용 메모리 | 6.7 GB |
| Python | 3.14.4 |
| Ultralytics | 8.4.175 |
| PyTorch / CUDA | 2.14.1+cu130 / 13.0 |
| 학습 시작 | 2026-12-21 13:53:29 |
| 학습 종료 | 2026-12-21 14:14:29 |
| 걸린 시간 | 21분 0초 |
| 실행 폴더 | `runs/exp298_v10_soup3cp3_ftsyn50_seed42` |

## 학습 점검 (가이드 17.4)

| 항목 | 결과 | 내용 |
|---|:---:|---|
| best.pt 생성 | ✅ | `runs/exp298_v10_soup3cp3_ftsyn50_seed42/weights/best.pt` |
| last.pt 생성 | ✅ | `runs/exp298_v10_soup3cp3_ftsyn50_seed42/weights/last.pt` |
| results.csv 생성 | ✅ | 10 epoch 기록 |
| 매 Epoch Validation 실행 | ✅ | metrics/mAP50(B) 칸이 모든 epoch 에 있음 |
| Loss NaN/inf 없음 | ✅ | 이상 값 0칸 |
| Weight 별도 보관 | ✅ | `models/history/kimchi_v10/exp298_v10_soup3cp3_ftsyn50_seed42.pt` (sha256 0ea4f290cf36) |

## 메모

- Test(81장) · Bridge(56장)는 학습 · 검증에 쓰지 않았다. 학습 전 data/yolo_v10 train · val 이 manifests/*_v6.csv 와 같은지 확인했다.
- 분할 기준: docs/project/kimchi_v6_split.md
- 비교 대상: soup3_v6_cp3_seed42 (시작 모델).
- soup3_v6_cp3_seed42 에서 v10 Train 실제 사진 + 합성 50장으로 10 epoch (lr0 0.0002). seed 42.
- 변형 반점 합성 150장 × 3개 (seed 0, `data/yolo_v10_aug/synth2`, Git 제외) 중 앞 50장만 사용.
- 참고: best epoch 8 학습 중 Validation P 0.897 · R 0.885 · mAP50 0.914 · mAP50-95 0.787
