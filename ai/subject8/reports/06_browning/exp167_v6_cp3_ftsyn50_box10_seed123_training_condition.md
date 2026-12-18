# kimchi_v6 exp167 (exp200 + 실제/합성 50장 10ep box=10 마무리) 학습 조건 (`exp167_v6_cp3_ftsyn50_box10_seed123`)

> 작성일: 2026-12-18 · 담당: 손상우 (`exp160~179` 구간) · 비교 대상: `exp200` (출발 모델, `0.7739` / 갈변 `0.2747`) · `exp110` (`exp072` 기반 동일 마무리)

## 1. 학습 조건 요약

| 항목 | 값 |
|---|---|
| Model | YOLO11s (`models/history/kimchi_v6/exp200_v6_cp3_seed123.pt`에서 이어 학습) |
| Dataset Version | `kimchi_v6` (Train 659장 + v6 `synth2` 앞 50장 = 709장 / Val 104장) |
| Train / Val Manifest | `manifests/train_v6.csv` 659장 (sha256 `eb96b72be65c`) / `manifests/val_v6.csv` 104장 (sha256 `17d3106b519f`) |
| Epoch | 10 (`warmup_epochs=0`) |
| Batch | 2 |
| Image Size | 2240 |
| Seed | 123 (`deterministic=True`) |
| Optimizer / LR | AdamW / `lr0=0.0002` |
| Loss 가중치 | `box=10.0` (기본 `7.5`), `cls=0.5` |
| Augmentation | 기본 + `flipud=0.5` · `hsv_v=0.6` |

## 2. 실행 환경 및 Val 104장 공식 채점 결과

| 항목 | 값 |
|---|---|
| GPU / 환경 | NVIDIA GeForce RTX 3060 12GB · Python 3.14.6 · PyTorch 2.11.0+cu128 · Ultralytics 8.4.175 |
| 학습 완료 시각 | 2026-12-17 18:10:22 (`results.csv` 10 epoch 기록, Best Epoch 8) |
| Weight 보관 | `models/history/kimchi_v6/exp167_v6_cp3_ftsyn50_box10_seed123.pt` (sha256 `75abfe527e38`) |
| 실행 폴더 | `runs/exp167_v6_cp3_ftsyn50_box10_seed123` |
| Val 104 전체 (`21_eval_val_classes.py`) | P `0.8875` · R `0.8695` · mAP50 `0.8885` · **mAP50-95 `0.7797`** |
| Val 104 갈변 (`disease_browning`, 15개) | P `0.5375` · **R `0.5333`** · mAP50 `0.5043` · **mAP50-95 `0.3529`** (단일 모델 갈변 최고!) |
| Val 104 잎/종이 (`leaf_paper`) | mAP50-95 `0.8292` |

## 3. 결론 및 비고

- 출발 모델 `exp200` (`0.7739` / 갈변 `0.2747`) 대비 전체 `+0.0058`, **갈변 `+0.0782` 대폭 상승**하며 단일 모델 갈변 최고 기록(`0.3529`)을 달성했다.
- `exp167 · 168 · 169` 3-seed 평균은 전체 `0.7802` / 갈변 `0.3187`이며, 3모델 WBF (`29_fuse_models_v6.py eval --method wbf`)는 **전체 `0.8021` · 잎/종이 `0.8895` · 갈변 `0.3623` (`228 ms/장`)**으로 팀 최초 80%를 돌파했다.
- Test(81장)와 Bridge Holdout(56장)은 사용하지 않았으며 `22_train_v6.py` 등록표도 직접 수정하지 않았다.
