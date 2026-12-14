"""docs/*.md 의 코드 링크 줄 번호를 실제 코드에 맞춘다.

링크 형식 (제목 칸에 찾을 코드를 적는다):
    [api_views.py:190](../drf/kimchi/api_views.py#L190 "InspectionCreateView > def post")

- 제목의 글자를 파일에서 찾아 그 줄 번호로 `:190` 과 `#L190` 을 고친다.
- `A > B` 는 A 가 나온 줄 다음에서 처음 나오는 B 를 찾는다 (클래스 안의 메서드 등).
- 찾지 못하면 오류로 알려 준다. 함수 이름이 바뀌었거나 지워졌다는 뜻이다.

사용:
    python scripts/update_doc_links.py           # 줄 번호를 고쳐 저장
    python scripts/update_doc_links.py --check   # 고치지 않고, 틀리거나 못 찾은 링크가 있으면 실패 (exit 1)
"""
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DOCS = ROOT / "docs"
# 제목(따옴표 안)에 \" 처럼 이스케이프한 따옴표가 있어도 링크 하나로 읽는다 (예: "path(\"signup/\"")
LINK = re.compile(r'\[([^\]\n]*?):(\d+)\]\((\.\./[^)#\s]+)#L(\d+) "((?:[^"\\]|\\.)+)"\)')


def find_line(path: Path, query: str):
    lines = path.read_text(encoding="utf-8").splitlines()
    start = 0
    for part in [p.strip() for p in query.split(">")]:
        for i in range(start, len(lines)):
            if part in lines[i]:
                start = i
                break
        else:
            return None
        start += 1
    return start  # 1부터 세는 줄 번호


def main(check: bool) -> int:
    problems, changed_files, total = [], 0, 0
    for md in sorted(DOCS.rglob("*.md")):
        text = md.read_text(encoding="utf-8")

        def fix(m):
            nonlocal total
            total += 1
            label, _, rel, _, query = m.groups()
            target = (md.parent / rel).resolve()
            where = f"{md.relative_to(ROOT)}: {rel} \"{query}\""
            if not target.is_file():
                problems.append(f"파일 없음 — {where}")
                return m.group(0)
            line = find_line(target, query.replace('\\"', '"'))
            if line is None:
                problems.append(f"코드 못 찾음 — {where}")
                return m.group(0)
            new = f'[{label}:{line}]({rel}#L{line} "{query}")'
            if check and new != m.group(0):
                problems.append(f"줄 번호 다름 ({m.group(2)} → {line}) — {where}")
            return new

        new_text = LINK.sub(fix, text)
        if not check and new_text != text:
            md.write_text(new_text, encoding="utf-8")
            changed_files += 1

    print(f"코드 링크 {total}개 확인" + ("" if check else f", 고친 파일 {changed_files}개"))
    for p in problems:
        print(" -", p)
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main("--check" in sys.argv))
