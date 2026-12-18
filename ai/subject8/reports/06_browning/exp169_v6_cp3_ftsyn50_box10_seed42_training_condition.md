# kimchi_v6 exp169 (exp202 + 실제/합성 50장 10ep box=10 마무리) 학습 조건 (`exp169_v6_cp3_ftsyn50_box10_seed42`)

> 작성일: 2026-12-18 · 담당: 손상우 (`exp160~179` 구간) · 비교 대상: `exp202` (출발 모델, `0.7709` / 갈변 `0.2686`) · `exp112` (`exp074` 기반 동일 마무리)

## 1. 학습 조건 요약

| 항목 | 값 |
|---|---|
| Model | YOLO11s (`models/history/kimchi_v6/exp202_v6_cp3.pt`에서 이어 학습) |
| Dataset Version | `kimchi_v6` (Train 659장 + v6 `synth2` 앞 50장 = 709장 / Val 104장) |
| Train / Val Manifest | `manifests/train_v6.csv` 659장 (sha256 `eb96b72be65c`) / `manifests/val_v6.csv` 104장 (sha256 `17d3106b519f`) |
| Epoch | 10 (`warmup_epochs=0`) |
| Batch | 2 |
| Image Size | 2240 |
| Seed | 42 (`deterministic=True`) |
| Optimizer / LR | AdamW / `lr0=0.0002` |
| Loss 가중치 | `box=10.0` (기본 `7.5`), `cls=0.5` |
| Augmentation | 기본 + `flipud=0.5` · `hsv_v=0.6` |

## 2. 실행 환경 및 Val 104장 공식 채점 결과

| 항목 | 값 |
|---|---|
| GPU / 환경 | NVIDIA GeForce RTX 3060 12GB · Python 3.14.6 · PyTorch 2.11.0+cu128 · Ultralytics 8.4.175 |
| 학습 완료 시각 | 2026-12-17 18:47:50 (`results.csv` 10 epoch 기록, Best Epoch 10) |
| Weight 보관 | `models/history/kimchi_v6/exp169_v6_cp3_ftsyn50_box10_seed42.pt` (sha256 `80e35e427891`) |
| 실행 폴더 | `runs/exp169_v6_cp3_ftsyn50_box10_seed42` |
| Val 104 전체 (`21_eval_val_classes.py`) | P `0.8703` · R `0.8760` · **mAP50 `0.8959`** · **mAP50-95 `0.7875`** (단일 모델 전체 최고!) |
| Val 104 갈변 (`disease_browning`, 15개) | P `0.4430` · **R `0.4667`** · mAP50 `0.4524` · **mAP50-95 `0.3105`** |
| Val 104 잎/종이 (`leaf_paper`) | **mAP50-95 `0.8775`** |

## 3. 결론 및 비고

- 출발 모델 `exp202` (`0.7709` / 갈변 `0.2686`) 대비 **전체 `+0.0166`, 갈변 `+0.0419` 대폭 상승**하며 팀 단일 모델 전체 최고 기록(`0.7875`)을 경신했다.
- `exp167 · 168 · 169` 3-seed 평균은 전체 `0.7802` / 갈변 `0.3187`, 3모델 WBF는 **전체 `0.8021` · 잎/종이 `0.8895` · 갈변 `0.3623` (`228 ms/장`)**으로 팀 최초 80%를 돌파했다.
- Test(81장)와 Bridge Holdout(56장)은 사용하지 않았으며 `22_train_v6.py` 등록표도 직접 수정하지 않았다.
