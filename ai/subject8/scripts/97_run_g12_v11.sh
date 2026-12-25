#!/bin/bash
# scripts/96 의 모델 6개를 학습하고, 모두 끝나면 확장 Val 과 G12 뒷부분 20장을 한 번 채점한다.
cd "$(dirname "$0")/.." || exit 1
P=.venv/bin/python; H=models/history/kimchi_v10
$P scripts/96_split_g12_v11.py train > logs/g12_train.log 2>&1 || { echo "학습 실패"; tail -5 logs/g12_train.log; exit 1; }
new=$(for i in 340 341 342 343 344 345; do basename "$(ls $H/exp${i}_*.pt)" .pt; done)
[ "$(echo "$new" | wc -l)" = 6 ] || { echo "모델이 6개가 아님"; exit 1; }
$P scripts/80_zoom_first_look_v10.py $new > logs/g12_val.txt 2>&1 || { echo "Val 채점 실패"; tail -5 logs/g12_val.txt; exit 1; }
$P scripts/96_split_g12_v11.py score > logs/g12_score.txt 2>&1 || { echo "채점 실패"; tail -5 logs/g12_score.txt; exit 1; }
cat logs/g12_val.txt logs/g12_score.txt
