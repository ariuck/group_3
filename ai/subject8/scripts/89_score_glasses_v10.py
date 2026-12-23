"""scripts/86 의 결과를 scripts/80 과 같은 확장 Val 로 채점한다. CPU, Test 는 읽지 않는다.
기준은 scripts/81 과 같다 (0.5391 · 0.8717): 12개 + exp324~329 에 가장 좋은 안경 결과를 더한 조합으로 판정."""
import pickle
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.argv = sys.argv[:1]
exec(compile((ROOT / "scripts/80_zoom_first_look_v10.py").read_text(encoding="utf-8").split("old, fill =")[0], "80", "exec"))
D = pickle.load(open(b.CACHE / "glasses.pkl", "rb"))
kinds = sorted({k for _, k in D}, key=lambda k: k != "plain")
for n in ("exp306", "exp324"):
    for k in kinds:
        show(f"{n} {k}", D[n, k])
        if k != "plain":
            show(f"{n} 원본 + {k}", b.fuse([D[n, "plain"], D[n, k]], .7))
base = [get(n) for n in m68.OLD + m68.NEW + sorted(p.name.split("__")[0] for p in b.CACHE.glob("exp32[4-9]_*__t1408_none.pkl"))]
show("18개", b.fuse(base, .7))
for k in kinds[1:]:
    show(f"18개 + {k} 2개", b.fuse(base + [D[n, k] for n in ("exp306", "exp324")], .7))
