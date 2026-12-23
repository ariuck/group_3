"""이물 5종(갈변 제외)만 놓고 데이터셋 버전별 모델을 같은 사진으로 비교한다.

    .venv/bin/python scripts/70_compare_foreign_objects_v10.py run     모델마다 예측 저장 (data/yolo_v10_cache/fo_*.pkl, GPU)
    .venv/bin/python scripts/70_compare_foreign_objects_v10.py table   표 → reports/foreign_object_comparison_v10.csv
    .venv/bin/python scripts/70_compare_foreign_objects_v10.py labels  갈변 포함 6종 점수를 Test 라벨 버전별로 → reports/test_by_label_version_v10.csv
판정 기준(신뢰도)은 모델마다 Val 에서 F1 이 가장 높은 값으로 정하고 Test 에는 그대로 쓴다. Test 는 비교용이며 모델을 고르는 데 쓰지 않는다.
kimchi_v1 ~ v4 모델은 지금 Test 사진으로 학습했을 수 있어 뺀다. kimchi_v9 는 끝까지 학습한 모델이 없다.
"""
import csv
import importlib.util
import os
import pickle
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
os.chdir(ROOT)
import cv2  # noqa: E402
import numpy as np  # noqa: E402

from src.fusion import weighted_box_fusion  # noqa: E402

CACHE = ROOT / "data/yolo_v10_cache"
CLS = {0: "잎/종이", 1: "플라스틱", 2: "나뭇가지", 3: "벌레", 6: "파/고추"}
SMALL, SAME = 60, 0.7      # 작은 조각: 긴 변 60px 미만 · 같은 물체로 보는 겹침
SOUP = [f"soup3_v6_cp3_seed{s}" for s in (123, 7, 42)]
SETS = [  # (데이터셋, 이름, 모델). 모델이 여러 개면 WBF 0.7 로 합친다
    ("v5", "exp050 (이전 Final)", ["exp050_v5_s_imgsz2240_aug_seed2"]), ("v5", "exp057 (반점 합성)", ["exp057_v5_r5_cp2_seed7"]),
    ("v6", "exp068 (기본)", ["exp068_v6_s_imgsz2240_aug"]), ("v6", "exp074 (반점 합성)", ["exp074_v6_cp2"]),
    ("v6", "exp201 (이물 합성)", ["exp201_v6_cp3_seed7"]), ("v6", "exp200~202 결합", ["exp200_v6_cp3_seed123", "exp201_v6_cp3_seed7", "exp202_v6_cp3"]),
    ("v6", "평균 모델 1개 (seed7)", SOUP[1:2]), ("v6", "평균 모델 3개 결합", SOUP),
    ("v7", "exp233~235 결합", [f"exp{n}_v7_cp2_ftsyn50_seed{s}" for n, s in ((233, 42), (234, 123), (235, 7))]),
    ("v8", "exp253~255 결합", [f"exp{n}_v8_cp3_ftsyn50_seed{s}" for n, s in ((253, 42), (254, 123), (255, 7))]),
    ("v8", "exp266~268 결합", [f"exp{n}_v8_cp2_ep80_ftsyn50_seed{s}" for n, s in ((266, 42), (267, 123), (268, 7))]),
    ("v8.1", "exp278~280 결합", [f"exp{n}_v81_cp2_ep80_ftsyn50_seed{s}" for n, s in ((278, 42), (279, 123), (280, 7))]),
    ("v10", "exp296~298 결합", [f"exp{n}_v10_soup3cp3_ftsyn50_seed{s}" for n, s in ((296, 123), (297, 7), (298, 42))]),
]


def photos(split):
    return sorted((ROOT / f"data/yolo_v10/images/{split}").glob("*.jpg"))


def run(names=None):
    from src import registry
    from src.ensemble import EnsembleDetector
    names = [n for n in (names or dict.fromkeys(m for *_, ms in SETS for m in ms)) if not (CACHE / f"fo_{n}.pkl").exists()]
    dets = {n: EnsembleDetector([registry.find_weight(n)], 2240, ["none"]) for n in names}
    out, sec, a = {n: {} for n in names}, dict.fromkeys(names, 0.0), time.time()
    files = [(s, p) for s in ("val", "test") for p in photos(s)]
    with ThreadPoolExecutor(6) as ex:
        for k in range(0, len(files), 12):
            for (s, p), im in zip(files[k:k + 12], ex.map(lambda f: cv2.imread(str(f[1])), files[k:k + 12])):
                for n, d in dets.items():
                    t = time.time()
                    out[n][s, p.stem] = d.predict_raw(im)
                    sec[n] += time.time() - t
            print(f"{min(k + 12, len(files))}/{len(files)} · {time.time() - a:.0f}초", flush=True)
    for n in names:
        pickle.dump({"pred": out[n], "sec": sec[n] / len(files)}, open(CACHE / f"fo_{n}.pkl", "wb"))


