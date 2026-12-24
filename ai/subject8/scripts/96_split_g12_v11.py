"""G12 를 촬영 순서로 잘라 앞부분을 갈변 학습에 넣고, 뒷부분 20장으로 채점한다. Bridge 는 읽지 않는다. GPU 전용.

    .venv/bin/python scripts/96_split_g12_v11.py build | train [시작 모델 번호 0~5 ...] | score
G09 는 나누지 않는다: 자를 곳 앞뒤에 똑같은 갈변 잎 조각이 계속 나온다. G12 는 이웃 배치(g)만 비우면 반복이 거의 없다.
  학습 = G12-a ~ f (시험 사진과 배추가 겹치는 사진은 뺌) · 비움 = G12-g · 시험 = G12-h ~ k 20장
exp340 ~ 345 는 exp333 · 335 ~ 339(scripts/90 keep)와 시작 모델 · 라벨 · 학습 조건이 같고 G12 앞부분 조각만 더 배운다.
판정 (점수를 보기 전에 정함, 2026-12-24): 시험 20장, 5명 판정 라벨, 갈변 mAP50-95. 한 번만 채점한다.
  주 비교: ens_v10_3 의 12개 + 새 6개  vs  12개 + 어제 6개(대조군). 0.02 이상 높고, 사진을 다시 뽑은 95% 구간이 0 보다 크면 효과 있음.
  확장 Val 갈변이 대조군보다 0.02 넘게 떨어지면 채택하지 않는다.
시험 20장은 학습에 넣은 사진과 같은 날 이어 찍은 것이다. '처음 보는 촬영'의 점수가 아니라 '같은 촬영 환경의 다른 사진' 점수로만 적는다.
"""
import csv
import importlib.util
import os
import pickle
import random
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
os.chdir(ROOT)
os.environ["KIMCHI_DATA"] = "v10"
import cv2  # noqa: E402
import numpy as np  # noqa: E402
import yaml  # noqa: E402

W, H, T = 4848, 2704, 1408
DRAFT, KEEP, OUT = ROOT / "manifests/kimchi_v11_draft", ROOT / "data/yolo_v10_aug/clean_keep", ROOT / "data/yolo_v10_aug/g12front"
PHOTO, LABEL, REPORT = ROOT / "data/yolo_v10/images/test", ROOT / "data/yolo_v10/labels/test", ROOT / "reports/06_browning/split_g12_v11.csv"
TRAIN, TEST = tuple(f"G12-{c}" for c in "abcdef"), tuple(f"G12-{c}" for c in "hijk")
# 배추 색 부분의 특징점이 시험 사진과 6곳 이상 맞는 학습 쪽 사진 11장 (다른 날 찍은 G09 와는 최대 5곳). 학습에서 뺀다
OVERLAP = set("""250424_132300685668 250424_132417140373 250424_133043450183 250424_133117662886 250424_133202379766 250424_133236037318
             250424_133425417139 250424_133601135830 250424_133629807292 250424_133656915044 250424_134151883902""".split())


def load(n, f):
    s = importlib.util.spec_from_file_location(n, ROOT / "scripts" / f)
    m = importlib.util.module_from_spec(s)
    s.loader.exec_module(m)
    return m


m = load("m68", "68_fill_browning_labels_v10.py")
NEW = [f"exp{340 + i}_v10_g12front_from{o[3:6]}_{o.split('_')[-1]}" for i, o in enumerate(m.OLD)]
CTRL = [f"exp{n}_v10_cleankeep_from{o[3:6]}_{o.split('_')[-1]}" for n, o in zip((333, 335, 336, 337, 338, 339), m.OLD)]


def rows(p):
    return list(csv.DictReader(open(p, encoding="utf-8-sig")))


def part(batches):
    return sorted(Path(r["image"]).stem for r in rows(ROOT / "manifests/kimchi_v5_draft/batches.csv") if r["batch"] in batches)


def brown(stem, kind="갈변"):
    return [tuple(float(r[k]) for k in ("x1", "y1", "x2", "y2")) for r in ROWS if r["stem"] == stem and r["kind"] == kind]


ROWS = rows(DRAFT / "browning_labels.csv")


