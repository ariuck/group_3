"""git merge 중 충돌 난 결과 CSV 를 합친다: 양쪽 행을 모두 남기고, 같은 행에 다른 값이 있으면 멈춘다.

    git merge origin/main                                   # 충돌 발생
    python3 ai/subject8/scripts/32_merge_results_csv.py      # 충돌 난 결과 CSV 만 합치고 git add
"""
import csv
import io
import subprocess
import sys

VALUES = {"precision", "recall", "map50", "map50_95", "ms_per_image", "images", "instances"}


def git(*args):
    return subprocess.run(["git", *args], capture_output=True, check=True).stdout.decode("utf-8-sig")


def main():
    top = git("rev-parse", "--show-toplevel").strip()
    files = [f for f in git("-C", top, "-c", "core.quotepath=off", "diff", "--name-only", "--diff-filter=U").splitlines()
             if f.startswith("ai/subject8/reports/") and f.endswith("_metrics.csv")]
    if not files:
        print("충돌 난 결과 CSV 가 없습니다.")
    for f in files:
        sides = [list(csv.DictReader(io.StringIO(git("-C", top, "show", f":{n}:{f}"), newline=""))) for n in (2, 3)]
        if not all(sides) or list(sides[0][0]) != list(sides[1][0]):
            sys.exit(f"{f}: 칸 이름이 다릅니다. 직접 확인하세요.")
        fields = list(sides[0][0])
        keys = [c for c in fields if c not in VALUES]
        merged = {}
        for r in sides[0] + sides[1]:
            k = tuple(r[c] for c in keys)
            if merged.setdefault(k, r) != r:
                sys.exit(f"{f}: 같은 실험에 다른 값이 있습니다 {k}. 어느 값이 맞는지 담당자끼리 확인하세요.")
        with open(f"{top}/{f}", "w", encoding="utf-8", newline="") as out:
            w = csv.DictWriter(out, fieldnames=fields)
            w.writeheader()
            w.writerows(merged.values())
        subprocess.run(["git", "-C", top, "add", "--", f], check=True)
        print(f"{f}: 내 쪽 {len(sides[0])}행 + 상대 {len(sides[1])}행 → {len(merged)}행")
    left = git("-C", top, "-c", "core.quotepath=off", "diff", "--name-only", "--diff-filter=U").split("\n")
    print("직접 풀 파일:", ", ".join(x for x in left if x) or "없음 → git commit 하면 끝")


if __name__ == "__main__":
    main()
