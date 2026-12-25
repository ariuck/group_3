"""고친 kimchi_v11 라벨로 갈변 전담 모델을 이어 학습한다. Train 사진만 쓴다 (Val 은 고르기용, Test · Bridge 는 넣지 않는다).

    .venv/bin/python scripts/106_train_relabel_v11.py build | train [0~5 ...] | score
    (2차는 뒤에 --round2: 새 모델이 찾은 Train 자리까지 넣은 라벨로 exp361~366 을 이어 학습 → exp367~372)
라벨: 갈변(10px 미만 포함)만 정답. 애매한 곳은 라벨 없이 둔다 (scripts/90 의 keep 이 Val 에서 나았던 방식).
조각: 갈변마다 두 조각 이상에 들어가게 + '아님'으로 판정한 자리(글자 · 돌 · 가지 · 틈)와 나뭇가지 · 벌레 둘레 + 사진마다 무작위 1개.
시작: clean 6개(exp333 · 335~339), 8 epoch, lr0 0.0003.
고르는 규칙 (결과를 보기 전에 정함, 2026-12-25): 새 Val(고친 라벨) 갈변 mAP50-95 가 가장 높은 조합 하나. Test 점수로 고르지 않는다.
"""
import importlib.util
import os
import pickle
import random
import shutil
import sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
os.chdir(ROOT)
R2 = "--round2" in sys.argv
argv, sys.argv = [a for a in sys.argv if a != "--round2"], sys.argv[:1]
s = importlib.util.spec_from_file_location("m101", ROOT / "scripts/101_score_faint_v11.py")
t = importlib.util.module_from_spec(s)
s.loader.exec_module(t)
sys.argv = argv
import cv2  # noqa: E402
import numpy as np  # noqa: E402
import yaml  # noqa: E402

OUT, W, H, T = ROOT / f"data/yolo_v10_aug/relabel1{1 + R2}", 4848, 2704, 1408
NEW = [f"exp{361 + i}_v11_relabel_from{n[3:6]}_{n.split('_')[-1]}" for i, n in enumerate(t.CLEAN)]
FIRST, START = NEW, t.CLEAN
if R2:
    START, NEW = NEW, [f"exp{367 + i}_v11_relabel2_from{361 + i}_{n.split('_')[-1]}" for i, n in enumerate(t.CLEAN)]


def cut(a):
    f, stem, wins, boxes, out = a
    r = t.load("b57", "57_label_rule_test_v10.py")
    im = cv2.imread(f)
    for k, w in enumerate(wins):
        cv2.imwrite(str(out / "images" / f"{stem}_t{k}.jpg"), im[w[1]:w[3], w[0]:w[2]], [cv2.IMWRITE_JPEG_QUALITY, 95])
        (out / "labels" / f"{stem}_t{k}.txt").write_text("\n".join(r.t31.tile_labels(boxes, w, W, H)) + "\n", encoding="utf-8")
    return len(wins)


def build():
    if (OUT / "done.txt").is_file():
        return
    r = t.load("b57", "57_label_rule_test_v10.py")
    shutil.rmtree(OUT, ignore_errors=True)
    (OUT / "images").mkdir(parents=True), (OUT / "labels").mkdir()
    pos, neg, rng = {}, {}, random.Random(106)
    for q in t.rows("manifests/kimchi_v11/browning_labels.csv"):
        if q["split"] == "train" and q["label"] in ("갈변", "10px 미만"):
            pos.setdefault(q["stem"], []).append(t.xy(q))
    for f in ("unlabelled_v11.csv", "on_object_v11.csv") + (("train_round2_v11.csv",) if R2 else ()):
        for q in t.rows(f"reports/06_browning/{f}"):
            if q["split"] == "train" and q["answer"] == "아님":
                neg.setdefault(q["stem"], []).append(t.xy(q))
    jobs, n5 = [], 0
    for f in sorted((ROOT / "data/yolo_v10/images/train").glob("*.jpg")):
        gt = [b for b in r.t31.load_gt(ROOT / f"data/yolo_v10/labels/train/{f.stem}.txt") if b[0] != 5]
        yes = [(5, a / W, b / H, c / W, d / H) for a, b, c, d in pos.get(f.stem, [])]
        x0, y0 = rng.randint(0, W - T), rng.randint(0, H - T)
        wins = [(x0, y0, x0 + T, y0 + T)]
        inside = lambda b, w: w[0] <= b[1] * W and b[3] * W <= w[2] and w[1] <= b[2] * H and b[4] * H <= w[3]  # noqa: E731
        for b in yes:
            while sum(inside(b, w) for w in wins) < 2 and max((b[3] - b[1]) * W, (b[4] - b[2]) * H) < 900:
                wins.append(r.near(rng, b))
        hard = [(0, a / W, b / H, c / W, d / H) for a, b, c, d in neg.get(f.stem, [])]
        hard += [b for b in gt if b[0] in (2, 3) and max((b[3] - b[1]) * W, (b[4] - b[2]) * H) < 300]
        for b in hard:
            if not any(inside(b, w) for w in wins):
                wins.append(r.near(rng, b))
        jobs.append((str(f), f.stem, wins, gt + yes, OUT))      # 저장 위치를 넘긴다 (작업 프로세스는 --round2 를 모른다)
        n5 += len(yes)
    with ProcessPoolExecutor(5) as ex:
        n = sum(ex.map(cut, jobs, chunksize=8))
    names = yaml.safe_load((ROOT / "data/yolo_v10_aug/clean_keep/data.yaml").read_text(encoding="utf-8"))["names"]
    (OUT / "data.yaml").write_text(yaml.safe_dump({"path": str(OUT), "train": "images", "val": str(ROOT / "data/yolo_v11/images/val"), "names": names}, sort_keys=False), encoding="utf-8")
    known = {p.stem for p in (ROOT / "data/yolo_v10/images/train").glob("*.jpg")}
    assert all("_".join(p.stem.split("_")[:-1]) in known for p in (OUT / "images").glob("*.jpg"))
    brown = sum(x.startswith("5 ") for p in (OUT / "labels").glob("*.txt") for x in p.read_text().splitlines())
    assert brown and len(list((OUT / "images").glob("*.jpg"))) == n
    msg = f"조각 {n} · Train 갈변 {n5}곳 · 조각 속 갈변 {brown} · 헷갈리는 자리 {sum(map(len, neg.values()))} · Train 밖 조각 0"
    (OUT / "done.txt").write_text(msg + "\n", encoding="utf-8")
    print(msg, flush=True)


