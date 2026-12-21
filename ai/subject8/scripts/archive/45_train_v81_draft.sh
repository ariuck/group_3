#!/usr/bin/env bash
# kimchi_v81 (임시 초안: v8 + Train 갈변 후보 121곳) 3-seed. exp263~271 과 같은 순서 · 조건, Train 라벨만 다르다. 채점은 v8 Val.
#   nohup bash scripts/45_train_v81_draft.sh > logs/train_v81.log 2>&1 &
cd "$(dirname "$0")/.." || exit 1
export KIMCHI_DATA=v81 MALLOC_MMAP_THRESHOLD_=33554432 MALLOC_TRIM_THRESHOLD_=536870912
P=.venv/bin/python
S=(seed42 seed123 seed7)
for j in 0 1 2; do
  s=${S[$j]} b=$((275 + j)) f=$((278 + j)) m=$((281 + j))
  echo "== $s 시작 $(date '+%F %T')"
  $P scripts/22_train_v6.py --run exp$b && $P scripts/22_train_v6.py --run exp$f &&
    $P scripts/33_mega_synth_v6.py train exp$m &&
    $P scripts/31_browning_tiles_v6.py eval --data v8 exp${b}_v81_cp2_ep80_$s exp${f}_v81_cp2_ep80_ftsyn50_$s:exp${m}_v81_cp2ep80_megasynth_$s
  echo "== $s 끝 (종료 코드 $?) $(date '+%F %T')"
done
