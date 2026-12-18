"""kimchi_v6 실험 결과 요약 보고서 (Val 104장) — 조건별 seed 평균 · 추론 방식 비교.

    .venv/bin/python scripts/28_summarize_v6.py

읽는 것: reports/06_browning/val_class_metrics.csv (학습 실험) · val_infer_metrics.csv (TTA · 앙상블)
        · val_merge_metrics.csv (결합 채점, 있으면) · val_photo_metrics.csv (사진 단위)
        · val_fusion_metrics.csv (가중치 평균 · WBF, 29_fuse_models_v6.py)
쓰는 것: reports/06_browning/v6_results_summary.md
"""
import csv
import os
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
os.chdir(ROOT)
R = ROOT / "reports" / "06_browning"
OUT = R / "v6_results_summary.md"

# (조건, 담당, 실행 이름 앞부분 목록, 판단)
GROUPS = [
    ("B (기준선)", "강동연 · 김동훈", ["exp066_", "exp067_", "exp068_", "exp077_", "exp078_"], "기준선"),
    ("B + 변형 반점 합성", "강동연 · 지혜성 · 김동훈", ["exp072_", "exp073_", "exp074_", "exp075_", "exp076_"], "갈변 2배 이상, 잎 하락"),
    ("B + 합성 2배 (300장)", "김동훈", ["exp120_"], "seed 1개"),
    ("B + 합성 절반 (75장)", "지혜성", ["exp182_"], "이점 없음"),
    ("B + 합성, 80 epoch", "지혜성", ["exp183_", "exp188_", "exp189_"], "50 epoch 와 차이 없음"),
    ("B + 합성, imgsz 2880", "지혜성", ["exp186_", "exp187_"], "이점 없음, 학습 1.6배"),
    ("B + 합성 + scale 0.25 · cos_lr", "손상우", ["exp164_"], "소폭 하락"),
    ("B + 합성 + 분류 손실 cls 1.0", "손상우", ["exp165_", "exp166_"], "평균은 기본과 비슷, 잎 흔들림"),
    ("B + 합성(배추 없는 사진 제외) + 이물 오려 붙이기", "김석범", ["exp200_", "exp201_", "exp202_"], "seed 차이 범위"),
    ("B + 합성 → 실제 사진 10 epoch 마무리", "강동연", ["exp100_", "exp101_", "exp102_", "exp103_", "exp104_"], "잎 회복, 갈변 Recall 하락"),
    ("B + 합성 → 실제 + 합성 50장 마무리", "강동연", ["exp105_", "exp106_", "exp107_", "exp108_", "exp109_"], "단일 학습 조건 중 가장 균형"),
    ("위 + box 손실 10", "강동연", ["exp110_", "exp111_", "exp112_", "exp113_", "exp114_"], "seed 차이 범위"),
    ("위 + 갈변 분류 손실 가중치 3", "강동연", ["exp115_", "exp116_", "exp117_", "exp118_", "exp119_"], "기각"),
    ("실제 + 합성 50장 마무리 + 작은 박스 NWD 손실", "지혜성", ["exp190_", "exp191_", "exp192_"], "이점 없음"),
    ("실제 + 합성 50장 마무리 + 정상 사진 20장", "지혜성", ["exp193_", "exp194_", "exp195_"], "mAP 이점 없음"),
    ("exp050 에서 이어 학습 + 합성", "지혜성", ["exp180_", "exp181_"], "이점 없음"),
    ("P2 검출층 + 합성", "이후영", ["exp069_", "exp070_", "exp071_"], "기각"),
    ("P2 검출층만", "이후영", ["exp140_"], "기각 (하락 원인 = P2)"),
    ("P2 + COCO 시프트 넥 이식 + 합성", "손상우", ["exp160_", "exp162_", "exp163_"], "B 보다 낮음"),
    ("서비스 모델 exp050 (v5 학습)", "—", ["exp050_"], "현재 서비스"),
]


