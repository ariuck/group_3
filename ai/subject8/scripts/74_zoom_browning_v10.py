"""갈변을 2배로 확대한 조각으로 학습하면 더 찾는지 비교한다. GPU 전용. Test 는 읽지 않는다.

    .venv/bin/python scripts/74_zoom_browning_v10.py build | train [zoom zoomsyn control] | eval [base = 기존 모델만]
이유: 채운 갈변의 절반이 긴 변 20px 안팎이다. 지금까지는 추론할 때만 조각을 키웠고, 키운 조각으로 학습한 적은 없다.
라벨: v10 + 채운 갈변(scripts/68) + 모델 없이 색으로 찾은 갈변(scripts/75~78). 추가분은 Claude 판정, 사람 확인 전.
세 모델 모두 exp269 에서 시작, 같은 학습 횟수(약 12 epoch) · lr0 0.0005 · seed 42.
  exp315 대조군: 같은 갈변 둘레를 1408 조각 그대로
  exp316 확대:   704 조각을 1408 로 확대
  exp317 확대 + 합성: exp316 의 조각 + 새 라벨의 작은 갈변까지 재료로 쓴 새 합성 조각
확대 모델은 긴 변 200px 미만 갈변만 맡고, 큰 갈변은 지금 모델 것을 쓴다.
채택 기준 (2026-12-23, 새 모델의 점수를 하나도 보기 전에 정함). 모두 만족할 때만 후보로 둔다:
  ① 확장 Val(v10 + 채운 갈변 + 색으로 찾은 갈변)의 갈변 mAP50-95 가 ens_v10_3 보다 0.02 이상 높다
  ② 원래 v10 Val 전체 mAP50-95 가 공식 모델(0.8767) 보다 0.005 넘게 낮지 않다
처음에는 색으로 찾은 라벨 없이 시작했다가, 학습 라벨에서 갈변 360곳이 빠진 것을 확인하고 점수를 보기 전에 멈추고 다시 시작했다.
"""
import csv
import importlib.util
import os
import pickle
import random
import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
os.chdir(ROOT)
os.environ["KIMCHI_DATA"] = "v10"
import cv2  # noqa: E402
import numpy as np  # noqa: E402
import yaml  # noqa: E402


def load(n, f):
    s = importlib.util.spec_from_file_location(n, ROOT / "scripts" / f)
    m = importlib.util.module_from_spec(s)
    s.loader.exec_module(m)
    return m


m68 = load("m68", "68_fill_browning_labels_v10.py")
W, H, Z, NET, SMALL = 4848, 2704, 704, 1408, 200
Y, AUG = ROOT / "data/yolo_v10", ROOT / "data/yolo_v10_aug"
START = "exp269_v8_cp2ep80_megasynth_seed42"
RUNS = {"control": "exp315_v10_color1408_seed42", "zoom": "exp316_v10_zoom704_seed42", "zoomsyn": "exp317_v10_zoom704_newsynth_seed42"}
SYN_PHOTOS, SYN_PER, SYN_TILES, EPOCHS = 200, 8, 1500, 12
DATA = {a: AUG / f"zoom2_{a}" for a in RUNS}
LAB = AUG / "zoom2_labels"                      # 전체 사진 라벨 (v10 + 추가 갈변)
_S = {}


def answers(split, kind="갈변", which=("fill", "color")):
    out = {k: list(v) for k, v in m68.answers(split, kind).items()} if "fill" in which else {}
    if "color" in which:
        for r in csv.DictReader(open(ROOT / "reports/06_browning/color_review_v10_answers.csv", encoding="utf-8-sig")):
            if r["source"] == "new" and r["split"] == split and r["answer"] == kind:
                x1, y1, x2, y2 = (float(r[k]) for k in ("x1", "y1", "x2", "y2"))
                out.setdefault(r["stem"], []).append([x1 - 2, y1 - 2, x2 + 1, y2 + 1])   # 사람 박스가 색 덩어리보다 넓은 만큼 (Train 275곳 중앙값)
    return out


def small(b):
    return b[0] == 5 and max((b[3] - b[1]) * W, (b[4] - b[2]) * H) < SMALL


