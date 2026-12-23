"""마지막 갈변 전담 학습: Train 에서 빠진 갈변을 마저 채우고(scripts/88), 애매한 곳은 조각 사진에서 지운다. Test 는 읽지 않는다.

    .venv/bin/python scripts/90_clean_labels_v10.py build | train <keep|erase> [시작 모델 번호 0~5 ...]
지금까지 애매한 곳은 라벨이 없어 '갈변 아님'으로 배웠다. erase 는 둘레 색으로 메워 배우지 않게 하고, keep 은 그대로 둔다(비교용).
두 갈래는 조각 자리 · 라벨이 같다. 학습 조건은 scripts/81 과 같다 (10 epoch, lr0 0.0002).
판정 (점수를 보기 전에 정함, 2026-12-23): 시작 모델 0 으로 두 갈래를 학습해 확장 Val 갈변 mAP50-95 가 높은 갈래로 나머지 5개를 학습한다.
  ens_v10_3 의 12개에 그 6개를 같은 몫으로 더한 조합 하나만 기준(확장 Val 갈변 0.5391 이상 · 원래 Val 전체 0.8717 이상)으로 판정한다.
"""
import csv
import importlib.util
import os
import shutil
import sys
from pathlib import Path

import cv2
import numpy as np

ROOT = Path(__file__).resolve().parents[1]
os.environ["KIMCHI_DATA"] = "v10"
sys.path.insert(0, str(ROOT))
os.chdir(ROOT)
AUG = ROOT / "data/yolo_v10_aug"
NO = {"keep": 333, "erase": 334}


def load(n, f):
    s = importlib.util.spec_from_file_location(n, ROOT / "scripts" / f)
    m = importlib.util.module_from_spec(s)
    s.loader.exec_module(m)
    return m


argv, sys.argv = sys.argv, ["81", "refined"]
m81 = load("m81", "81_fill_color_v10.py")
sys.argv = argv
m, z = m81.m, m81.z
OLD6 = list(load("m68c", "68_fill_browning_labels_v10.py").OLD)


def marks(kind):
    out = {}
    for r in csv.DictReader(open(ROOT / "reports/06_browning/train_marks_v10_answers.csv", encoding="utf-8-sig")):
        if r["source"] == "mark" and r["answer"] == kind:
            out.setdefault(r["stem"], []).append([float(r[k]) for k in ("x1", "y1", "x2", "y2")])
    return out


def merge(a, b):
    return {k: list(a.get(k, [])) + list(b.get(k, [])) for k in {*a, *b}}


def hit(a, b):
    return min(a[2], b[2]) > max(a[0], b[0]) and min(a[3], b[3]) > max(a[1], b[1])


def build():
    keep, erase = AUG / "clean_keep", AUG / "clean_erase"
    if (erase / "done.txt").is_file():
        return
    from src.normal_crops import read_boxes
    yes, amb = merge(m81.answers("train"), marks("갈변")), merge(z.answers("train", "애매"), marks("애매"))
    for s in amb:        # 갈변이나 다른 라벨과 겹치면 지우지 않는다
        near = yes.get(s, []) + [b for c in "012345" for b in read_boxes(ROOT / f"data/yolo_v10/labels/train/{s}.txt", c)]
        amb[s] = [a for a in amb[s] if not any(hit(a, b) for b in near)]
    W, H = 4848, 2704
    tag = {(a / W, b / H, c / W, d / H) for v in amb.values() for a, b, c, d in v}
    m.OUT, m.answers = keep, lambda split, kind="갈변": {s: yes.get(s, []) + amb.get(s, []) for s in {*yes, *amb}}
    real = m.load

    def patched(n, f):         # 애매한 곳은 9번으로 적어 두고 아래에서 지운다
        r = real(n, f)
        old = r.t31.tile_labels
        r.t31.tile_labels = lambda boxes, *a: old([(9, *b[1:]) if tuple(b[1:]) in tag else b for b in boxes], *a)
        return r
    m.load = patched
    m.build()
    m.load = real
    shutil.rmtree(erase, ignore_errors=True)
    (erase / "images").mkdir(parents=True), (erase / "labels").mkdir()
    n = holes = brown = 0
    for lp in sorted((keep / "labels").glob("*.txt")):
        stem, k = lp.stem.rsplit("_f", 1) if "_f" in lp.stem else (lp.stem, "-1")
        ip = keep / "images" / f"{lp.stem}.jpg"
        if int(k) >= 2 * len(yes.get(stem, [])):      # 애매한 곳 둘레로만 뽑힌 조각은 쓰지 않는다
            lp.unlink(), ip.unlink()
            continue
        lines = [t for t in lp.read_text(encoding="utf-8").split("\n") if t]
        ok, bad = [t for t in lines if t[0] != "9"], [t for t in lines if t[0] == "9"]
        for d in (keep, erase):
            (d / "labels" / lp.name).write_text("\n".join(ok) + "\n", encoding="utf-8")
        dst = erase / "images" / ip.name
        if bad:
            im = cv2.imread(str(ip))
            mask = np.zeros(im.shape[:2], np.uint8)
            for t in bad:
                _, cx, cy, w, h = (float(v) * 1408 for v in t.split())
                mask[max(0, int(cy - h / 2) - 3):int(cy + h / 2) + 4, max(0, int(cx - w / 2) - 3):int(cx + w / 2) + 4] = 255
            cv2.imwrite(str(dst), cv2.inpaint(im, mask, 4, cv2.INPAINT_TELEA), [cv2.IMWRITE_JPEG_QUALITY, 95])
        else:
            os.link(ip, dst)
        n, holes, brown = n + 1, holes + len(bad), brown + sum(t[0] == "5" for t in ok)
    text = (keep / "data.yaml").read_text(encoding="utf-8")
    (erase / "data.yaml").write_text(text.replace(str(keep), str(erase)), encoding="utf-8")
    msg = f"조각 {n} · 갈변 {brown} · 지운 애매한 곳 {holes} · Train 갈변 {sum(map(len, yes.values()))} (추가분) · 애매 {sum(map(len, amb.values()))}"
    (erase / "done.txt").write_text(msg + "\n", encoding="utf-8")
    print(msg, flush=True)


def train(arm, pick):
    build()
    idx = pick or [0]
    m.OUT = AUG / f"clean_{arm}"
    base = NO[arm] if idx == [0] else 334
    m.OLD = [OLD6[i] for i in idx]
    m.NEW = [f"exp{base + i}_v10_clean{arm}_from{OLD6[i][3:6]}_{OLD6[i].split('_')[-1]}" for i in idx]
    m.train()


if __name__ == "__main__":
    build() if sys.argv[1] == "build" else train(sys.argv[2], [int(a) for a in sys.argv[3:]])
