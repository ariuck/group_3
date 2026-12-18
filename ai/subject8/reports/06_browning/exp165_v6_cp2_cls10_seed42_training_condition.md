# kimchi_v6 exp165 (B + 변형 반점 합성 + 분류 손실 2배 강화) 학습 조건 (`exp165_v6_cp2_cls10_seed42`)

> 작성일: 2026-12-17 · 담당: 손상우 (`exp160~179` 구간) · 비교 대상: `exp074` (v6 B + 합성, 동일 seed 42, `cls=0.5`)

## 1. 학습 조건 요약

| 항목 | 값 |
|---|---|
| Model | YOLO11s (`yolo11s.pt`, COCO 사전학습) |
| Dataset Version | `kimchi_v6` (Train 659장 + 변형 반점 합성 150장 = 809장 / Val 104장) |
| Train / Val Manifest | `manifests/train_v6.csv` 659장 (sha256 `eb96b72be65c`) / `manifests/val_v6.csv` 104장 (sha256 `17d3106b519f`) |
| 합성 사용 여부 · 방식 | 사용 (`synth2`, v6 원천 79개 → 150장에 333개 변형 반점 합성, `seed=0`) |
| Epoch | 50 |
| Batch | 2 |
| Image Size | 2240 |
| Seed | 42 (`deterministic=True`) |
| Optimizer | AdamW |
| Learning Rate (`lr0`) | 0.001 |
| Loss 가중치 | **`cls=1.0`** (기본 `0.5` 대비 2배 — 저확신도 갈변 후보 탈락 개선 검증) |
| Augmentation | 기본 + `flipud=0.5` · `hsv_v=0.6` (`scale=0.5`, `close_mosaic=10`) |

## 2. 실행 환경 및 Val 104장 공식 채점 결과

| 항목 | 값 |
|---|---|
| GPU / 환경 | NVIDIA GeForce RTX 3060 12GB · Python 3.14.6 · PyTorch 2.11.0+cu128 · Ultralytics 8.4.175 |
| 학습 완료 시각 | 2026-12-16 18:38:56 (`results.csv` 50 epoch 기록, Best Epoch 34) |
| Weight 보관 | `models/history/kimchi_v6/exp165_v6_cp2_cls10_seed42.pt` (sha256 `8f9a6d364eac`) |
| 실행 폴더 | `runs/exp165_v6_cp2_cls10_seed42` |
| Val 104 전체 (`21_eval_val_classes.py`) | P `0.8920` · R `0.8573` · mAP50 `0.8802` · **mAP50-95 `0.7596`** |
| Val 104 갈변 (`disease_browning`, 15개) | P `0.6534` · **R `0.4667`** · mAP50 `0.4988` · **mAP50-95 `0.3245`** |
| Val 104 잎/종이 (`leaf_paper`) | mAP50-95 `0.7989` |

## 3. 결론 및 비고

- 동일 seed 42의 `exp074` (`0.7755` / 갈변 `0.3042`) 대비 **갈변 `mAP50-95`는 `+0.0203` 상승 (`0.3245`)**했으나, 잎/종이 하락(`0.7989`)으로 전체 `mAP50-95`는 `0.7596` (`-0.0159`)으로 소폭 낮았다.
- `exp166` (seed 2) 포함 2-seed 평균은 전체 `0.7616` / 갈변 `0.2766`으로, 기본 `cls=0.5` (`exp074·076` 평균 `0.7747` / 갈변 `0.3183`) 유지가 더 안정적임을 확인했다.
- Test(81장)와 Bridge Holdout(56장)은 학습 · 검증에 전혀 사용하지 않았으며, `22_train_v6.py` 등록표도 직접 수정하지 않았다.
- 실행 스크립트: `scripts/26_train_v6_tuned.py`