def save(arm, stem, img, boxes, center, seed):
    """center 둘레를 잘라 저장. 대조군은 1408 그대로, 나머지는 704 를 2배로. 자리 난수(seed)는 같다. 반환 갈변 수"""
    rng, t = random.Random(seed), NET if arm == "control" else Z
    x0, y0 = (int(min(max(0, c - rng.uniform(.15, .85) * t), n - t)) for c, n in zip(center, (W, H)))
    tile = img[y0:y0 + t, x0:x0 + t]
    if t != NET:
        tile = cv2.resize(tile, (NET, NET), interpolation=cv2.INTER_CUBIC)
    lines = _S["tile_labels"](boxes, (x0, y0, x0 + t, y0 + t), W, H)
    cv2.imwrite(str(DATA[arm] / "images" / f"{stem}.jpg"), tile, [cv2.IMWRITE_JPEG_QUALITY, 95])
    (DATA[arm] / "labels" / f"{stem}.txt").write_text("\n".join(lines) + "\n", encoding="utf-8")
    return sum(x.startswith("5 ") for x in lines)


def _init():
    from src.inference import load_gt
    from src.tiling import tile_labels
    cv2.setNumThreads(1)
    _S.update(load_gt=load_gt, tile_labels=tile_labels)


def _real(s):
    img, boxes, rng = cv2.imread(str(Y / "images/train" / f"{s}.jpg")), _S["load_gt"](LAB / f"labels/train/{s}.txt"), random.Random(s)
    at = [((b[1] + b[3]) / 2 * W, (b[2] + b[4]) / 2 * H) for b in boxes if small(b) for _ in range(3)] + [(rng.uniform(0, W), rng.uniform(0, H))]
    n = {a: [0, 0] for a in RUNS}
    for k, c in enumerate(at):
        for a in ("zoom", "control"):
            n[a][0] += 1
            n[a][1] += save(a, f"{s}_z{k}", img, boxes, c, f"{s}-{k}")
        i = DATA["zoom"] / "images" / f"{s}_z{k}.jpg"
        os.link(i, DATA["zoomsyn"] / "images" / i.name)
        shutil.copy(DATA["zoom"] / "labels" / f"{s}_z{k}.txt", DATA["zoomsyn"] / "labels")
    n["zoomsyn"] = list(n["zoom"])
    return n


def _syn(job):
    p, ks = job
    img, boxes = cv2.imread(str(p)), _S["load_gt"](LAB / "syn/labels" / f"{p.stem}.txt")
    new = boxes[-SYN_PER:]
    return len(ks), sum(save("zoomsyn", f"{p.stem}_s{k}", img, boxes, ((new[k][1] + new[k][3]) / 2 * W, (new[k][2] + new[k][4]) / 2 * H), f"{p.stem}-{k}") for k in ks)


