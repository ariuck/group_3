#!/usr/bin/env bash
# kimchi_v10 짧은 확인 학습 (2026-12-21 낮): 갈변 전담 exp293~295 (exp269~271 과 같은 방법, 라벨만 v10) + 석범 soup3 이어 학습 exp296~298.
#   nohup bash scripts/51_quick_v10.sh > logs/quick_v10.log 2>&1 &
# 순서: 먼저 갈변 전담 seed42 (가장 큰 개선 여지) → soup3 3개 (짧음) → 갈변 전담 나머지 2개.
cd "$(dirname "$0")/.." || exit 1
export KIMCHI_DATA=v10 MALLOC_MMAP_THRESHOLD_=33554432 MALLOC_TRIM_THRESHOLD_=536870912
P=.venv/bin/python
nvidia-smi > /dev/null || { echo "GPU 없음 — 멈춤"; exit 1; }
step() { echo "== $1 시작 $(date '+%F %T')"; shift; "$@"; echo "== 끝 (종료 코드 $?) $(date '+%F %T')"; }
step exp293 $P scripts/33_mega_synth_v6.py train exp293
for k in exp296 exp297 exp298; do step $k $P scripts/22_train_v6.py --run $k; done
step exp294-295 $P scripts/33_mega_synth_v6.py train exp294 exp295
echo "== 전체 끝 $(date '+%F %T')"
