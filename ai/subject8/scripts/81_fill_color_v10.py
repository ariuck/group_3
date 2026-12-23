"""scripts/68 의 exp306 과 같은 조건(시작 exp269 · 같은 조각 · 10 epoch · lr0 0.0002)에 색으로 찾은 갈변 라벨과 그 둘레 조각만 더해 학습한다.

    KIMCHI_DATA=v10 .venv/bin/python scripts/81_fill_color_v10.py [시작 모델 번호 0~5 ...]   (기본 0 = exp269)
exp315 는 학습률 · epoch · 조각 구성까지 exp306 과 달라 라벨의 효과를 알 수 없었다. 채점은 scripts/80. Test 는 읽지 않는다.
"""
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
pick = [int(a) for a in sys.argv[1:]] or [0]
names = [f"exp{318 + i}_v10_fillcolor_from{o[3:6]}_{o.split('_')[-1]}" for i, o in enumerate(m.OLD)]
m.OUT, m.answers = ROOT / "data/yolo_v10_aug/fillcolor", z.answers
m.OLD, m.NEW = [m.OLD[i] for i in pick], [names[i] for i in pick]
if __name__ == "__main__":
    m.train()
