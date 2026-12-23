"""작은 이물 조각을 합성해 기본 모델 3개를 이어 학습하고, 이물 5종 점수로 비교한다. GPU 전용. Test 는 test 단계에서만 읽는다.

    .venv/bin/python scripts/71_small_fragments_v10.py build | train | eval | test
이유: 긴 변 60px 미만 나뭇가지가 Train 2/627 · Val 0/23 인데 Test 는 9/33. 학습하지 않은 크기라 놓치고, Val 로는 알 수 없었다.
학습: exp296 ~ 298 과 같은 조건(soup3_v6_cp3 에서 10 epoch · lr0 0.0002 · 실제 659장 + 반점 합성 50장)에서 실제 사진 200장만
      같은 사진에 작은 조각 4개를 붙인 것으로 바꾼다. 사진 수가 같아 바뀐 조건은 작은 조각뿐이다 (대조군 exp296 ~ 298).
조각: 배추 없이 찍은 Train 사진(G17)의 이물을 오려 20 ~ 60px 만 잘라 쓴다. 이물 4개 중 1개는 학습에 쓰지 않고 합성 Val 에만 쓴다.
채택 기준 (결과를 보기 전에 정함, 2026-12-22). 지금 최종 모델의 이물 부분과 비교해 모두 만족할 때만 바꾼다:
  ① 합성 Val(Val 사진에 작은 조각 3개씩)에서 찾은 비율이 10%p 이상 높다
  ② 원래 Val 의 이물 mAP50-95 가 0.005 넘게 떨어지지 않는다
  ③ 원래 Val 의 틀린 표시가 5곳 넘게 늘지 않는다
Test 는 원인을 찾느라 이미 본 자료라, 채택한 뒤 채점해도 참고 점수다.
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

from src import registry, synth_v6  # noqa: E402

W, H = 4848, 2704
Y, OUT, CACHE = ROOT / "data/yolo_v10", ROOT / "data/yolo_v10_aug/fragments", ROOT / "data/yolo_v10_cache"
SEEDS, PHOTOS, PER_PHOTO, PER_VAL = (123, 7, 42), 200, 4, 3
SIZE = (20, 60)                                 # 조각의 긴 변 (원본 px)
KINDS = ("2", "2", "2", "0", "1")               # 나뭇가지 3 : 잎/종이 1 : 플라스틱 1
OLD = [f"soup3_v6_cp3_seed{s}" for s in SEEDS]
CONTROL = [f"exp{296 + i}_v10_soup3cp3_ftsyn50_seed{s}" for i, s in enumerate(SEEDS)]
NEW = [f"exp{312 + i}_v10_fragments_seed{s}" for i, s in enumerate(SEEDS)]
HELPER = [f"exp{266 + i}_v8_cp2_ep80_ftsyn50_seed{s}" for i, s in enumerate((42, 123, 7))]


def load(n, f):
    s = importlib.util.spec_from_file_location(n, ROOT / "scripts" / f)
    m = importlib.util.module_from_spec(s)
    s.loader.exec_module(m)
    return m


def fragment(patch, mask, rng):
    """오린 이물에서 긴 변 20 ~ 60px 조각. 반은 통째로 줄인 것(가는 줄기 모양), 반은 불규칙한 길쭉한 모양으로 떼어 낸 것.
    반환 (BGR, alpha) · 모양이 안 나오면 None"""
    mask = cv2.erode(mask, np.ones((5, 5), np.uint8))               # 가장자리에 남은 밝은 배경을 뺀다
    if mask.sum() < 200:
        return None
    patch, a = synth_v6.vary(patch, mask, rng)
    n = rng.randint(*SIZE)
    if rng.random() < 0.5:
        ys, xs = np.where(a > 0.5)
        patch, a = patch[ys.min():ys.max() + 1, xs.min():xs.max() + 1], a[ys.min():ys.max() + 1, xs.min():xs.max() + 1]
        f = n / max(a.shape)
        if f > 1:
            return None
        size = max(1, round(a.shape[1] * f)), max(1, round(a.shape[0] * f))
        # 배경이 섞이지 않게 이물 색만 줄인다
        w = cv2.resize(a, size, interpolation=cv2.INTER_AREA)
        p = cv2.resize(patch * a[..., None], size, interpolation=cv2.INTER_AREA) / np.maximum(w, 1e-3)[..., None]
        m = np.clip(w * 1.3, 0, 1)
    else:
        ys, xs = np.where(a > 0.9)
        i = rng.randrange(len(xs))
        cx, cy, th, wide = int(xs[i]), int(ys[i]), rng.uniform(0, np.pi), n * rng.uniform(0.2, 0.55)
        pts = []
        for k in range(9):                                          # 길쭉한 타원을 울퉁불퉁하게
            g, r = 2 * np.pi * k / 9, rng.uniform(0.7, 1.1)
            u, v = n / 2 * r * np.cos(g), wide / 2 * r * np.sin(g)
            pts.append([cx + u * np.cos(th) - v * np.sin(th), cy + u * np.sin(th) + v * np.cos(th)])
        shape = np.zeros(a.shape, np.uint8)
        cv2.fillPoly(shape, [np.round(pts).astype(np.int32)], 1)
        p, m = patch, a * shape
    k, lb, st, _ = cv2.connectedComponentsWithStats((m > 0.5).astype(np.uint8))
    if k < 2:
        return None
    j = 1 + int(st[1:, cv2.CC_STAT_AREA].argmax())
    x, y, w, h, area = st[j]
    if area < 50 or not SIZE[0] * 0.8 <= max(w, h) <= SIZE[1] * 1.1 or min(w, h) < 4:
        return None
    m = np.pad((m * (lb == j)).astype(np.float32)[y:y + h, x:x + w], 3)
    return cv2.copyMakeBorder(p[y:y + h, x:x + w].astype(np.float32), 3, 3, 3, 3, cv2.BORDER_REPLICATE), cv2.GaussianBlur(m, (0, 0), 0.8)


def paste(src, label, objs, count, rng, out_img):
    """사진에 조각을 붙여 저장. 반환 (원래 라벨 줄, 붙인 라벨 줄)"""
    im = cv2.imread(str(src)).astype(np.float32)
    sat = cv2.cvtColor(im.astype(np.uint8), cv2.COLOR_BGR2HSV)[..., 1]
    old, new = synth_v6.read_labels(label), []
    taken = [(float(r[1]) * W, float(r[2]) * H, float(r[3]) * W / 2, float(r[4]) * H / 2) for r in old]
    for _ in range(count * 60):
        if len(new) == count:
            break
        c = rng.choice(KINDS)
        got = fragment(*rng.choice(objs[c]), rng)
        if got is None:
            continue
        p, a = got
        h, w = a.shape
        x, y = rng.randint(100, W - 100 - w), rng.randint(100, H - 100 - h)
        mx, my = x + w / 2, y + h / 2
        if any(abs(mx - tx) < tw + w / 2 + 30 and abs(my - ty) < th + h / 2 + 30 for tx, ty, tw, th in taken):
            continue
        spot = im[y:y + h, x:x + w]
        if (sat[y:y + h, x:x + w] >= synth_v6.CABBAGE_SAT).mean() < 0.6 or spot.mean() < 90:      # 배추 위 · 그늘은 뺀다
            continue
        im[y:y + h, x:x + w] = spot * (1 - a[..., None]) + p * a[..., None]
        ys, xs = np.where(a > 0.5)
        x0, x1, y0, y1 = x + xs.min(), x + xs.max() + 1, y + ys.min(), y + ys.max() + 1
        new.append([c, f"{(x0 + x1) / 2 / W:.6f}", f"{(y0 + y1) / 2 / H:.6f}", f"{(x1 - x0) / W:.6f}", f"{(y1 - y0) / H:.6f}"])
        taken.append((mx, my, w / 2, h / 2))
    cv2.imwrite(str(out_img), np.clip(im, 0, 255).astype(np.uint8), [cv2.IMWRITE_JPEG_QUALITY, 95])
    return old, new


def build():
    if (OUT / "done.txt").is_file():
        return
    t22 = load("t22", "22_train_v6.py")
    no_cabbage = t22.no_cabbage_stems()
    objs, total = synth_v6.load_objects(Y, no_cabbage)
    rng, use, hold = random.Random(0), {}, {}
    for c in ("0", "1", "2"):
        v = list(objs[c])
        rng.shuffle(v)
        n = max(2, len(v) // 4)
        hold[c], use[c] = v[:n], v[n:]
    print("오린 이물 (학습 / 합성 Val):", {c: (len(use[c]), len(hold[c])) for c in use})
    shutil.rmtree(OUT, ignore_errors=True)
    for d in ("images/train", "labels/train", "images/val", "labels/val"):
        (OUT / d).mkdir(parents=True)
    text = lambda rows: "\n".join(" ".join(r) for r in rows) + "\n"  # noqa: E731
    cab = sorted(p for p in (Y / "images/train").glob("*.jpg") if p.stem not in no_cabbage)
    pick, made, sizes = random.Random(1).sample(cab, PHOTOS), {}, []
    for p in pick:
        q = OUT / "images/train" / f"{p.stem}_frag.jpg"
        old, new = paste(p, Y / "labels/train" / f"{p.stem}.txt", use, PER_PHOTO, rng, q)
        (OUT / "labels/train" / f"{q.stem}.txt").write_text(text(old + new), encoding="utf-8")
        made[str(p.resolve())] = str(q.resolve())
        sizes += [(r[0], max(float(r[3]) * W, float(r[4]) * H)) for r in new]
    rng, held = random.Random(2), 0
    for p in sorted((Y / "images/val").glob("*.jpg")):
        _, new = paste(p, Y / "labels/val" / f"{p.stem}.txt", hold, PER_VAL, rng, OUT / "images/val" / p.name)
        (OUT / "labels/val" / f"{p.stem}.txt").write_text(text(new), encoding="utf-8")            # 붙인 조각만
        held += len(new)
    for c, n in zip(CONTROL, NEW):                     # 대조군의 학습 목록에서 사진 200장만 바꾼다
        files = (ROOT / f"data/yolo_v10_aug/train_{c}.txt").read_text(encoding="utf-8").split()
        swap = [made.get(str(Path(f).resolve()), f) for f in files]
        assert sum(a != b for a, b in zip(files, swap)) == PHOTOS, "대조군 목록과 맞지 않습니다"
        (OUT / f"train_{n}.txt").write_text("\n".join(swap) + "\n", encoding="utf-8")
        cfg = yaml.safe_load((ROOT / f"data/yolo_v10_aug/{c}.yaml").read_text(encoding="utf-8"))
        cfg["train"] = str(OUT / f"train_{n}.txt")
        (OUT / f"{n}.yaml").write_text(yaml.safe_dump(cfg, allow_unicode=True, sort_keys=False), encoding="utf-8")
    msg = f"학습 조각 {len(sizes)}개 {dict((c, sum(k == c for k, _ in sizes)) for c in '012')} · 긴 변 중앙값 {np.median([s for _, s in sizes]):.0f}px · 합성 Val 조각 {held}개"
    (OUT / "done.txt").write_text(msg + "\n", encoding="utf-8")
    print(msg)


def train():
    build()
    t22 = load("t22", "22_train_v6.py")
    for i, (o, n) in enumerate(zip(OLD, NEW)):
        if registry.weight_path(n).exists():
            continue
        ref = t22.RUNS[f"exp{296 + i}"]["change"]
        cond = {**t22.v5.tb.BASELINE, **ref, "model_name": str(registry.find_weight(o))}
        res = t22.train_detector(data_yaml=str(OUT / f"{n}.yaml"), project=str(ROOT / "runs"), name=n, **cond)
        assert all(ok for ok, _ in t22.check_training(res).values()), n
        t22.copy_weight(res["best"], registry.weight_path(n))
        print(f"{n} {res['seconds'] // 60}분", flush=True)


def predict(names, folder, tag):
    from src.ensemble import EnsembleDetector
    names = [n for n in names if not (CACHE / f"{tag}_{n}.pkl").exists()]
    D, out = {n: EnsembleDetector([registry.find_weight(n)], 2240, ["none"]) for n in names}, {n: {} for n in names}
    for p in sorted(folder.glob("*.jpg")) if names else []:
        im = cv2.imread(str(p))
        for n in names:
            out[n][p.stem] = D[n].predict_raw(im)
    for n in names:
        pickle.dump(out[n], open(CACHE / f"{tag}_{n}.pkl", "wb"))


def combo(P, base, shift):
    """기본 모델 WBF + 잎/종이 도우미 + 박스 보정 (configs/best_model_v10_2.yaml 과 같은 순서, 갈변 제외)"""
    from src.ensemble import replace_class
    from src.fusion import weighted_box_fusion as wbf
    out = {}
    for k in P[base[0]]:
        b = [P[n][k] for n in base]
        o = wbf(b, 0.7, 300)
        only = [tuple(np.asarray(v)[np.asarray(p[2]) == 0] for v in p) for p in b + [P[n][k] for n in HELPER]]
        x, s, c = replace_class(o, wbf(only, 0.8, 300), 0)
        out[k] = np.clip(np.asarray(x, np.float32).reshape(-1, 4) + shift, 0, [W, H, W, H]), np.asarray(s), np.asarray(c).astype(int)
    return out


SETS = {"지금 최종 (이물 부분)": OLD, "대조군 exp296~298": CONTROL, "새 모델 exp312~314": NEW, "지금 3 + 새 3": OLD + NEW}


def rows_for(split):
    t70 = load("t70", "70_compare_foreign_objects_v10.py")
    ap, G = t70.load_ap(), t70.truth()
    shift, names = np.array(yaml.safe_load(open("configs/best_model_v10_2.yaml"))["box_shift"]), OLD + CONTROL + NEW + HELPER
    t70.run(names)
    F = {n: pickle.load(open(CACHE / f"fo_{n}.pkl", "rb"))["pred"] for n in names}
    predict(names, OUT / "images/val", "frag")
    S = {n: pickle.load(open(CACHE / f"frag_{n}.pkl", "rb")) for n in names}
    rows = []
    for name, base in SETS.items():
        r = t70.score(combo(F, base, shift), G, ap)
        thr, sp = r["val"]["기준"], combo(S, base, shift)
        hit = same = n = 0
        for k, o in sp.items():
            g = np.array([[(float(c[1]) - float(c[3]) / 2) * W, (float(c[2]) - float(c[4]) / 2) * H, (float(c[1]) + float(c[3]) / 2) * W, (float(c[2]) + float(c[4]) / 2) * H]
                          for c in synth_v6.read_labels(OUT / f"labels/val/{k}.txt")]).reshape(-1, 4)
            y = [int(c[0]) for c in synth_v6.read_labels(OUT / f"labels/val/{k}.txt")]
            b, s, c = t70.one_name(*o)
            f = t70.found(b, g)
            ok = (f >= 0) & (s >= thr)
            hit, same, n = hit + int(ok.sum()), same + sum(c[i] == y[f[i]] for i in np.where(ok)[0]), n + len(g)
        rows.append({"조합": name, "합성 작은 조각 찾음": f"{hit}/{n}", "합성 찾은 비율": round(hit / n, 4), "이름까지 맞음": f"{same}/{hit}",
                     **{k: round(float(v), 4) if isinstance(v, (float, np.floating)) else v for k, v in r[split].items()}})
    return rows


def evaluate(split="val"):
    rows = rows_for(split)
    for r in rows:
        print(" | ".join(f"{k} {v}" for k, v in r.items()), flush=True)
    if split == "val":
        a = rows[0]
        for r in rows[2:]:
            ok = (r["합성 찾은 비율"] >= a["합성 찾은 비율"] + 0.10, r["이물 mAP50-95"] >= a["이물 mAP50-95"] - 0.005, r["틀린 표시"] <= a["틀린 표시"] + 5)
            print(f"채택 기준 ①②③ {r['조합']}: {ok} → {'만족' if all(ok) else '탈락'}")
    with open(ROOT / f"reports/small_fragments_{split}_v10.csv", "w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, rows[0])
        w.writeheader(), w.writerows(rows)


if __name__ == "__main__":
    {"build": build, "train": train, "eval": evaluate, "test": lambda: evaluate("test")}[sys.argv[1]]()
