"""이물 검출 정리 문서(docs/reference/이물검출성능정리)의 그래프. 저장한 채점표와 라벨만 읽는다 (모델 실행 없음).

    .venv/bin/python scripts/72_plot_foreign_objects_v10.py   → docs/images/foreign_object_summary.png
"""
import csv
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
from matplotlib import font_manager  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
CLS = ["플라스틱", "파/고추", "잎/종이", "벌레", "나뭇가지"]
INK, SUB, BLUE, ORANGE = "#191919", "#666666", "#257de0", "#f47230"


def main():
    for f in ("/mnt/c/Windows/Fonts/malgun.ttf", "/usr/share/fonts/truetype/nanum/NanumGothic.ttf"):
        if Path(f).is_file():
            font_manager.fontManager.addfont(f)
            plt.rcParams["font.family"] = font_manager.FontProperties(fname=f).get_name()
            break
    plt.rcParams["axes.unicode_minus"] = False
    read = lambda n: list(csv.DictReader(open(ROOT / "reports" / n, encoding="utf-8-sig")))  # noqa: E731
    obj = {r["모델"]: r for r in read("foreign_object_comparison_v10.csv") if r["구간"] == "test"}
    brown = {r["모델"]: r for r in read("test_by_label_version_v10.csv") if r["Test 라벨"].startswith("v8")}
    names = [("exp050 (이전 Final)", "exp050 (이전 Final)", "이전 최종 exp050", ORANGE),
             ("최종 모델 ens_v10_2 (갈변 전담 포함 12개)", "최종 모델 ens_v10_2", "최종 모델 ens_v10_2", BLUE)]
    small = {}
    for s in ("train", "val", "test"):
        w = [max(float(r[3]) * 4848, float(r[4]) * 2704) for f in (ROOT / f"data/yolo_v10/labels/{s}").glob("*.txt")
             for r in (x.split() for x in f.read_text(encoding="utf-8").splitlines()) if r and r[0] == "2"]
        small[s.capitalize()] = (sum(v < 60 for v in w), len(w))

    fig, (a, b) = plt.subplots(1, 2, figsize=(12, 4.8), dpi=150, gridspec_kw={"width_ratios": [2.3, 1], "wspace": 0.22})
    for i, (k1, k2, label, color) in enumerate(names):
        v = [100 * float(obj[k1][c]) for c in CLS] + [100 * float(brown[k2]["갈변 mAP50-95"])]
        y = [j + (i - 0.5) * 0.36 for j in range(6)]
        a.barh(y, v, 0.32, color=color, label=label)
        for p, q in zip(y, v):
            a.text(q + 1, p, f"{q:.1f}", va="center", fontsize=9, color=INK)
    a.set_yticks(range(6), CLS + ["갈변"])
    a.invert_yaxis()
    a.set_xlim(0, 108)
    a.set_xticks(range(0, 101, 25))
    a.set_title("Class 별 Test mAP50-95 (%)", loc="left", fontsize=12, color=INK, pad=28)
    a.legend(loc="lower left", bbox_to_anchor=(-0.01, 1.0), ncol=2, frameon=False, fontsize=9, labelcolor=SUB, borderaxespad=0.1)
    pct = [100 * n / t for n, t in small.values()]
    b.bar(range(3), pct, 0.45, color=BLUE)
    for i, ((n, t), p) in enumerate(zip(small.values(), pct)):
        b.text(i, p + 0.7, f"{n}/{t}", ha="center", fontsize=10, color=INK)
    b.set_xticks(range(3), small)
    b.set_ylim(0, 32)
    b.set_title("60px 미만 나뭇가지의 비율 (%)", loc="left", fontsize=12, color=INK, pad=28)
    for x, grid in ((a, "x"), (b, "y")):
        x.grid(axis=grid, color="#e6e6e6", lw=0.8)
        x.set_axisbelow(True)
        x.tick_params(colors=SUB, length=0)
        for s in x.spines.values():
            s.set_visible(False)
    a.tick_params(axis="y", labelcolor=INK, labelsize=10)
    b.tick_params(axis="x", labelcolor=INK, labelsize=10)
    fig.savefig(ROOT.parents[1] / "docs/images/foreign_object_summary.png", bbox_inches="tight", facecolor="white")


if __name__ == "__main__":
    main()