def build():
    if (DATA["zoomsyn"] / "done.txt").is_file():
        return
    from multiprocessing import get_context
    from src import synth_v6
    t31 = load("b57", "57_label_rule_test_v10.py").t31
    for d in (*DATA.values(), LAB):
        shutil.rmtree(d, ignore_errors=True)
    for d in (*DATA.values(), LAB / "syn"):
        (d / "images").mkdir(parents=True), (d / "labels").mkdir()
    (LAB / "labels/train").mkdir(parents=True)
    (LAB / "images").symlink_to(Y / "images")
    # 지운 반점이 있던 사진은 앞 실험과 같이 뺀다
    cand, skip = answers("train"), set(t31.removed_speck_stems(Y / "labels/train", t31.t22.v5.S7_FINAL_LABELS))
    stems = [p.stem for p in sorted((Y / "images/train").glob("*.jpg")) if p.stem not in skip]
    for s in stems:
        old = (Y / "labels/train" / f"{s}.txt").read_text(encoding="utf-8").strip()
        add = [f"5 {(a + c) / 2 / W:.6f} {(b + d) / 2 / H:.6f} {(c - a) / W:.6f} {(d - b) / H:.6f}" for a, b, c, d in cand.get(s, [])]
        (LAB / "labels/train" / f"{s}.txt").write_text("\n".join(([old] if old else []) + add) + "\n", encoding="utf-8")
    srcs = synth_v6.spot_sources(LAB, 60)
    rng, bare = random.Random(0), t31.t22.no_cabbage_stems()
    picks = rng.sample([s for s in stems if s not in bare], SYN_PHOTOS)
    pasted = synth_v6.paste_spots_parallel([(LAB / "labels/train" / f"{s}.txt", "") for s in picks], srcs, 0, 6, yolo_dir=LAB,
                                           out_img=LAB / "syn/images", out_lbl=LAB / "syn/labels", per_image=SYN_PER, size_px=(14, 40))
    if pasted != SYN_PHOTOS * SYN_PER:
        sys.exit(f"붙인 수가 다릅니다: {pasted}")    # 사진마다 마지막 SYN_PER 줄이 새 갈변이라는 전제
    jobs = {}
    for p, k in rng.sample([(p, k) for p in sorted((LAB / "syn/images").glob("*.jpg")) for k in range(SYN_PER)], SYN_TILES):
        jobs.setdefault(p, []).append(k)
    with get_context("spawn").Pool(8, initializer=_init) as pool:
        real, syn = pool.map(_real, stems, chunksize=4), pool.map(_syn, jobs.items(), chunksize=4)
    for a in RUNS:
        n, m = (sum(r[a][i] for r in real) for i in (0, 1))
        if a == "zoomsyn":
            n, m = n + sum(x for x, _ in syn), m + sum(y for _, y in syn)
        cfg = yaml.safe_load((AUG / "fill/data.yaml").read_text(encoding="utf-8"))
        cfg["path"] = str(DATA[a])
        (DATA[a] / "data.yaml").write_text(yaml.safe_dump(cfg, allow_unicode=True, sort_keys=False), encoding="utf-8")
        (DATA[a] / "done.txt").write_text(f"조각 {n} · 갈변 {m} · 합성 재료 {len(srcs)}\n", encoding="utf-8")
        print(a, (DATA[a] / "done.txt").read_text().strip(), flush=True)
    print("뺀 사진", len(skip), "· 사진", len(stems), "· 추가 갈변", sum(len(cand.get(s, [])) for s in stems))


def train(arms=()):
    build()
    t31 = load("b57", "57_label_rule_test_v10.py").t31
    size = {a: len(list((d / "images").glob("*.jpg"))) for a, d in DATA.items()}
    for a in arms or ("zoom", "zoomsyn", "control"):
        n, weight = RUNS[a], t31.registry.weight_path(RUNS[a])
        if weight.exists():
            continue
        epochs = max(6, round(EPOCHS * size["zoom"] / size[a]))      # 조각 수가 달라도 학습 횟수는 같게
        cond = {**t31.t22.v5.tb.BASELINE, **t31.t22.v5._B, "model_name": str(t31.registry.find_weight(START)), "imgsz": NET, "batch": 4,
                "epochs": epochs, "lr0": 0.0005, "warmup_epochs": 0, "seed": 42, "close_mosaic": 4}
        res = t31.train_detector(data_yaml=str(DATA[a] / "data.yaml"), project=str(ROOT / "runs"), name=n, **cond)
        t31.copy_weight(res["last"], weight)
        print(f"{n} 조각 {size[a]} · {epochs} epoch · {res['seconds'] // 60}분", flush=True)


