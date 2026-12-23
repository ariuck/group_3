"""scripts/68 의 exp306 과 같은 조건(시작 exp269 · 같은 조각 · 10 epoch · lr0 0.0002)에 색으로 찾은 갈변 라벨과 그 둘레 조각만 더해 학습한다.

    KIMCHI_DATA=v10 .venv/bin/python scripts/81_fill_color_v10.py [refined] [시작 모델 번호 0~5 ...]   (기본 0 = exp269)
exp315 는 학습률 · epoch · 조각 구성까지 exp306 과 달라 라벨의 효과를 알 수 없었다. 채점은 scripts/80. Test 는 읽지 않는다.
refined: 색 라벨의 박스를 scripts/84 로 다듬은 것으로 바꾼다 (exp324 ~ 329).
채택 기준 (exp324 ~ 329 의 점수를 보기 전에 정함, scripts/74 와 같은 기준). ens_v10_3 의 12개에 새 6개를 똑같은 몫으로 더한 조합이
  ① 확장 Val 갈변 mAP50-95 0.5391 이상 (ens_v10_3 0.5191 + 0.02)  ② 원래 v10 Val 전체 0.8717 이상  을 모두 만족하면 Test 로 한 번 채점한다.
"""
import csv
import importlib.util
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def load(n, f):
    s = importlib.util.spec_from_file_location(n, ROOT / "scripts" / f)
    m = importlib.util.module_from_spec(s)
    s.loader.exec_module(m)
    return m


m, z = load("m68b", "68_fill_browning_labels_v10.py"), load("z74", "74_zoom_browning_v10.py")
refined = "refined" in sys.argv
pick = [int(a) for a in sys.argv[1:] if a.isdigit()] or [0]
names = [f"exp{(324 if refined else 318) + i}_v10_fillcolor{2 if refined else ''}_from{o[3:6]}_{o.split('_')[-1]}" for i, o in enumerate(m.OLD)]


def answers(split, kind="갈변"):
    if not refined or split != "train" or kind != "갈변":
        return z.answers(split, kind)
    out = z.answers(split, kind, which=("fill",))
    for q in csv.DictReader(open(ROOT / "reports/06_browning/color_boxes_refined_v10.csv", encoding="utf-8-sig")):
        out.setdefault(q["stem"], []).append([float(q[k]) for k in ("x1", "y1", "x2", "y2")])
    return out


m.OUT, m.answers = ROOT / f"data/yolo_v10_aug/fillcolor{2 if refined else ''}", answers
m.OLD, m.NEW = [m.OLD[i] for i in pick], [names[i] for i in pick]
if __name__ == "__main__":
    m.train()
