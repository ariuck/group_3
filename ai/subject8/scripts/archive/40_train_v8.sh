#!/usr/bin/env bash
# kimchi_v8 3-seed 재학습 (v7 과 같은 방법, 라벨만 v8). seed 마다 기본 → 마무리 → 갈변 전담(대량 합성) → v8 Val 채점. 한 seed 가 실패해도 다음 seed 는 계속한다.
#   nohup bash scripts/40_train_v8.sh > logs/train_v8.log 2>&1 &
cd "$(dirname "$0")/.." || exit 1
export KIMCHI_DATA=v8 MALLOC_MMAP_THRESHOLD_=33554432 MALLOC_TRIM_THRESHOLD_=536870912
P=.venv/bin/python
for j in 0 1 2; do
  s=(seed42 seed123 seed7); b=$((240 + j)) f=$((243 + j)) m=$((246 + j)); s=${s[$j]}
  echo "== $s 시작 $(date '+%F %T')"
  $P scripts/22_train_v6.py --run exp$b && $P scripts/22_train_v6.py --run exp$f &&
    $P scripts/33_mega_synth_v6.py train exp$m &&
    $P scripts/31_browning_tiles_v6.py eval --data v8 exp${b}_v8_cp2_$s exp${f}_v8_cp2_ftsyn50_$s:exp${m}_v8_megasynth_$s
  echo "== $s 끝 (종료 코드 $?) $(date '+%F %T')"
done
