#!/bin/bash
# 대량 합성(exp332)이 끝나면 scripts/90 의 두 갈래를 학습 · 비교하고, 나은 갈래로 나머지 5개를 학습 · 채점한다. Test 는 읽지 않는다.
cd "$(dirname "$0")/.." || exit 1
P=.venv/bin/python; H=models/history/kimchi_v10
until ls $H/exp332_* >/dev/null 2>&1 || grep -aq Traceback logs/mega2_a.log logs/mega2_b.log 2>/dev/null; do sleep 30; done
sleep 150   # exp332 채점이 GPU 를 비울 때까지
for arm in keep erase; do $P scripts/90_clean_labels_v10.py train $arm 0 > logs/clean_$arm.log 2>&1; done
K=$(basename $H/exp333_*.pt .pt); E=$(basename $H/exp334_*.pt .pt)
$P scripts/80_zoom_first_look_v10.py "$K" > logs/clean_score_keep.txt 2>&1
$P scripts/80_zoom_first_look_v10.py "$E" > logs/clean_score_erase.txt 2>&1
s() { grep -oE "^exp33[34] 단독: 확장 Val [0-9.]+" "$1" | awk '{print $NF}'; }
a=$(s logs/clean_score_keep.txt); b=$(s logs/clean_score_erase.txt)
[ -n "$a" ] && [ -n "$b" ] || { echo "채점 실패"; tail -3 logs/clean_*.txt logs/clean_*.log; exit 1; }
arm=$(awk -v a="$a" -v b="$b" 'BEGIN{print (b>a)?"erase":"keep"}'); first=$([ $arm = erase ] && echo "$E" || echo "$K")
echo "그대로 $a · 지움 $b → $arm"
$P scripts/90_clean_labels_v10.py train $arm 1 2 3 4 5 > logs/clean_rest.log 2>&1
rest=$(for i in 335 336 337 338 339; do basename $H/exp${i}_*.pt .pt; done)
$P scripts/80_zoom_first_look_v10.py "$first" $rest | tee logs/clean_score_all.txt