# 위 표를 보고 사람이 쓴 결론. 숫자가 바뀌면 같이 고친다.
CONCLUSION = """## 4. 결론과 다음 단계 (2026-12-17 지혜성 정리, 팀 확인 필요)

**결론**

- 갈변을 올린 것은 **변형 반점 합성**이다. B 0.133 → 0.301 (5-seed). 대신 잎/종이가 0.882 → 0.829 로 떨어진다.
- 합성 위에 얹은 단일 학습 변형 (합성 양 · 80 epoch · imgsz 2880 · 손실 가중치 · 마무리 학습) 은 전체 0.759~0.775 에 모여 있어
  seed 차이(같은 조건 안에서 약 ±0.01)보다 크지 않다.
- 마무리 학습(exp100~114)은 잎 하락을 되돌린다 (0.829 → 0.85~0.86). 학습 한 번으로 끝내는 조건 중에는 **실제 + 합성 50장 마무리 (exp105~109 조건)** 가 가장 균형.
- **가중치 평균** (김석범): 마무리 모델 3개의 가중치를 평균한 모델 1개가 5-seed 평균 전체 0.780 · 갈변 0.303 (B 대비 +0.027).
  속도가 단일과 같아 단일 모델 1순위 후보다.
- P2 검출층 방향 (exp069~071 · 140 · 160~163) 은 모두 B 보다 낮아 제외.
- 여러 모델을 모은 **앙상블**이 가장 높다. exp105~114 10개 앙상블 전체 0.800 · 갈변 0.366 (B 대비 +0.047).
  다만 추론 시간이 모델 수에 비례한다 (단일 약 112 ms/장 → 3개 260 · 5개 406 · 10개 777).
  평균 모델 3개 + WBF (김석범) 는 0.800 · 갈변 0.341 로 3개만으로 전체가 비슷하다. 단 다른 seed 묶음은 0.794 이고,
  WBF 는 신뢰도가 낮아져 판정 기준 0.50 을 다시 정해야 한다.

**더 돌릴 실험**

- 단일 학습 변형은 더 돌려도 seed 차이 안에서 움직일 가능성이 크다. 설정만 바꾸는 실험은 권하지 않는다.
- 작은 박스 NWD 손실(exp190~192) · 정상 사진 추가(exp193~195) 도 같은 seed 기준(exp105~107)보다 전체 · 갈변 모두 낮거나 비슷했다.
- 갈변 전담 타일 모델(exp196~198, 원본 크기 1408 조각) 은 확신도 0.50 에서 갈변을 3개 모델 합 14 → 33개(45개 중) 찾지만 오검출도 16 → 116.
  mAP 는 전체 0.768 → 0.765 · 갈변 0.303 → 0.286 로 이점 없음 (`val_browning_tile_metrics.csv`, 보정 전 라벨).
- 대량 합성 전담 모델(exp220, seed 42 하나) 은 갈변 15개 중 13개를 찾고 오검출은 24건. 같은 seed exp198 은 10개 · 50건. 갈변만 바꿔 넣으면 전체 0.781 → 0.789 · 갈변 0.343 → 0.392 (exp107 대비). 3-seed 확인 전이라 채택 판정은 하지 않음.
- **라벨 누락 의심**: 전담 모델 3개가 모두 갈변이라고 한 "오검출" 중 다수가 실제 갈변으로 보인다. 후보 Val 30곳 · Train 91곳을
  `label_candidates_v6.csv` 에 모았다. 사람이 판정해 kimchi_v7 라벨에 반영했다 (`docs/project/kimchi_v7_labels.md`, 재채점 `val_v7_metrics.csv`).
- kimchi_v7 3-seed 재학습 결과는 `docs/project/kimchi_v7_labels.md` 9절.
- exp184 · 185 (합성 75장) 는 exp182 에서 이점이 없어 취소를 제안한다. exp120 (합성 2배) 은 seed 1개뿐이라 판단 보류.

**최종 결정에 필요한 것**

1. 서비스(Docker ai-server) 에서 추론 시간 실측: 단일 · 앙상블 3개 · 5개. 검사 1건 허용 시간과 비교.
2. 최종 조건 결정: (가) 단일 = 가중치 평균, (나) 모델 3개 앙상블 (NMS 0.787 · WBF 0.794~0.800), (다) 앙상블 5~10개.
3. 최종 재학습 (`--refit`, Train + Val 763장): 앙상블이면 모델 수만큼 필요하다 (1개 약 2.5 시간, GPU 1대 기준 3개 약 8 시간).
   가중치 평균은 모델 1개를 만드는 데도 마무리 학습이 3번 필요하다.
4. Test 81장 1회 평가 → 서비스 모델 exp050 교체 → Bridge 56장 장비 연동 시험 → 09 보고서 반영.
"""