def iou(a, b):
    if not len(a) or not len(b):
        return np.zeros((len(a), len(b)))
    wh = np.clip(np.minimum(a[:, None, 2:], b[None, :, 2:]) - np.maximum(a[:, None, :2], b[None, :, :2]), 0, None)
    area = lambda x: (x[:, 2] - x[:, 0]) * (x[:, 3] - x[:, 1])  # noqa: E731
    i = wh[..., 0] * wh[..., 1]
    return i / np.maximum(area(a)[:, None] + area(b)[None] - i, 1e-9)


def one_name(b, s, k):
    """이물만 남기고 신뢰도 순으로 정렬. 같은 자리에 Class 이름이 둘이면 신뢰도 높은 쪽만 남긴다"""
    m = k != 5
    o = np.argsort(-s[m], kind="stable")
    b, s, k = b[m][o], s[m][o], k[m][o]
    v, keep = iou(b, b), []
    for i in range(len(b)):
        if not any(k[j] != k[i] and v[i, j] >= SAME for j in keep):
            keep.append(i)
    return b[keep], s[keep], k[keep]


def found(b, g):
    """신뢰도 순 박스 b 가 정답 g 를 맞혔는지 (IoU 0.5, 정답 하나에 하나). 반환: b 마다 맞힌 정답 번호 또는 -1"""
    v, used, out = iou(b, g), set(), np.full(len(b), -1)
    for i in range(len(b)):
        c = [(v[i, j], j) for j in range(len(g)) if j not in used and v[i, j] >= 0.5]
        if c:
            out[i] = max(c)[1]
            used.add(out[i])
    return out


def truth():
    val = pickle.load(open(CACHE / "gt_all.pkl", "rb"))
    G = {("val", p.stem): g for p, g in zip(photos("val"), val)}
    G.update({("test", r[0]): (r[4], r[5]) for r in pickle.load(open(CACHE / "final_test_v10.pkl", "rb"))})
    return {k: (b[y != 5], y[y != 5]) for k, (b, y) in G.items()}


def score(pred, G, ap):
    """이물 5종 점수. 반환 {split: 값}"""
    out, thr = {}, None
    for split in ("val", "test"):
        keys = [k for k in G if k[0] == split]
        A = {}
        for c in CLS:
            P = [(pred[k][0][pred[k][2] == c].astype(np.float32), pred[k][1][pred[k][2] == c]) for k in keys]
            g = [G[k][0][G[k][1] == c].astype(np.float32) for k in keys]
            A[c] = ap.ap(ap.hits(P, g), P, g)
        D = [one_name(*pred[k]) for k in keys]
        F = [found(d[0], G[k][0]) for d, k in zip(D, keys)]
        S, H, n = np.concatenate([d[1] for d in D]), np.concatenate(F) >= 0, sum(len(G[k][0]) for k in keys)
        if thr is None:
            ts = np.arange(0.05, 0.95, 0.01)
            thr = float(max(ts, key=lambda t: 2 * H[S >= t].sum() / ((S >= t).sum() + n)))
        tp, shown = int(H[S >= thr].sum()), int((S >= thr).sum())
        name = small = small_n = 0
        for d, f, k in zip(D, F, keys):
            ok = (f >= 0) & (d[1] >= thr)
            name += int((d[2][ok] == G[k][1][f[ok]]).sum())
            tiny = (G[k][0][:, 2:] - G[k][0][:, :2]).max(1) < SMALL if len(G[k][0]) else np.zeros(0, bool)
            small, small_n = small + int(tiny[f[ok]].sum()), small_n + int(tiny.sum())
        out[split] = {"이물 mAP50-95": np.mean([a[0] for a in A.values()]), "이물 mAP50": np.mean([a[1] for a in A.values()]),
                      **{n: a[0] for n, a in zip(CLS.values(), A.values())}, "기준": thr, "찾음": f"{tp}/{n}", "재현율": tp / n, "정밀도": tp / shown,
                      "틀린 표시": shown - tp, "이름까지 맞음": name / max(tp, 1), "작은 조각 찾음": f"{small}/{small_n}"}
    return out


def load_ap():
    s = importlib.util.spec_from_file_location("b56", ROOT / "scripts/56_browning_search_v10.py")
    m = importlib.util.module_from_spec(s)
    s.loader.exec_module(m)
    return m


def fused(models):
    """저장한 예측 → {(split, 사진): (박스, 신뢰도, Class)} · 모델 1개당 초의 합"""
    R = [pickle.load(open(CACHE / f"fo_{m}.pkl", "rb")) for m in models]
    if len(R) == 1:
        return R[0]["pred"], R[0]["sec"]
    f = lambda k: tuple(np.asarray(v) for v in weighted_box_fusion([r["pred"][k] for r in R], 0.7, 300))  # noqa: E731
    return {k: f(k) for k in R[0]["pred"]}, sum(r["sec"] for r in R)


