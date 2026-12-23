"""재검수한 Test 갈변 라벨로 최종 모델을 다시 채점한다 (참고 점수, 공식 점수는 그대로).

    .venv/bin/python scripts/66_rescore_test_browning_v10.py
규칙: reports/06_browning/test_review_v10/README.md. 애매한 곳은 라벨에서 빼고, 그 위의 모델 표시도 세지 않는다.
"""
import csv
import importlib.util
import os
import pickle
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
os.chdir(ROOT)
import numpy as np  # noqa: E402
import torch  # noqa: E402
from torchvision.ops import box_iou  # noqa: E402

R = ROOT / "reports/06_browning/test_review_v10"
OTHERS = [0.9250, 0.9385, 0.6519, 0.9190, 0.9294]  # 갈변 외 5개 Class (reports/test_model_comparison_v10.csv)
s = importlib.util.spec_from_file_location("b56", ROOT / "scripts/56_browning_search_v10.py")
b56 = importlib.util.module_from_spec(s)
s.loader.exec_module(b56)
T = pickle.load(open(ROOT / "data/yolo_v10_cache/final_test_v10.pkl", "rb"))
I = list(csv.DictReader(open(R / "items.csv", encoding="utf-8-sig")))
A = np.array([list(r.values())[1:] for r in csv.DictReader(open(R / "answers.csv", encoding="utf-8-sig"))])
SRC = np.array([r["source"] for r in I])
iou = lambda a, b: box_iou(torch.tensor(np.asarray(a, float).reshape(-1, 4)), torch.tensor(np.asarray(b, float).reshape(-1, 4))).numpy()  # noqa: E731


def vote(ans, need):
    y, n = (ans == "갈변").sum(1), (ans == "아님").sum(1)
    return np.where(y >= need, 1, np.where(n >= need, 0, -1))


def score(name, v):
    """v: 후보마다 1 라벨 · 0 아님 · -1 애매"""
    P, G, tp, fp = [], [], 0, 0
    for stem, b, c, k, _, _ in T:
        q, p = b[k == 5].astype(np.float32), c[k == 5]
        box = lambda t: np.array([[float(r[z]) for z in ("x1", "y1", "x2", "y2")] for r, a in zip(I, v) if r["stem"] == stem and a == t], np.float32).reshape(-1, 4)  # noqa: E731
        g, ig = box(1), box(-1)
        if len(ig) and len(q):
            drop = (iou(q, ig).max(1) > 0.1) & ((iou(q, g).max(1) if len(g) else np.zeros(len(q))) < 0.5)
            q, p = q[~drop], p[~drop]
        m = p >= 0.35
        t = int((iou(g, q[m]).max(1) >= 0.5).sum()) if len(g) and m.any() else 0
        tp, fp = tp + t, fp + int(m.sum()) - t
        P.append((q, p)), G.append(g)
    a, n = b56.ap(b56.hits(P, G), P, G), sum(map(len, G))
    row = {"기준": name, "갈변 라벨": n, "찾음": tp, "찾은 비율": tp / n, "틀린 표시": fp, "맞은 표시 비율": tp / max(tp + fp, 1), "갈변 mAP50-95": a[0], "갈변 mAP50": a[1], "전체 mAP50-95": (sum(OTHERS) + a[0]) / 6}
    print(" | ".join(f"{k} {round(float(x), 3) if isinstance(x, (float, np.floating)) else x}" for k, x in row.items()))
    return {k: round(float(x), 4) if isinstance(x, (float, np.floating)) else x for k, x in row.items()}


if __name__ == "__main__":
    v = vote(A, 3)
    rows = [score("원래 라벨 (공식)", (SRC == "label").astype(int)), score("5명 중 3명 이상 (주 결과)", v), score("5명 모두 같은 답", vote(A, 5)),
            score("결과를 본 1명 빼고 4명 중 3명", vote(A[:, 1:], 3)), score("3명 이상 · 모델만 표시한 곳은 애매로", np.where((SRC == "model") & (v == 1), -1, v))]
    with open(R / "rescore.csv", "w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, rows[0])
        w.writeheader(), w.writerows(rows)
    for t in ("label", "ambiguous", "model"):
        print(t, {n: int((v[SRC == t] == z).sum()) for z, n in ((1, "갈변"), (0, "아님"), (-1, "애매"))}, "사람별 갈변 비율", [round(float((A[SRC == t, j] == "갈변").mean()), 2) for j in range(5)])
    print("5명 모두 같은 답 %.0f%%" % (100 * np.mean([len(set(r)) == 1 for r in A])), "| 두 사람씩 같은 답", [[round(float((A[:, i] == A[:, j]).mean()), 2) for j in range(5)] for i in range(5)])
