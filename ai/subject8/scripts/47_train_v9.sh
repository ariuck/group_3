#!/usr/bin/env bash
# kimchi_v9 (v8 + 갈변 후보 판정: Train +95 · Val +26) 3-seed. exp263~271 과 같은 순서 · 조건, Train 라벨만 다르다. 채점은 v9 Val · v8 Val 둘 다.
#   nohup bash scripts/47_train_v9.sh > logs/train_v9.log 2>&1 &
cd "$(dirname "$0")/.." || exit 1
export KIMCHI_DATA=v9 MALLOC_MMAP_THRESHOLD_=33554432 MALLOC_TRIM_THRESHOLD_=536870912
P=.venv/bin/python
S=(seed42 seed123 seed7)
for j in 0 1 2; do
  s=${S[$j]} b=$((284 + j)) f=$((287 + j)) m=$((290 + j))
  echo "== $s 시작 $(date '+%F %T')"
  $P scripts/22_train_v6.py --run exp$b && $P scripts/22_train_v6.py --run exp$f &&
    $P scripts/33_mega_synth_v6.py train exp$m &&
    for d in v9 v8; do $P scripts/31_browning_tiles_v6.py eval --data $d exp${b}_v9_cp2_ep80_$s exp${f}_v9_cp2_ep80_ftsyn50_$s:exp${m}_v9_cp2ep80_megasynth_$s; done
  echo "== $s 끝 (종료 코드 $?) $(date '+%F %T')"
done