def table():
    ap, G, rows = load_ap(), truth(), []
    items = [(v, n, *fused(ms)) for v, n, ms in SETS]
    val = pickle.load(open(CACHE / "e2e_best_model_v10_2.pkl", "rb"))
    final = {("val", p.stem): tuple(np.asarray(x) for x in o[:3]) for p, o in zip(photos("val"), val)}
    final.update({("test", r[0]): r[1:4] for r in pickle.load(open(CACHE / "final_test_v10.pkl", "rb"))})
    items.append(("v6 + v8", "최종 모델 ens_v10_2 (갈변 전담 포함 12개)", final, None))
    for ver, name, pred, sec in items:
        for split, r in score(pred, G, ap).items():
            rows.append({"구간": split, "데이터셋": ver, "모델": name, **{k: round(float(v), 4) if isinstance(v, (float, np.floating)) else v for k, v in r.items()},
                         "1장 초": round(sec, 2) if sec else ""})
    rows.sort(key=lambda r: r["구간"] != "val")
    with open(ROOT / "reports/foreign_object_comparison_v10.csv", "w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, rows[0])
        w.writeheader(), w.writerows(rows)
    for r in rows:
        print(" | ".join(str(v) for v in r.values()))


def old_test():
    """kimchi_v6 · v7 Test 라벨 = v10 Test 라벨에서 사람 검수로 더한 갈변 223곳(manifests/label_changes_v8_test.csv)을 뺀 것. {사진: (박스, Class)}"""
    add = {}
    for r in csv.DictReader(open(ROOT / "manifests/label_changes_v8_test.csv", encoding="utf-8-sig")):
        add.setdefault(r["stem"], []).append([float(r[k]) for k in ("x1", "y1", "x2", "y2")])
    out, cut = {}, 0
    for r in pickle.load(open(CACHE / "final_test_v10.pkl", "rb")):
        b, y = np.asarray(r[4], float).reshape(-1, 4), np.asarray(r[5])
        a = np.array(add.get(r[0], [])).reshape(-1, 4)
        drop = np.array([k == 5 and len(a) > 0 and bool((np.abs(a - x).max(1) < 2).any()) for x, k in zip(b, y)], bool)
        out[r[0]], cut = (b[~drop], y[~drop]), cut + int(drop.sum())
    assert cut == sum(map(len, add.values())), f"뺀 갈변 {cut}곳이 목록과 다릅니다"
    return out


def labels():
    ap, raw = load_ap(), pickle.load(open(CACHE / "final_test_v10.pkl", "rb"))
    stems, new = [r[0] for r in raw], {r[0]: (np.asarray(r[4], float), np.asarray(r[5])) for r in raw}
    items = [(v, n, {s: fused(ms)[0]["test", s] for s in stems} if len(ms) == 1 else None, ms) for v, n, ms in SETS]
    items = [(v, n, P or (lambda f: {s: f["test", s] for s in stems})(fused(ms)[0])) for v, n, P, ms in items]
    for name, key in (("ens_v8 (갈변 전담 3개)", "testcmp_ens_v8"), ("ens_v10 (갈변 전담 6개)", "testcmp_ens_v10")):
        items.append(("조합", name, dict(zip(stems, (o[:3] for o in pickle.load(open(CACHE / f"{key}.pkl", "rb")))))))
    items.append(("조합", "최종 모델 ens_v10_2", {r[0]: r[1:4] for r in raw}))
    items.append(("조합", "개선 모델 ens_v10_3 (갈변 전담 12개)", {r[0]: r[1:4] for r in pickle.load(open(CACHE / "test_v10_3.pkl", "rb"))}))
    rows = []
    for ver, G in (("v6 · v7 Test (갈변 6)", old_test()), ("v8 ~ v10 Test (갈변 229)", new)):
        for v, name, P in items:
            A = {}
            for c in (*CLS, 5):
                p = [(np.asarray(P[s][0], np.float32)[np.asarray(P[s][2]) == c], np.asarray(P[s][1])[np.asarray(P[s][2]) == c]) for s in stems]
                g = [G[s][0][G[s][1] == c].astype(np.float32) for s in stems]
                A[c] = ap.ap(ap.hits(p, g), p, g)
            m = np.array([A[c][:2] for c in A], float)
            rows.append({"Test 라벨": ver, "데이터셋": v, "모델": name, "전체 mAP50-95": round(m[:, 0].mean(), 4), "전체 mAP50": round(m[:, 1].mean(), 4),
                         "이물 5종 mAP50-95": round(m[:5, 0].mean(), 4), "갈변 mAP50-95": round(m[5, 0], 4), "갈변 mAP50": round(m[5, 1], 4)})
            print(" | ".join(str(x) for x in rows[-1].values()), flush=True)
    with open(ROOT / "reports/test_by_label_version_v10.csv", "w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, rows[0])
        w.writeheader(), w.writerows(rows)


if __name__ == "__main__":
    {"run": run, "table": table, "labels": labels}[sys.argv[1]]()
