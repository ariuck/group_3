#!/usr/bin/env bash
# 주말 실험 (kimchi_v8, 번호 exp260~274 임시). 41_train_v8_cp3.sh 다음에 돌린다.
#   ① 갈변 전담 1단계 20 epoch (exp260~262, 시작 모델 exp240~242) → 마무리 모델 exp243~245 와 짝지어 채점
#   ①' 두 갈변 반씩 합치기(mix) 30% (exp272~274, 시작 exp240~242) → exp246~248 (mix 없음)과 비교
#   ② 80 epoch 기본(exp263~265) → 마무리(exp266~268) → 갈변 전담(exp269~271) → 채점
#   nohup bash scripts/43_weekend_v8.sh > logs/weekend_v8.log 2>&1 &
cd "$(dirname "$0")/.." || exit 1
export KIMCHI_DATA=v8 MALLOC_MMAP_THRESHOLD_=33554432 MALLOC_TRIM_THRESHOLD_=536870912
P=.venv/bin/python
S=(seed42 seed123 seed7)
for j in 0 1 2; do
  s=${S[$j]} m=$((260 + j)) f=$((243 + j))
  echo "== ① $s 시작 $(date '+%F %T')"
  $P scripts/33_mega_synth_v6.py train exp$m &&
    $P scripts/31_browning_tiles_v6.py eval --data v8 exp${f}_v8_cp2_ftsyn50_$s:exp${m}_v8_cp2_mega20_$s
  echo "== ① $s 끝 (종료 코드 $?) $(date '+%F %T')"
done
for j in 0 1 2; do
  s=${S[$j]} m=$((272 + j)) f=$((243 + j))
  echo "== ①' $s 시작 $(date '+%F %T')"
  $P scripts/33_mega_synth_v6.py train exp$m &&
    $P scripts/31_browning_tiles_v6.py eval --data v8 exp${f}_v8_cp2_ftsyn50_$s:exp${m}_v8_cp2_megamix_$s
  echo "== ①' $s 끝 (종료 코드 $?) $(date '+%F %T')"
done
for j in 0 1 2; do
  s=${S[$j]} b=$((263 + j)) f=$((266 + j)) m=$((269 + j))
  echo "== ② $s 시작 $(date '+%F %T')"
  $P scripts/22_train_v6.py --run exp$b && $P scripts/22_train_v6.py --run exp$f &&
    $P scripts/33_mega_synth_v6.py train exp$m &&
    $P scripts/31_browning_tiles_v6.py eval --data v8 exp${b}_v8_cp2_ep80_$s exp${f}_v8_cp2_ep80_ftsyn50_$s:exp${m}_v8_cp2ep80_megasynth_$s
  echo "== ② $s 끝 (종료 코드 $?) $(date '+%F %T')"
done
