"""라벨이 빠진 Train 갈변 후보를 채워 갈변 전담 모델 6개를 이어 학습하고 Val 로 비교한다. GPU 전용, Test 는 읽지 않는다.

    KIMCHI_DATA=v10 .venv/bin/python scripts/68_fill_browning_labels_v10.py build | train | eval
라벨: reports/06_browning/missing_review_v10/answers_claude.csv (Claude 판정, 사람 확인 전). 애매 · 아님은 넣지 않는다.
학습: 지금 전담 모델 6개에서 시작, 10 epoch · lr0 0.0002 (scripts/57 의 exp303~305 와 같은 설정).
채택 기준 (결과를 보기 전에 정함, 2026-12-22):
  ① 라벨을 보완한 Val 의 갈변 mAP50-95 가 지금 모델보다 0.02 이상 높고
  ② 원래 v10 Val 의 전체 mAP50-95 가 0.005 넘게 떨어지지 않을 때만 바꾼다.
보완한 Val 의 후보는 지금 모델이 찾은 곳이라 지금 모델에 유리하고, 라벨 기준은 새 학습 라벨과 같아 새 모델에 유리하다.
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
os.environ.setdefault("KIMCHI_DATA", "v10")
import cv2  # noqa: E402
import numpy as np  # noqa: E402
import yaml  # noqa: E402


def load(n, f):
    s = importlib.util.spec_from_file_location(n, ROOT / "scripts" / f)
    m = importlib.util.module_from_spec(s)
    s.loader.exec_module(m)
    return m


OUT = ROOT / "data/yolo_v10_aug/fill"
ANS = ROOT / "reports/06_browning/missing_review_v10/answers_claude.csv"
OLD = ["exp269_v8_cp2ep80_megasynth_seed42", "exp270_v8_cp2ep80_megasynth_seed123", "exp271_v8_cp2ep80_megasynth_seed7",
       "exp236_v7_megasynth_seed42", "exp237_v7_megasynth_seed123", "exp238_v7_megasynth_seed7"]
NEW = [f"exp{306 + i}_v10_fill_from{o[3:6]}_{o.split('_')[-1]}" for i, o in enumerate(OLD)]
OTHERS = 6 * 0.8767 - 0.7218   # 원래 v10 Val 에서 갈변 외 5개 Class 합


def answers(split, kind="갈변"):
    out = {}
    for r in csv.DictReader(open(ANS, encoding="utf-8-sig")):
        if r["split"] == split and r["answer"] == kind:
            out.setdefault(r["stem"], []).append([float(r[k]) for k in ("x1", "y1", "x2", "y2")])
    return out


def build():
    if (OUT / "done.txt").is_file():
        return
    r = load("b57", "57_label_rule_test_v10.py")
    t31, W, H, T = r.t31, r.W, r.H, r.T
    shutil.rmtree(OUT, ignore_errors=True)
    (OUT / "images").mkdir(parents=True), (OUT / "labels").mkdir()
    cand = {k: [(5, a / W, b / H, c / W, d / H) for a, b, c, d in v] for k, v in answers("train").items()}
    rng, rng2, n, old_n, new_n = random.Random(0), random.Random(2), 0, 0, 0
    skip = t31.removed_speck_stems(r.Y / "labels/train", t31.t22.v5.S7_FINAL_LABELS)
    real = sorted((r.Y / "images/train").glob("*.jpg"))
    names = {p.stem for p in real}
    for ip, syn in [(p, False) for p in real] + [(Path(p), True) for p in t31.t22.v5.make_synth2()]:
        if any(ip.stem.startswith(s) for s in skip):
            continue
        boxes = t31.load_gt(ip.parent.parent.parent / "labels/train" / f"{ip.stem}.txt")
        wins = [r.near(rng, b) for b in boxes if b[0] == 5 and max((b[3] - b[1]) * W, (b[4] - b[2]) * H) < 200 for _ in range(1 if syn else 3)]
        if not syn:
            x0, y0 = rng.randint(0, W - T), rng.randint(0, H - T)
            wins.append((x0, y0, x0 + T, y0 + T))
        src = ip.stem if not syn else ip.stem.rsplit("_", 1)[0]
        assert src in names, src
        extra = cand.get(src, [])          # 합성 사진도 같은 Train 사진이 바탕이라 같은 라벨을 채운다
        jobs = [(f"{ip.stem}_w{k}", w, r.SRC / "images" / f"{ip.stem}_w{k}.jpg") for k, w in enumerate(wins)]
        jobs += [] if syn else [(f"{ip.stem}_f{k}", r.near(rng2, b), None) for k, b in enumerate(e for e in extra for _ in range(2))]
        img = cv2.imread(str(ip)) if extra and not syn else None
        for stem, w, old in jobs:
            base = t31.tile_labels(boxes, w, W, H)
            if old is not None:
                if (r.SRC / "labels" / f"{stem}.txt").read_text(encoding="utf-8") != "\n".join(base) + "\n":
                    sys.exit(f"기존 조각과 자리가 다릅니다: {stem}")
                os.link(old, OUT / "images" / f"{stem}.jpg")
            else:
                cv2.imwrite(str(OUT / "images" / f"{stem}.jpg"), img[w[1]:w[3], w[0]:w[2]], [cv2.IMWRITE_JPEG_QUALITY, 95])
            lines = t31.tile_labels(list(boxes) + extra, w, W, H)
            (OUT / "labels" / f"{stem}.txt").write_text("\n".join(lines) + "\n", encoding="utf-8")
            n, old_n, new_n = n + 1, old_n + sum(s.startswith("5 ") for s in base), new_n + sum(s.startswith("5 ") for s in lines)
    cfg = yaml.safe_load((r.SRC / "data.yaml").read_text(encoding="utf-8"))
    cfg["path"] = str(OUT)
    (OUT / "data.yaml").write_text(yaml.safe_dump(cfg, allow_unicode=True, sort_keys=False), encoding="utf-8")
    (OUT / "done.txt").write_text(f"조각 {n} · 갈변 {old_n} → {new_n}\n", encoding="utf-8")
    print((OUT / "done.txt").read_text(), cfg)


def train():
    build()
    t31 = load("b57", "57_label_rule_test_v10.py").t31
    for o, n in zip(OLD, NEW):
        weight = t31.registry.weight_path(n)
        if weight.exists():
            continue
        cond = {**t31.t22.v5.tb.BASELINE, **t31.t22.v5._B, "model_name": str(t31.registry.find_weight(o)), "imgsz": 1408, "batch": 4, "epochs": 10,
                "lr0": 0.0002, "warmup_epochs": 0, "seed": int(n.split("seed")[-1])}
        res = t31.train_detector(data_yaml=str(OUT / "data.yaml"), project=str(ROOT / "runs"), name=n, **cond)
        t31.copy_weight(res["last"], weight)
        print(f"{n} {res['seconds'] // 60}분", flush=True)


def evaluate():
    from torchvision.ops import box_iou
    import torch
    b = load("b56", "56_browning_search_v10.py")
    done = [n for n in NEW if any((b.CACHE / f"{n}__t1408_none.pkl").exists() for _ in [0]) or list((ROOT / "models").rglob(f"{n}*.pt"))]
    b.cache("t1408", OLD + done, ["none"])
    stems = [p.stem for p in sorted((b.VAL / "images/val").glob("*.jpg"))]
    G = [gb[gl == 5].astype(np.float32) for gb, gl in pickle.load(open(b.CACHE / "gt_all.pkl", "rb"))]
    add, amb = answers("val"), answers("val", "애매")
    arr = lambda d, s: np.array(d.get(s, []), np.float32).reshape(-1, 4)  # noqa: E731
    G2 = [np.concatenate([g, arr(add, s)]) for g, s in zip(G, stems)]
    iou = lambda x, y: box_iou(torch.tensor(x), torch.tensor(y)).numpy()  # noqa: E731
    sets = {"지금 6개": OLD, "새 6개": done, "새 앞 3개": done[:3], "지금 6 + 새 6": OLD + done}
    sets.update({o: [o] for o in OLD}), sets.update({n: [n] for n in done})
    rows = []
    for name, ms in sets.items():
        if not ms:
            continue
        S = [pickle.load(open(b.CACHE / f"{m}__t1408_none.pkl", "rb")) for m in ms]
        P = b.fuse(S, 0.7)
        row = {"조합": name}
        for lab, g, ig in (("원래 Val", G, None), ("보완 Val", G2, amb)):
            Q = P
            if ig:                          # 애매한 곳 위의 표시는 세지 않는다
                Q = []
                for (x, s), gg, st in zip(P, g, stems):
                    a = arr(ig, st)
                    d = (iou(x, a).max(1) > 0.1) & ((iou(x, gg).max(1) if len(gg) else np.zeros(len(x))) < 0.5) if len(a) and len(x) else np.zeros(len(x), bool)
                    Q.append((x[~d], s[~d]))
            v = b.ap(b.hits(Q, g), Q, g)
            tp = sum(int((iou(gg, x[s >= .35]).max(1) >= .5).sum()) for (x, s), gg in zip(Q, g) if len(gg) and (s >= .35).any())
            row.update({f"{lab} mAP50-95": round(float(v[0]), 4), f"{lab} mAP50": round(float(v[1]), 4), f"{lab} 찾음": f"{tp}/{sum(map(len, g))}",
                        f"{lab} 틀린 표시": sum(int((s >= .35).sum()) for _, s in Q) - tp})
        row["원래 Val 전체"] = round((OTHERS + row["원래 Val mAP50-95"]) / 6, 4)
        rows.append(row)
        print(" | ".join(f"{k} {v}" for k, v in row.items()), flush=True)
    with open(ROOT / "reports/06_browning/fill_labels_v10.csv", "w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, rows[0])
        w.writeheader(), w.writerows(rows)


if __name__ == "__main__":
    {"build": build, "train": train, "eval": evaluate}[sys.argv[1]]()