def train(pick):
    build()
    t31 = t.load("b57", "57_label_rule_test_v10.py").t31
    for i in pick:
        n, weight = NEW[i], t31.registry.weight_path(NEW[i])
        if weight.exists():
            continue
        cond = {**t31.t22.v5.tb.BASELINE, **t31.t22.v5._B, "model_name": str(t31.registry.find_weight(START[i])), "imgsz": T, "batch": 4, "epochs": 8,
                "lr0": 0.0003, "warmup_epochs": 0, "seed": int(n.split("seed")[-1])}
        res = t31.train_detector(data_yaml=str(OUT / "data.yaml"), project=str(ROOT / "runs"), name=n, **cond)
        t31.copy_weight(res["last"], weight)
        print(f"{n} {res['seconds'] // 60}분", flush=True)


def score():
    done = [n for n in NEW if list((ROOT / "models").rglob(f"{n}*.pt"))]
    t.NEED += [n for n in done if n not in t.NEED]
    G, A = {}, {}
    for q in t.rows("manifests/kimchi_v11/browning_labels.csv"):
        (G if q["label"] in ("갈변", "10px 미만") else A).setdefault(q["stem"], []).append(t.xy(q))
    sets, res = {**t.SETS, "relabel": FIRST, "clean + relabel": t.CLEAN + FIRST, "채움 + clean + relabel": t.m68.NEW + t.CLEAN + FIRST}, {}
    if R2:
        sets |= {"relabel 2차": done, "relabel + 2차": FIRST + done}
    for sp in ("val", "test"):
        st, P = t.predict(sp)
        g, a = [t.arr(G.get(k, [])) for k in st], [t.arr(A.get(k, [])) for k in st]
        for name, ms in sets.items():
            Q = []
            for (x, c), gg, aa in zip(t.b.fuse([P[m] for m in ms], .7), g, a):
                v = t.iou(x, gg).max(1) if len(gg) and len(x) else np.zeros(len(x))
                d = (t.iou(x, aa).max(1) > .1) & (v < .5) if len(aa) and len(x) else np.zeros(len(x), bool)
                Q.append((x[~d], c[~d]))
            e = t.b.ap(t.b.hits(Q, g), Q, g)
            res.setdefault(name, []).extend([round(float(e[0]), 4), round(float(e[1]), 4)])
    best = max((n for n in sets if "relabel" in n or n in t.CAND), key=lambda n: res[n][0])
    print("조합 | Val mAP50-95 · mAP50 | Test mAP50-95 · mAP50 (고친 kimchi_v11 라벨, 참고 점수)")
    for n, v in res.items():
        print(n, len(sets[n]), "개 |", *v[:2], "|", *v[2:], "← Val 로 고름" if n == best else "")
    pickle.dump(res, open(t.b.CACHE / f"relabel1{1 + R2}_score.pkl", "wb"))


if __name__ == "__main__":
    {"build": build, "score": score}.get(argv[1], lambda: train([int(a) for a in argv[2:]] or list(range(6))))()