def evaluate(base_only=False):
    import torch
    from torchvision.ops import box_iou
    b = load("b56", "56_browning_search_v10.py")
    b.VIEWS["t704z"] = (Z, 0)
    plain = b.windows
    b.windows = lambda w, h, t, s: plain(w, h, t, s) if t != Z else [(int(x), int(y)) for y in np.linspace(0, h - Z, 5).round() for x in np.linspace(0, w - Z, 8).round()]
    zoom = [RUNS["zoom"], RUNS["zoomsyn"]]
    if not base_only:
        b.cache("t1408", [RUNS["control"]], ["none"])
        b.cache("t704z", [START] + zoom, ["none"])    # START 를 그대로 확대해 본 것 = 학습 없이 확대만 한 경우
    get = lambda n, v="t1408": pickle.load(open(b.CACHE / f"{n}__{v}_none.pkl", "rb"))  # noqa: E731
    side = lambda x: (x[:, 2:] - x[:, :2]).max(1) if len(x) else np.zeros(0)  # noqa: E731

    def pick(P, keep):
        return [(x[k], s[k]) for x, s in P for k in [keep(side(x))]]

    def join(A, B):
        return [(np.concatenate([x, y]), np.concatenate([s, t])) for (x, s), (y, t) in zip(A, B)]

    old, fill = [get(n) for n in m68.OLD], [get(n) for n in m68.NEW]
    O6, V3 = b.fuse(old, .7), b.fuse(old + fill, .7)
    is_small, is_big = (lambda z: z < SMALL), (lambda z: z >= SMALL)
    big = pick(V3, is_big)
    sets = {"공식 6개": O6, "ens_v10_3 12개": V3, "exp306 (채움, 10 epoch)": get(m68.NEW[0])}
    if base_only:
        zoom = []
    else:
        sets["exp315 대조군"] = get(RUNS["control"])
        zs = {n: get(n, "t704z") for n in [START] + zoom}
        sets["exp269 추론만 확대"] = join(pick(zs[START], is_small), big)
    for n in zoom:
        sets[n[:6] + " 단독"] = join(pick(zs[n], is_small), big)
    groups = {"exp316": zoom[:1], "exp317": zoom[1:], "exp316+317": zoom} if zoom else {}
    for g, ns in groups.items():
        sets["ens_v10_3 + " + g] = join(b.fuse([pick(S, is_small) for S in old + fill + [zs[n] for n in ns]], .7), big)
        sets["공식 6개 + " + g] = join(b.fuse([pick(S, is_small) for S in old + [zs[n] for n in ns]], .7), pick(O6, is_big))
    stems = [p.stem for p in sorted((b.VAL / "images/val").glob("*.jpg"))]
    G = [gb[gl == 5].astype(np.float32) for gb, gl in pickle.load(open(b.CACHE / "gt_all.pkl", "rb"))]
    add, amb, only = answers("val"), answers("val", "애매"), answers("val", which=("color",))
    arr = lambda d, s: np.array(d.get(s, []), np.float32).reshape(-1, 4)  # noqa: E731
    G2 = [np.concatenate([g, arr(add, s)]) for g, s in zip(G, stems)]
    iou = lambda x, y: box_iou(torch.tensor(np.asarray(x, np.float32)), torch.tensor(y)).numpy()  # noqa: E731
    rows = []
    for name, P in sets.items():
        row = {"조합": name}
        for tag, g, ig in (("원래 Val", G, None), ("확장 Val", G2, amb)):
            Q = P
            if ig:
                Q = []
                for (x, s), gg, st in zip(P, g, stems):
                    a = arr(ig, st)
                    d = (iou(x, a).max(1) > .1) & ((iou(x, gg).max(1) if len(gg) else np.zeros(len(x))) < .5) if len(a) and len(x) else np.zeros(len(x), bool)
                    Q.append((x[~d], s[~d]))
            Q = [(x[o], s[o]) for x, s in Q for o in [np.argsort(-s)]]
            v = b.ap(b.hits(Q, g), Q, g)
            tp = sum(int((iou(gg, x[s >= .35]).max(1) >= .5).sum()) for (x, s), gg in zip(Q, g) if len(gg) and (s >= .35).any())
            row.update({f"{tag} mAP50-95": round(v[0], 4), f"{tag} mAP50": round(v[1], 4), f"{tag} 찾음": f"{tp}/{sum(map(len, g))}",
                        f"{tag} 틀린 표시": sum(int((s >= .35).sum()) for _, s in Q) - tp})
        hit = sum(int((iou(arr(only, st), x[s >= .35]).max(1) >= .5).sum()) for (x, s), st in zip(P, stems) if st in only and (s >= .35).any())
        row["색으로만 찾은 갈변 중 찾음"] = f"{hit}/{sum(map(len, only.values()))}"
        row["원래 Val 전체"] = round((m68.OTHERS + row["원래 Val mAP50-95"]) / 6, 4)
        base = row if name.startswith("ens_v10_3 12") else next((r for r in rows if r["조합"].startswith("ens_v10_3 12")), None)
        row["기준 통과"] = "예" if base and row["확장 Val mAP50-95"] >= base["확장 Val mAP50-95"] + .02 and row["원래 Val 전체"] >= .8717 else ""
        rows.append(row)
        print(" | ".join(f"{k} {v}" for k, v in row.items()), flush=True)
    if base_only:
        return
    with open(ROOT / "reports/06_browning/zoom_v10.csv", "w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, rows[0])
        w.writeheader(), w.writerows(rows)


if __name__ == "__main__":
    {"build": build, "train": lambda: train(sys.argv[2:]), "eval": lambda: evaluate(sys.argv[2:] == ["base"])}[sys.argv[1]]()