def load(path):
    p = R / path
    return list(csv.DictReader(p.open(encoding="utf-8-sig"))) if p.is_file() else []


def per_run(rows):
    d = defaultdict(dict)
    for r in rows:
        d[r["run"]][r["class_name"]] = r
    return d


def f(x):
    return float(x) if x not in ("", None) else None


def mean(v):
    v = [x for x in v if x is not None]
    return sum(v) / len(v) if v else None


def fmt(x, d=3):
    return "—" if x is None else f"{x:.{d}f}"


def main():
    runs = per_run(load("val_class_metrics.csv"))
    base = None
    lines = ["# kimchi_v6 실험 결과 요약 (Val 104장)", "",
             "> 자동 생성: `scripts/28_summarize_v6.py`. 지표는 mAP50-95 (전체 · 잎/종이 · 갈변), 갈변 R 은 갈변 Recall.",
             "> 여러 seed 를 돌린 조건은 평균. Test 81장 · Bridge 56장은 쓰지 않았다.", "",
             "## 1. 학습 조건별 결과", "",
             "| 조건 | 담당 | 실행 | 전체 | 잎/종이 | 갈변 | 갈변 R | B 대비 전체 | 판단 |",
             "|---|---|---|---|---|---|---|---|---|"]
    table = []
    for name, who, prefixes, verdict in GROUPS:
        members = [r for r in runs if any(r.startswith(p) for p in prefixes)]
        members = [r for r in members if "all" in runs[r]]
        if not members:
            continue
        m = {k: mean([f(runs[r].get(c, {}).get(col)) for r in members])
             for k, c, col in [("all", "all", "map50_95"), ("leaf", "leaf_paper", "map50_95"),
                               ("br", "disease_browning", "map50_95"), ("brR", "disease_browning", "recall")]}
        if name.startswith("B (기준선)"):
            base = m["all"]
        table.append((name, who, len(members), m, verdict))
    for name, who, n, m, verdict in table:
        diff = "—" if base is None else f"{m['all'] - base:+.3f}"
        lines.append(f"| {name} | {who} | {n} | {fmt(m['all'])} | {fmt(m['leaf'])} | {fmt(m['br'])} | {fmt(m['brR'])} | {diff} | {verdict} |")
    lines += ["", "채택 기준: B 대비 전체 mAP50-95 +0.02 이상 (seed 여러 개 평균).", ""]

    lines += ["## 2. 추론 방식 (학습 없음)", "",
              "| 방식 | 전체 | 잎/종이 | 갈변 | 갈변 R | ms/장 |", "|---|---|---|---|---|---|"]
    merge = load("val_merge_metrics.csv")
    # 25_eval_class_merge_v6.py 결과: mode b · c · mix(결합) · mix_tile(결합+타일), 같은 seed 짝 5개 → 짝 평균
    for mode, label in [("mix", "결합 (갈변 = B+합성, 나머지 = B, 5쌍 평균)"), ("mix_tile", "결합 + 타일 추론 (5쌍 평균)")]:
        sel = [r for r in merge if r["mode"] == mode]
        if not sel:
            continue
        col = lambda c, k: mean([f(r[k]) for r in sel if r["class_name"] == c])
        ms = mean([f(r["ms_per_image"]) for r in sel if r["class_name"] == "all"])
        lines.append(f"| {label} | {fmt(col('all', 'map50_95'))} | {fmt(col('leaf_paper', 'map50_95'))} | "
                     f"{fmt(col('disease_browning', 'map50_95'))} | {fmt(col('disease_browning', 'recall'))} | {fmt(ms, 0)} (강동연 PC) |")
    infer = per_run(load("val_infer_metrics.csv"))
    for k, v in infer.items():
        if "all" not in v or k == "ens[exp074]":
            continue
        lines.append(f"| {k} | {fmt(f(v['all']['map50_95']))} | {fmt(f(v.get('leaf_paper', {}).get('map50_95')))} | "
                     f"{fmt(f(v.get('disease_browning', {}).get('map50_95')))} | {fmt(f(v.get('disease_browning', {}).get('recall')))} | "
                     f"{v['all'].get('ms_per_image', '')} |")
    # 29_fuse_models_v6.py 결과 (김석범): soup3 단독은 5-seed 평균 한 줄, 나머지는 묶음마다 한 줄
    fusion = defaultdict(dict)
    for r in load("val_fusion_metrics.csv"):
        fusion[(r["models"], r["method"])][r["class_name"]] = r
    soups = [v for (models, method), v in fusion.items() if method == "single" and models.startswith("soup3_")]
    entries = [(f"가중치 평균 exp100 · 105 · 110 계열 (모델 1개, {len(soups)}-seed 평균)", soups)] if soups else []
    entries += [(f"{method}[{'+'.join(x.split('_v6_')[0] + ('_' + x.split('_')[-1] if x.startswith('soup3') else '') for x in models.split('+'))}]", [v])
                for (models, method), v in fusion.items() if method != "single"]
    for label, vs in entries:
        col = lambda c, k: mean([f(v[c][k]) for v in vs])
        lines.append(f"| {label} | {fmt(col('all', 'map50_95'))} | {fmt(col('leaf_paper', 'map50_95'))} | "
                     f"{fmt(col('disease_browning', 'map50_95'))} | {fmt(col('disease_browning', 'recall'))} | "
                     f"{fmt(col('all', 'ms_per_image'), 0)} (김석범 PC) |")
    lines += ["", "soup3 = 같은 seed 의 마무리 모델 3개(exp100 · 105 · 110 계열)를 가중치 평균한 모델. 채점한 PC 와 코드가 다른 줄은 ms/장을 바로 비교하지 않는다."]
    lines += ["", "단일 모델은 같은 PC 에서 약 112 ms/장 (exp074, 같은 방식으로 잼). 앙상블 묶음은 실험 조건 단위로 정했다 (Val 을 보고 모델을 골라 넣지 않음).", ""]

    photo = load("val_photo_metrics.csv")
    if photo:
        lines += ["## 3. 사진 단위 판정 (conf 0.50, 서비스 판정 기준)", "",
                  "Val 104장은 모두 이물 사진이라 NG 판정 정확도는 참고용이다. Class 정확도 = 그 Class 가 있는 사진은 찾고 없는 사진에서는 띄우지 않은 비율.", "",
                  "| 모델 | Class 평균 | 완전 일치 | 갈변 정확도 | 갈변 찾음 | 갈변 오검출 |", "|---|---|---|---|---|---|"]
        for r in photo:
            lines.append(f"| {r['run']} | {float(r['class_presence_acc_mean']):.1%} | {float(r['exact_match']):.1%} | "
                         f"{float(r['disease_browning_acc']):.1%} | {r['disease_browning_found']} | {r['disease_browning_false']} |")
        lines.append("")
    lines += CONCLUSION.splitlines()
    OUT.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print("→", OUT.relative_to(ROOT))


if __name__ == "__main__":
    main()