def build():
    if (OUT / "done.txt").is_file():
        return
    r = load("b57", "57_label_rule_test_v10.py")
    (OUT / "images").mkdir(parents=True), (OUT / "labels").mkdir()
    for d in ("images", "labels"):
        for p in (KEEP / d).iterdir():
            os.link(p, OUT / d / p.name)
    old, rng, n, b5 = len(list((OUT / "images").iterdir())), random.Random(11), 0, 0
    front = [s for s in part(TRAIN) if s not in OVERLAP]
    assert not set(front) & set(part(TEST)) and not [p for s in part(TEST) for p in (KEEP / "images").glob(f"{s}*")]
    for s in front:
        img, yes = cv2.imread(str(PHOTO / f"{s}.jpg")), [(5, a / W, b / H, c / W, d / H) for a, b, c, d in brown(s)]
        boxes = [b for b in r.t31.load_gt(LABEL / f"{s}.txt") if b[0] != 5] + yes
        x0, y0 = rng.randint(0, W - T), rng.randint(0, H - T)
        for k, w in enumerate([(x0, y0, x0 + T, y0 + T)] + [r.near(rng, b) for b in yes for _ in range(2)]):
            lines = r.t31.tile_labels(boxes, w, W, H)
            cv2.imwrite(str(OUT / "images" / f"{s}_g{k}.jpg"), img[w[1]:w[3], w[0]:w[2]], [cv2.IMWRITE_JPEG_QUALITY, 95])
            (OUT / "labels" / f"{s}_g{k}.txt").write_text("\n".join(lines) + "\n", encoding="utf-8")
            n, b5 = n + 1, b5 + sum(t.startswith("5 ") for t in lines)
    cfg = yaml.safe_load((KEEP / "data.yaml").read_text(encoding="utf-8"))
    cfg["path"] = str(OUT)
    (OUT / "data.yaml").write_text(yaml.safe_dump(cfg, allow_unicode=True, sort_keys=False), encoding="utf-8")
    msg = f"어제 조각 {old} + G12 앞부분 {len(front)}장에서 {n}조각 (갈변 {sum(len(brown(s)) for s in front)}곳, 조각 안 {b5}개) · 시험 {len(part(TEST))}장 갈변 {sum(len(brown(s)) for s in part(TEST))}곳"
    (OUT / "done.txt").write_text(msg + "\n", encoding="utf-8")
    print(msg, flush=True)


def train(pick):
    build()
    m.OUT = OUT
    m.OLD, m.NEW = [m.OLD[i] for i in pick], [NEW[i] for i in pick]
    m.train()


def score():
    if REPORT.exists():
        sys.exit(f"이미 채점했습니다: {REPORT}")
    import torch
    from torchvision.ops import box_iou
    from ultralytics.nn.tasks import load_checkpoint
    b, stems = load("b56", "56_browning_search_v10.py"), part(TEST)
    ims, P = [cv2.imread(str(PHOTO / f"{s}.jpg")) for s in stems], {}
    for n in m.OLD + m.NEW + CTRL + NEW:
        net = load_checkpoint(str(b.ROOT / m.load("b57r", "57_label_rule_test_v10.py").t31.registry.find_weight(n)), device="cpu")[0].float().fuse(verbose=False).eval().cuda()
        P[n] = [b.look(net, im, "t1408", ["none"])["none"] for im in ims]
    pickle.dump((stems, P), open(b.CACHE / "split_g12_v11.pkl", "wb"))
    arr = lambda v: np.array(v, np.float32).reshape(-1, 4)  # noqa: E731
    iou = lambda x, y: box_iou(torch.tensor(x), torch.tensor(y)).numpy()  # noqa: E731
    G, A = [arr(brown(s)) for s in stems], [arr(brown(s, "애매")) for s in stems]

    def fused(names):
        Q = []
        for (x, c), g, a in zip(b.fuse([P[n] for n in names], .7), G, A):
            d = (iou(x, a).max(1) > .1) & ((iou(x, g).max(1) if len(g) else np.zeros(len(x))) < .5) if len(a) and len(x) else np.zeros(len(x), bool)
            Q.append((x[~d], c[~d]))
        return Q, b.hits(Q, G)
    sets = {"ens_v10_2 갈변 6개 (공식)": m.OLD, "ens_v10_3 갈변 12개": m.OLD + m.NEW, "12개 + 어제 6개 (대조군)": m.OLD + m.NEW + CTRL, "12개 + 새 6개 (주 비교)": m.OLD + m.NEW + NEW,
            "어제 6개만": CTRL, "새 6개만": NEW}
    F, out = {k: fused(v) for k, v in sets.items()}, []
    for k, (Q, h) in F.items():
        a = b.ap(h, Q, G)
        on = [c >= .35 for _, c in Q]
        g = b.hits([(x[o], c[o]) for (x, c), o in zip(Q, on)], G)
        tp = sum(int(z[:, 0].sum()) for z in g)
        out.append({"조합": k, "갈변 mAP50-95": round(a[0], 4), "갈변 mAP50": round(a[1], 4), "찾음": f"{tp}/{sum(map(len, G))}", "틀린 표시": sum(int(o.sum()) for o in on) - tp})
        print(out[-1], flush=True)
    rng = np.random.default_rng(0)
    for x, y in (("12개 + 새 6개 (주 비교)", "12개 + 어제 6개 (대조군)"), ("새 6개만", "어제 6개만")):
        d = [b.ap(F[x][1], F[x][0], G, i)[0] - b.ap(F[y][1], F[y][0], G, i)[0] for i in (rng.integers(len(stems), size=len(stems)) for _ in range(1000))]
        print(f"{x} − {y}: 사진을 다시 뽑은 95% 구간 {np.percentile(d, 2.5):+.4f} ~ {np.percentile(d, 97.5):+.4f}")
    with open(REPORT, "w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, out[0])
        w.writeheader(), w.writerows(out)


if __name__ == "__main__":
    {"build": build, "train": lambda: train([int(a) for a in sys.argv[2:]] or list(range(6))), "score": score}[sys.argv[1]]()
