"""Val 갈변 라벨 보정 (2026-12-17 지혜성 확인) 과 보정 전 · 후 재채점.

    .venv/bin/python scripts/34_relabel_val_v6.py apply      # 원본 백업 후 3곳 추가 (data/yolo · data/yolo_v6 두 곳)
    .venv/bin/python scripts/34_relabel_val_v6.py restore    # 원본으로 되돌리기
    .venv/bin/python scripts/34_relabel_val_v6.py eval [실행...]   # 보정한 라벨로 채점. 생략하면 v6 전체

추가할 박스는 manifests/val_label_additions_v6.csv (원본 픽셀 좌표). 원본 라벨은 data/label_backup/val_v6_original 에 그대로 둔다.
보정 전 숫자는 val_class_metrics.csv 에서 가져오고 그 파일은 바꾸지 않는다. 전 · 후는 val_relabel_metrics.csv 에 같이 남긴다.
"""
import csv
import filecmp
import importlib.util
import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
W, H = 4848, 2704
VALS = [ROOT / "data" / d / "labels" / "val" for d in ("yolo", "yolo_v6")]
BACKUP = ROOT / "data" / "label_backup" / "val_v6_original"
ADD = ROOT / "manifests" / "val_label_additions_v6.csv"
BEFORE = ROOT / "reports" / "06_browning" / "val_class_metrics.csv"
OUT = ROOT / "reports" / "06_browning" / "val_relabel_metrics.csv"


def additions():
    """사진 → 추가할 라벨 줄"""
    out = {}
    with ADD.open(encoding="utf-8-sig") as f:
        for r in csv.DictReader(f):
            x1, y1, x2, y2 = (float(r[k]) for k in ("x1", "y1", "x2", "y2"))
            out.setdefault(r["stem"], []).append(
                f"{r['class_id']} {(x1 + x2) / 2 / W:.10f} {(y1 + y2) / 2 / H:.10f} {(x2 - x1) / W:.10f} {(y2 - y1) / H:.10f}")
    return out


def restore():
    for d in VALS:
        for f in BACKUP.glob("*.txt"):
            shutil.copy2(f, d / f.name)


def apply():
    if not BACKUP.is_dir():
        a, b = VALS
        names = sorted(p.name for p in a.glob("*.txt"))
        if len(names) != 104 or filecmp.cmpfiles(a, b, names, shallow=False)[0] != names:
            sys.exit("두 Val 라벨 폴더가 서로 다릅니다. 확인이 필요합니다.")
        shutil.copytree(a, BACKUP)
    restore()   # 항상 원본에서 다시 시작해 두 번 추가되지 않는다
    for stem, lines in additions().items():
        for d in VALS:
            f = d / f"{stem}.txt"
            f.write_text(f.read_text(encoding="utf-8").rstrip("\n") + "\n" + "\n".join(lines) + "\n", encoding="utf-8")
    print({s: len(v) for s, v in additions().items()}, "추가 · 원본:", BACKUP)


def check():
    for d in VALS:
        for f in BACKUP.glob("*.txt"):
            want = f.read_text(encoding="utf-8").split() + " ".join(additions().get(f.stem, [])).split()
            if (d / f.name).read_text(encoding="utf-8").split() != want:
                sys.exit(f"보정 라벨이 아닙니다: {d / f.name}. 먼저 apply 를 실행하세요.")


def evaluate(runs):
    check()
    spec = importlib.util.spec_from_file_location("ev21", ROOT / "scripts" / "21_eval_val_classes.py")
    ev = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(ev)
    with BEFORE.open(encoding="utf-8") as f:
        before = {(r["run"], r["class_id"]): r for r in csv.DictReader(f)}
    if not runs:
        runs = [r for r in dict.fromkeys(k[0] for k in before) if "_v6_" in r or r.startswith("exp050_")]
    old = []
    if OUT.is_file():
        with OUT.open(encoding="utf-8") as f:
            old = list(csv.DictReader(f))
    cols = ["instances", "precision", "recall", "map50", "map50_95"]
    for i, run in enumerate(runs, 1):
        try:
            ev.registry.find_weight(run)
        except FileNotFoundError:
            print("가중치 없음, 건너뜀:", run, flush=True)
            continue
        rows = []
        for r in ev.eval_run(run):
            b = before[(run, str(r["class_id"]))]
            rows.append({"run": run, "class_id": r["class_id"], "class_name": r["class_name"],
                         **{f"{c}_before": b[c] for c in cols}, **{f"{c}_after": r[c] for c in cols}})
        old = [r for r in old if r["run"] != run] + rows
        with OUT.open("w", encoding="utf-8", newline="") as f:
            w = csv.DictWriter(f, fieldnames=list(rows[0]))
            w.writeheader()
            w.writerows(old)
        g = {str(r["class_id"]): r for r in rows}
        print(f"{i}/{len(runs)} {run} 전체 {g['all']['map50_95_before']} → {g['all']['map50_95_after']} · "
              f"갈변 {g['5']['map50_95_before']} → {g['5']['map50_95_after']}", flush=True)


if __name__ == "__main__":
    cmd = sys.argv[1] if len(sys.argv) > 1 else ""
    if cmd not in ("apply", "restore", "eval"):
        sys.exit(__doc__)
    evaluate(sys.argv[2:]) if cmd == "eval" else {"apply": apply, "restore": restore}[cmd]()
