#!/usr/bin/env bash
# kimchi_v8 + cp3(이물 합성) 3-seed. seed 마다 기본 → 마무리 → 갈변 전담 → v8 Val 채점. 번호 exp250~258 임시.
#   nohup bash scripts/41_train_v8_cp3.sh > logs/train_v8_cp3.log 2>&1 &
cd "$(dirname "$0")/.." || exit 1
export KIMCHI_DATA=v8 MALLOC_MMAP_THRESHOLD_=33554432 MALLOC_TRIM_THRESHOLD_=536870912
P=.venv/bin/python
for j in 0 1 2; do
  s=(seed42 seed123 seed7); b=$((250 + j)) f=$((253 + j)) m=$((256 + j)); s=${s[$j]}
  echo "== $s 시작 $(date '+%F %T')"
  $P scripts/22_train_v6.py --run exp$b && $P scripts/22_train_v6.py --run exp$f &&
    $P scripts/33_mega_synth_v6.py train exp$m &&
    $P scripts/31_browning_tiles_v6.py eval --data v8 exp${b}_v8_cp3_$s exp${f}_v8_cp3_ftsyn50_$s:exp${m}_v8_cp3_megasynth_$s
  echo "== $s 끝 (종료 코드 $?) $(date '+%F %T')"
done
