"""kimchi_v11: Train + Val 을 모두 학습에 쓴다 (Test · Bridge 는 넣지 않는다). 갈변 라벨은 갈변 + 애매 (scripts/100 과 같은 기준).

    .venv/bin/python scripts/102_train_v11.py build | train [0~5 ...] | score
시작: exp349~354. 5 epoch · lr0 0.0002. Val 을 배우므로 이 모델은 Val 로 고르거나 채점하지 않는다.
채점 (결과를 보기 전에 정함, 2026-12-25): scripts/101 이 Val 로 고른 조합(채움 6 + clean 6 + faint 6)에서 faint 6개만 v11 6개로 바꾼 조합 하나를 Test 로 한 번 잰다.
공식 라벨과 5명 라벨의 mAP50-95 가 둘 다 오를 때만 바꾼다. 아니면 Val 로 고른 조합을 유지한다. 어느 쪽이든 Test 를 여러 번 본 뒤라 참고 점수다.
"""
import importlib.util
import os
import random
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
os.chdir(ROOT)
argv, sys.argv = sys.argv, sys.argv[:1]
s = importlib.util.spec_from_file_location("m101", ROOT / "scripts/101_score_faint_v11.py")
t = importlib.util.module_from_spec(s)
s.loader.exec_module(t)
sys.argv = argv
import cv2  # noqa: E402
import yaml  # noqa: E402

BASE, OUT, REPORT = ROOT / "data/yolo_v10_aug/faint", ROOT / "data/yolo_v10_aug/v11", ROOT / "reports/06_browning/v11.csv"
NEW = [f"exp{355 + i}_v11_from{n[3:6]}_{n.split('_')[-1]}" for i, n in enumerate(t.FAINT)]
W, H, T = 4848, 2704, 1408


def build():
    if (OUT / "done.txt").is_file():
        return
    r = t.load("b57", "57_label_rule_test_v10.py")
    (OUT / "images").mkdir(parents=True), (OUT / "labels").mkdir()
    for d in ("images", "labels"):
        for p in (BASE / d).iterdir():
            os.link(p, OUT / d / p.name)
    L, rng, n = t.rows("manifests/kimchi_v11_draft/browning_labels.csv"), random.Random(11), 0
    for f in sorted((ROOT / "data/yolo_v10/images/val").glob("*.jpg")):
        img, yes = cv2.imread(str(f)), [(5, x1 / W, y1 / H, x2 / W, y2 / H) for x1, y1, x2, y2 in (t.xy(q) for q in L if q["stem"] == f.stem)]
        boxes = [b for b in r.t31.load_gt(ROOT / f"data/yolo_v10/labels/val/{f.stem}.txt") if b[0] != 5] + yes
        x0, y0 = rng.randint(0, W - T), rng.randint(0, H - T)
        for k, w in enumerate([(x0, y0, x0 + T, y0 + T)] + [r.near(rng, b) for b in yes for _ in range(2)]):
            cv2.imwrite(str(OUT / "images" / f"{f.stem}_v{k}.jpg"), img[w[1]:w[3], w[0]:w[2]], [cv2.IMWRITE_JPEG_QUALITY, 95])
            (OUT / "labels" / f"{f.stem}_v{k}.txt").write_text("\n".join(r.t31.tile_labels(boxes, w, W, H)) + "\n", encoding="utf-8")
            n += 1
    test = [p.stem for p in (ROOT / "data/yolo_v10/images/test").glob("*.jpg")]
    known = {p.stem for d in ("train", "val") for p in (ROOT / f"data/yolo_v10/images/{d}").glob("*.jpg")}
    tiles = [p.stem for p in (OUT / "images").glob("*.jpg")]
    assert not [x for x in tiles if any(x.startswith(k) for k in test)]
    odd = [x for x in tiles if "_".join(x.split("_")[:2]) not in known]     # 합성본(_r5sp)도 앞 두 칸이 원본 사진 번호
    assert not odd, odd[:5]
    cfg = yaml.safe_load((BASE / "data.yaml").read_text(encoding="utf-8"))
    cfg["path"] = str(OUT)
    (OUT / "data.yaml").write_text(yaml.safe_dump(cfg, allow_unicode=True, sort_keys=False), encoding="utf-8")
    msg = f"조각 {len(tiles)} (Val 사진에서 {n}) · Test 조각 0 · Train/Val 목록 밖 조각 0"
    (OUT / "done.txt").write_text(msg + "\n", encoding="utf-8")
    print(msg, flush=True)


def train(pick):
    build()
    t31 = t.load("b57", "57_label_rule_test_v10.py").t31
    for i in pick:
        n, weight = NEW[i], t31.registry.weight_path(NEW[i])
        if weight.exists():
            continue
        cond = {**t31.t22.v5.tb.BASELINE, **t31.t22.v5._B, "model_name": str(t31.registry.find_weight(t.FAINT[i])), "imgsz": T, "batch": 4, "epochs": 5,
                "lr0": 0.0002, "warmup_epochs": 0, "seed": int(n.split("seed")[-1])}
        res = t31.train_detector(data_yaml=str(OUT / "data.yaml"), project=str(ROOT / "runs"), name=n, **cond)
        t31.copy_weight(res["last"], weight)
        print(f"{n} {res['seconds'] // 60}분", flush=True)


def score():
    if REPORT.exists():
        sys.exit(f"이미 채점했습니다: {REPORT}")
    trio = t.SETS["채움 6 + clean 6 + faint 6"]
    t.SETS = {"Val 로 고른 조합": trio, "faint 6개를 v11 6개로": [n for n in trio if n not in t.FAINT] + NEW, "v11 6개만 (참고)": NEW}
    t.CAND, t.NEED = list(t.SETS), list(dict.fromkeys(trio + NEW))
    out = ROOT / "reports/06_browning/faint_v11.csv"
    keep = out.read_bytes()
    t.main()                 # 같은 채점 코드. 결과 파일만 v11.csv 로 옮긴다
    REPORT.write_bytes(out.read_bytes())
    out.write_bytes(keep)
    print("주의: v11 6개는 Val 을 배웠으므로 Val 점수와 '고른 조합' 줄은 의미가 없다")


if __name__ == "__main__":
    {"build": build, "train": lambda: train([int(a) for a in sys.argv[2:]] or list(range(6))), "score": score}[sys.argv[1]]()
