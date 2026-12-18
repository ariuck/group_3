# kimchi_v6 exp168 (exp201 + 실제/합성 50장 10ep box=10 마무리) 학습 조건 (`exp168_v6_cp3_ftsyn50_box10_seed7`)

> 작성일: 2026-12-18 · 담당: 손상우 (`exp160~179` 구간) · 비교 대상: `exp201` (출발 모델, `0.7788` / 갈변 `0.3050`) · `exp111` (`exp073` 기반 동일 마무리)

## 1. 학습 조건 요약

| 항목 | 값 |
|---|---|
| Model | YOLO11s (`models/history/kimchi_v6/exp201_v6_cp3_seed7.pt`에서 이어 학습) |
| Dataset Version | `kimchi_v6` (Train 659장 + v6 `synth2` 앞 50장 = 709장 / Val 104장) |
| Train / Val Manifest | `manifests/train_v6.csv` 659장 (sha256 `eb96b72be65c`) / `manifests/val_v6.csv` 104장 (sha256 `17d3106b519f`) |
| Epoch | 10 (`warmup_epochs=0`) |
| Batch | 2 |
| Image Size | 2240 |
| Seed | 7 (`deterministic=True`) |
| Optimizer / LR | AdamW / `lr0=0.0002` |
| Loss 가중치 | `box=10.0` (기본 `7.5`), `cls=0.5` |
| Augmentation | 기본 + `flipud=0.5` · `hsv_v=0.6` |

## 2. 실행 환경 및 Val 104장 공식 채점 결과

| 항목 | 값 |
|---|---|
| GPU / 환경 | NVIDIA GeForce RTX 3060 12GB · Python 3.14.6 · PyTorch 2.11.0+cu128 · Ultralytics 8.4.175 |
| 학습 완료 시각 | 2026-12-17 18:29:09 (`results.csv` 10 epoch 기록, Best Epoch 4) |
| Weight 보관 | `models/history/kimchi_v6/exp168_v6_cp3_ftsyn50_box10_seed7.pt` (sha256 `0b96f8baeb04`) |
| 실행 폴더 | `runs/exp168_v6_cp3_ftsyn50_box10_seed7` |
| Val 104 전체 (`21_eval_val_classes.py`) | P `0.9470` · R `0.8386` · mAP50 `0.8855` · **mAP50-95 `0.7735`** |
| Val 104 갈변 (`disease_browning`, 15개) | **P `0.9384`** · R `0.3333` · mAP50 `0.4927` · **mAP50-95 `0.2926`** |
| Val 104 잎/종이 (`leaf_paper`) | mAP50-95 `0.8621` |

## 3. 결론 및 비고

- `exp167 · 168 · 169` 3-seed 평균 전체 `0.7802` / 갈변 `0.3187`, 3모델 WBF **전체 `0.8021` · 갈변 `0.3623` (`228 ms/장`)** 달성.
- Test(81장)와 Bridge Holdout(56장)은 사용하지 않았으며 `22_train_v6.py` 등록표도 직접 수정하지 않았다.
