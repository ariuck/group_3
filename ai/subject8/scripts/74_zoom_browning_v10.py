"""갈변을 2배로 확대한 조각으로 학습하면 더 찾는지 비교한다. GPU 전용. Test 는 읽지 않는다.

    .venv/bin/python scripts/74_zoom_browning_v10.py build | train | eval
이유: 채운 갈변의 절반이 긴 변 20px 안팎이다. 지금까지는 추론할 때만 조각을 키웠고, 키운 조각으로 학습한 적은 없다.
세 모델 모두 exp269 에서 시작, 같은 학습 횟수(약 12 epoch) · lr0 0.0005 · seed 42. 라벨은 v10 + 채운 갈변(scripts/68, Claude 판정).
  exp315 대조군: 1408 조각 그대로 (scripts/68 의 조각)
  exp316 확대:   704 조각을 1408 로 확대
  exp317 확대 + 합성: exp316 의 조각 + 채운 작은 갈변까지 재료로 쓴 새 합성 조각
확대 모델은 긴 변 200px 미만 갈변만 맡고, 큰 갈변은 지금 모델 것을 쓴다.
채택 기준 (결과를 보기 전에 정함, 2026-12-23). 모두 만족할 때만 후보로 둔다:
  ① 보완 Val 갈변 mAP50-95 가 ens_v10_3 (0.6321) 보다 0.02 이상 높다
  ② 원래 v10 Val 전체 mAP50-95 가 공식 모델(0.8767) 보다 0.005 넘게 낮지 않다
보완 Val 의 추가 라벨은 모델이 찾은 후보에서 나와, 모델이 아예 못 찾는 갈변은 여기에도 없다.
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
RUNS = {"control": "exp315_v10_fill1408_ep12_seed42", "zoom": "exp316_v10_zoom704_seed42", "zoomsyn": "exp317_v10_zoom704_newsynth_seed42"}
DATA = {"control": AUG / "fill", "zoom": AUG / "zoom", "zoomsyn": AUG / "zoomsyn"}
SYN_PHOTOS, SYN_PER, SYN_TILES, EPOCHS = 200, 8, 1500, 12


def crop(img, boxes, center, rng, t31):
    x0, y0 = (int(min(max(0, c - rng.uniform(.15, .85) * Z), n - Z)) for c, n in zip(center, (W, H)))
    big = cv2.resize(img[y0:y0 + Z, x0:x0 + Z], (NET, NET), interpolation=cv2.INTER_CUBIC)
    return big, t31.tile_labels(boxes, (x0, y0, x0 + Z, y0 + Z), W, H)


def small(b):
    return b[0] == 5 and max((b[3] - b[1]) * W, (b[4] - b[2]) * H) < SMALL


def build():
    if (DATA["zoomsyn"] / "done.txt").is_file():
        return
    from src import synth_v6
    t31 = load("b57", "57_label_rule_test_v10.py").t31
    lab = AUG / "zoom_labels/labels/train"          # v10 + 채운 갈변 (전체 사진 라벨)
    for d in (DATA["zoom"], DATA["zoomsyn"], AUG / "zoom_labels"):
        shutil.rmtree(d, ignore_errors=True)
    for d in (DATA["zoom"], DATA["zoomsyn"]):
        (d / "images").mkdir(parents=True), (d / "labels").mkdir()
    lab.mkdir(parents=True)
    (AUG / "zoom_labels/images").symlink_to(Y / "images")
    cand, skip = m68.answers("train"), t31.removed_speck_stems(Y / "labels/train", t31.t22.v5.S7_FINAL_LABELS)
    skip = set(skip)
    stems = [p.stem for p in sorted((Y / "images/train").glob("*.jpg")) if p.stem not in skip]
    for s in stems:
        old = (Y / "labels/train" / f"{s}.txt").read_text(encoding="utf-8").strip()
        add = [f"5 {(a + c) / 2 / W:.6f} {(b + d) / 2 / H:.6f} {(c - a) / W:.6f} {(d - b) / H:.6f}" for a, b, c, d in cand.get(s, [])]
        (lab / f"{s}.txt").write_text("\n".join(([old] if old else []) + add) + "\n", encoding="utf-8")
    rng, count = random.Random(0), {"zoom": [0, 0], "zoomsyn": [0, 0]}

    def save(stem, im, lines, arms):
        first = None
        for a in arms:
            p = DATA[a] / "images" / f"{stem}.jpg"
            os.link(first, p) if first else cv2.imwrite(str(p), im, [cv2.IMWRITE_JPEG_QUALITY, 95])
            first = first or p
            (DATA[a] / "labels" / f"{stem}.txt").write_text("\n".join(lines) + "\n", encoding="utf-8")
            count[a][0] += 1
            count[a][1] += sum(x.startswith("5 ") for x in lines)

    for s in stems:
        img, boxes = cv2.imread(str(Y / "images/train" / f"{s}.jpg")), t31.load_gt(lab / f"{s}.txt")
        spots = [((b[1] + b[3]) / 2 * W, (b[2] + b[4]) / 2 * H) for b in boxes if small(b) for _ in range(3)]
        for k, c in enumerate(spots + [(rng.uniform(0, W), rng.uniform(0, H))]):
            save(f"{s}_z{k}", *crop(img, boxes, c, rng, t31), ("zoom", "zoomsyn"))
    srcs = synth_v6.spot_sources(AUG / "zoom_labels", 60)
    tmp = AUG / "zoom_labels/syn"
    (tmp / "images").mkdir(parents=True), (tmp / "labels").mkdir()
    bare = t31.t22.no_cabbage_stems()
    picks = rng.sample([s for s in stems if s not in bare], SYN_PHOTOS)
    synth_v6.paste_spots_parallel([(lab / f"{s}.txt", "") for s in picks], srcs, 0, 4, yolo_dir=AUG / "zoom_labels", out_img=tmp / "images",
                                  out_lbl=tmp / "labels", per_image=SYN_PER, size_px=(14, 40))
    jobs = []
    for p in sorted((tmp / "images").glob("*.jpg")):
        n = len((lab / f"{p.stem.rsplit('_r5sp', 1)[0]}.txt").read_text().split("\n")) - 1
        jobs += [(p, b) for b in t31.load_gt(tmp / "labels" / f"{p.stem}.txt")[-SYN_PER:] if small(b) and n >= 0]
    jobs = sorted(rng.sample(jobs, min(SYN_TILES, len(jobs))), key=lambda j: j[0].stem)
    now = img = boxes = None
    for k, (p, b) in enumerate(jobs):
        if p != now:
            now, img, boxes = p, cv2.imread(str(p)), t31.load_gt(tmp / "labels" / f"{p.stem}.txt")
        save(f"{p.stem}_s{k}", *crop(img, boxes, ((b[1] + b[3]) / 2 * W, (b[2] + b[4]) / 2 * H), rng, t31), ("zoomsyn",))
    for a in ("zoom", "zoomsyn"):
        cfg = yaml.safe_load((AUG / "fill/data.yaml").read_text(encoding="utf-8"))
        cfg["path"] = str(DATA[a])
        (DATA[a] / "data.yaml").write_text(yaml.safe_dump(cfg, allow_unicode=True, sort_keys=False), encoding="utf-8")
        (DATA[a] / "done.txt").write_text(f"조각 {count[a][0]} · 갈변 {count[a][1]} · 합성 재료 {len(srcs)}\n", encoding="utf-8")
        print(a, (DATA[a] / "done.txt").read_text(), flush=True)


def train():
    build()
    t31 = load("b57", "57_label_rule_test_v10.py").t31
    size = {a: len(list((d / "images").glob("*.jpg"))) for a, d in DATA.items()}
    for a in ("zoom", "zoomsyn", "control"):
        n, weight = RUNS[a], t31.registry.weight_path(RUNS[a])
        if weight.exists():
            continue
        epochs = max(6, round(EPOCHS * size["zoom"] / size[a]))      # 조각 수가 달라도 학습 횟수는 같게
        cond = {**t31.t22.v5.tb.BASELINE, **t31.t22.v5._B, "model_name": str(t31.registry.find_weight(START)), "imgsz": NET, "batch": 4,
                "epochs": epochs, "lr0": 0.0005, "warmup_epochs": 0, "seed": 42, "close_mosaic": 4}
        res = t31.train_detector(data_yaml=str(DATA[a] / "data.yaml"), project=str(ROOT / "runs"), name=n, **cond)
        t31.copy_weight(res["last"], weight)
        print(f"{n} 조각 {size[a]} · {epochs} epoch · {res['seconds'] // 60}분", flush=True)


def evaluate():
    import torch
    from torchvision.ops import box_iou
    b = load("b56", "56_browning_search_v10.py")
    b.VIEWS["t704z"] = (Z, 0)
    plain = b.windows
    b.windows = lambda w, h, t, s: plain(w, h, t, s) if t != Z else [(int(x), int(y)) for y in np.linspace(0, h - Z, 5).round() for x in np.linspace(0, w - Z, 8).round()]
    zoom = [RUNS["zoom"], RUNS["zoomsyn"]]
    b.cache("t1408", [RUNS["control"]], ["none"])
    b.cache("t704z", [START] + zoom, ["none"])        # START 를 그대로 확대해 본 것 = 학습 없이 확대만 한 경우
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
    zs = {n: get(n, "t704z") for n in [START] + zoom}
    sets = {"공식 6개": O6, "ens_v10_3 12개": V3, "exp306 (채움, 10 epoch)": get(m68.NEW[0]), "exp315 대조군": get(RUNS["control"])}
    sets["exp269 추론만 확대"] = join(pick(zs[START], is_small), big)
    for n in zoom:
        sets[n[:6] + " 단독"] = join(pick(zs[n], is_small), big)
    groups = {"exp316": zoom[:1], "exp317": zoom[1:], "exp316+317": zoom}
    for g, ns in groups.items():
        sets["ens_v10_3 + " + g] = join(b.fuse([pick(S, is_small) for S in old + fill + [zs[n] for n in ns]], .7), big)
        sets["공식 6개 + " + g] = join(b.fuse([pick(S, is_small) for S in old + [zs[n] for n in ns]], .7), pick(O6, is_big))
    stems = [p.stem for p in sorted((b.VAL / "images/val").glob("*.jpg"))]
    G = [gb[gl == 5].astype(np.float32) for gb, gl in pickle.load(open(b.CACHE / "gt_all.pkl", "rb"))]
    add, amb = m68.answers("val"), m68.answers("val", "애매")
    arr = lambda d, s: np.array(d.get(s, []), np.float32).reshape(-1, 4)  # noqa: E731
    G2 = [np.concatenate([g, arr(add, s)]) for g, s in zip(G, stems)]
    iou = lambda x, y: box_iou(torch.tensor(np.asarray(x, np.float32)), torch.tensor(y)).numpy()  # noqa: E731
    rows = []
    for name, P in sets.items():
        row = {"조합": name}
        for tag, g, ig in (("원래 Val", G, None), ("보완 Val", G2, amb)):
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
        row["원래 Val 전체"] = round((m68.OTHERS + row["원래 Val mAP50-95"]) / 6, 4)
        row["기준 통과"] = "예" if row["보완 Val mAP50-95"] >= .6521 and row["원래 Val 전체"] >= .8717 else ""
        rows.append(row)
        print(" | ".join(f"{k} {v}" for k, v in row.items()), flush=True)
    with open(ROOT / "reports/06_browning/zoom_v10.csv", "w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, rows[0])
        w.writeheader(), w.writerows(rows)


if __name__ == "__main__":
    {"build": build, "train": train, "eval": evaluate}[sys.argv[1]]()
