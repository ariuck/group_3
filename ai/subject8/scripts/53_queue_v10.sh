#!/usr/bin/env bash
# kimchi_v10 확인 학습 큐 (51 을 대신함, 2026-12-21 12:40): exp293 이 끝난 뒤
#   ① exp299 하드 네거티브 (exp293 에서 10ep, 가장 먼저: 갈변 오검출이 줄어드는지)
#   ② exp296~298 석범 soup3 를 v10 으로 이어 학습  ③ exp294 · 295 갈변 전담  ④ exp300 · 301 하드 네거티브
#   nohup bash scripts/53_queue_v10.sh > logs/queue_v10.log 2>&1 &
cd "$(dirname "$0")/.." || exit 1
export KIMCHI_DATA=v10 MALLOC_MMAP_THRESHOLD_=33554432 MALLOC_TRIM_THRESHOLD_=536870912
P=.venv/bin/python
nvidia-smi > /dev/null || { echo "GPU 없음 — 멈춤"; exit 1; }
step() { echo "== $1 시작 $(date '+%F %T')"; shift; "$@"; echo "== $1 끝 (종료 코드 $?) $(date '+%F %T')"; }
while pgrep -f "33_mega_synth_v6.py train exp293" > /dev/null; do sleep 20; done
[ -f models/history/kimchi_v10/exp293_v10_cp2ep80_megasynth_seed42.pt ] || { echo "exp293 Weight 없음 — 멈춤"; exit 1; }
step exp299 $P scripts/52_hardneg_v10.py train exp299
for k in exp296 exp297 exp298; do step $k $P scripts/22_train_v6.py --run $k; done
step exp294-295 $P scripts/33_mega_synth_v6.py train exp294 exp295
step exp300-301 $P scripts/52_hardneg_v10.py train exp300 exp301
echo "== 전체 끝 $(date '+%F %T')"
