cd "$(dirname "$0")"
for n in A B C D; do echo "===== $n $(date +%T)"; .venv/bin/python scripts/30_predict_best_v6.py --config configs/try_$n.yaml check-val 2>&1 | grep -v "^\s*$" | tail -40; done
echo "== done $(date +%T)"
