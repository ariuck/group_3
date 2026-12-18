# kimchi_v6 exp160 (P2 + COCO 시프트 넥 89.9% 이식 + 변형 반점 합성) 학습 조건 (`exp160_v6_p2_cocoshift_cp2_seed123`)

> 작성일: 2026-12-16 · 담당: 손상우 (`exp160~179` 구간) · 비교 대상: v6 일반 P2 + 합성 (`exp069`, seed 123) · v5 `exp063` (seed 123)

## 1. 학습 조건 요약

| 항목 | 값 |
|---|---|
| Model | YOLO11s-P2 (`configs/yolo11s-p2.yaml`, nc=7) |
| Dataset Version | `kimchi_v6` (Train 659장 + 변형 반점 합성 150장 = 809장 / Val 104장) |
| Train / Val Manifest | `manifests/train_v6.csv` 659장 (sha256 `eb96b72be65c`) / `manifests/val_v6.csv` 104장 (sha256 `17d3106b519f`) |
| 합성 사용 여부 · 방식 | 사용 (`synth2`, `11_train_v5.py::make_synth2`를 v6 Train에 적용: 긴 변 200px 미만 갈변 원천 79개 → 갈변 없는 Train 150장에 18~45px 변형 반점 333개 합성, `seed=0`) |
| Data 설정 | `data/yolo_v6_aug/exp072_v6_p2_cocoshift_cp2_seed123.yaml` (Val은 원본 104장, Test 81장 · Bridge 56장 미접촉) |
| 가중치 이식 방법 | COCO `yolo11s.pt` 시프트 이식 (378/593 텐서, 8,633,567/9,607,212 파라미터 = **89.9%**) / Detect 4개 헤드(P2~P5) 동등 신규 초기화 |
| Epoch | 60 |
| Batch | 1 (RTX 3060 12GB, `nbs=64` gradient 누적) |
| Image Size | 2240 |
| Seed | 123 (`deterministic=True`) |
| Optimizer | AdamW |
| Learning Rate (`lr0`) | 0.001 |
| Augmentation | 기본 + flipud 0.5 · hsv_v 0.6 · close_mosaic 10 |

## 2. COCO 시프트 넥 이식 방법 (기존 62.5% → 89.9%)

- **기존 방식 (`YOLO("configs/yolo11s-p2.yaml").load("yolo11s.pt")`)**: P2 갈래(17~22번)가 추가되면서 뒤쪽 PAN P4/P5 넥의 층 번호가 6칸 밀린다. 이름·번호가 일치하는 `0~16`번(Backbone + FPN, 전체 파라미터의 **62.5%**)만 이어받고, 번호가 밀린 `23·25·26·28`번과 Detect 헤드(37.5%)는 랜덤 초기화된다.
- **개선 이식 (`scripts/23_train_p2_coco_shift_v6.py`)**: `yolo11s.pt`의 `0~16`번에 더해 번호가 밀린 PAN P4/P5 넥 4개 층까지 1:1 매핑해 이식한다.
  - `model.0 ~ 16` → `model.0 ~ 16` (Backbone + FPN P4/P3 top-down)
  - `model.17` → `model.23` (Conv P3→P4), `model.19` → `model.25` (C3k2 P4)
  - `model.20` → `model.26` (Conv P4→P5), `model.22` → `model.28` (C3k2 P5)
  - 이식 결과: **378 / 593 텐서, 8,633,567 / 9,607,212 파라미터 (89.9%)** 사전학습 가중치 보존.
  - **Detect 헤드(`model.29`, P2·P3·P4·P5)**: 4개 스케일 헤드는 모두 동등하게 새로 초기화해 P2(stride 4)가 소형 갈변 학습 신호를 공정하게 받도록 설계했다.

## 3. 실행 환경 및 Val 104장 공식 채점 결과

| 항목 | 값 |
|---|---|
| GPU / 환경 | NVIDIA GeForce RTX 3060 12GB · Python 3.14.6 · PyTorch 2.11.0+cu128 · Ultralytics 8.4.175 |
| 학습 완료 시각 | 2026-12-15 15:44:50 (`results.csv` 60 epoch 기록, Best Epoch 59) |
| Weight 보관 | `models/history/kimchi_v6/exp160_v6_p2_cocoshift_cp2_seed123.pt` (sha256 `1c929acbc951`) |
| 실행 폴더 | `runs/exp160_v6_p2_cocoshift_cp2_seed123` |
| Val 104 전체 (`21_eval_val_classes.py`) | P `0.8912` · R `0.7945` · mAP50 `0.8784` · **mAP50-95 `0.7303`** |
| Val 104 갈변 (`disease_browning`, 15개) | P `1.0` · **R `0.3997`** · mAP50 `0.4905` · **mAP50-95 `0.2693`** |

## 4. 다른 팀원을 위한 이식 스크립트 사용법

```bash
cd ai/subject8
# 1) COCO 시프트 넥(89.9%) 이식 + v6 synth2 학습 (본인 구간 번호 사용)
.venv/Scripts/python.exe scripts/23_train_p2_coco_shift_v6.py \
  --name exp164_v6_p2_cocoshift_cp2_seed123 --epochs 60 --lr0 0.001 --seed 123

# 2) 합성 없이 순수 v6 Train 659장만 쓸 때는 --no-synth2 추가
.venv/Scripts/python.exe scripts/23_train_p2_coco_shift_v6.py \
  --name exp164_v6_p2_cocoshift_seed123 --epochs 60 --lr0 0.001 --seed 123 --no-synth2

# 3) Val 104장 클래스별 공식 채점
.venv/Scripts/python.exe scripts/21_eval_val_classes.py exp164_v6_p2_cocoshift_cp2_seed123
```

## 5. 비고

- Test(81장)와 Bridge Holdout(56장)은 학습 · 검증에 전혀 사용하지 않았다.
- `22_train_v6.py` 등록표는 직접 수정하지 않았다.
- 번호 변경: 학습할 때 이름은 exp072_v6_p2_cocoshift_cp2_seed123 였다. 등록표와 겹쳐 손상우 구간 exp160 로 바꿨다.
