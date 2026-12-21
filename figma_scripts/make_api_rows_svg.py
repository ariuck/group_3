"""API 명세 표(Figma 548:1549)에 넣을 A-03 · I-07 행 2개를 붙여넣기용 SVG 로 만든다.

좌표 · 크기는 같은 표의 A-02 · I-06 행(메타데이터)과 같게 맞췄다: 행 폭 2181.4 · 높이 94.2,
열 시작 x = ID 7.4 · 기능 69.4 · Method 220.6 · 엔드포인트 290 · 기능 ID 637 · 화면 ID 713.9 ·
View 837.8 · 테이블 1160.1 · 권한 1395.6 · 입력→결과 1474.9 (표 왼쪽 끝 x 49.6 기준).
색은 팀 문서 규칙 (메타데이터에 색이 없어 기존 행과 조금 다를 수 있음).

  python3 figma_scripts/make_api_rows_svg.py  →  figma_scripts/api_rows_A03_I07.svg
"""
from pathlib import Path
from xml.sax.saxutils import escape

OUT = Path(__file__).with_name("api_rows_A03_I07.svg")
SANS, MONO = "Noto Sans KR", "Roboto Mono"
ROW_W, ROW_H, GAP = 2181.4, 94.2, 80
PERM = {"공개": "#F3F4F6", "작업자": "#DBEAFE", "관리자": "#EDE9FE"}

ROWS = [
    dict(id="A-03", name="토큰 재발급", method="POST", path="/api/v1/auth/token/refresh/", fid="F-002", scr="공통 (api.js)",
         view="api_views.py · SafeTokenRefreshView.post", tables=["R: User (활성 · 반려 확인)", "R: token_blacklist"], perm="공개",
         io=["refresh → 200 access (Access 30분 · Refresh 12시간)",
             "401 token_not_valid: 만료 · 위조 · 로그아웃(블랙리스트) · 비활성 · 반려"],
         example='응답 200 {"access": "<새 JWT>"}   · api.js: 업무 API 가 401 이면 한 번만 재발급 → 같은 요청 다시 보냄, 실패하면 /login/?expired=1'),
    dict(id="I-07", name="검사 사진 조회", method="GET", path="/api/v1/events/{event_id}/image/", fid="F-003", scr="SCR-03",
         view="api_views.py · EventImageView.get", tables=["R: InferenceEvent · InspectionJob", "(input_ref 사진 파일)"], perm="작업자",
         io=["→ 200 사진 원본 바이트 (image/jpeg · png · webp · bmp, no-store)",
             "403 NOT_ASSIGNED_LINE · 404 IMAGE_NOT_FOUND"],
         example='응답 404 {"code": "IMAGE_NOT_FOUND", "message": "저장된 검사 사진이 없습니다."}   · 200 은 JSON 이 아닌 사진 바이트 — SCR-03 캔버스에 BBox 와 함께 표시'),
]

els = []


def text(x, y, s, size, color, bold=False, mono=False, anchor="start"):
    fam = MONO if mono else SANS
    w = ' font-weight="700"' if bold else ""
    a = f' text-anchor="{anchor}"' if anchor != "start" else ""
    els.append(f'<text x="{x:.1f}" y="{y + size * 0.88:.1f}" font-family="{fam}" font-size="{size}"{w} fill="{color}"{a}>{escape(s)}</text>')


def rect(x, y, w, h, fill, r=0, name=None):
    i = f' id="{escape(name)}"' if name else ""
    els.append(f'<rect{i} x="{x:.1f}" y="{y:.1f}" width="{w:.1f}" height="{h:.1f}" rx="{r}" fill="{fill}"/>')


for k, row in enumerate(ROWS):
    y = k * (ROW_H + GAP)
    rect(0, y, ROW_W, ROW_H, "#FFFFFF", name=f"{row['id']} 행")
    text(7.4, y + 9.5, row["id"], 13, "#2563EB", bold=True, mono=True)
    text(69.4, y + 9.0, row["name"], 13, "#1F2328", bold=True)
    rect(220.6, y + 8.7, 54.5, 21.1, "#F3F4F6", 4)
    text(220.6 + 54.5 / 2, y + 12.0, row["method"], 12, "#1F2328", bold=True, mono=True, anchor="middle")
    text(289.9, y + 10.0, row["path"], 13, "#1F2328", mono=True)
    text(637.0, y + 10.0, row["fid"], 13, "#4B5563", mono=True)
    text(713.9, y + 10.5, row["scr"], 12, "#4B5563")
    text(837.8, y + 11.0, row["view"], 12, "#4B5563", mono=True)
    for i, t in enumerate(row["tables"]):
        text(1160.1, y + 11.0 + i * 17.3, t, 12, "#4B5563")
    pw = 47.1 if len(row["perm"]) == 2 else 60.7
    rect(1395.6, y + 7.5, pw, 22.3, PERM[row["perm"]], 4)
    text(1395.6 + pw / 2, y + 11.0, row["perm"], 12, "#374151", bold=True, anchor="middle")
    for i, t in enumerate(row["io"]):
        text(1474.9, y + 10.0 + i * 19.8, t, 13, "#4B5563")
    rect(66.9, y + 52.1, 2104.5, 29.7, "#F9FAFB", 4)
    text(79.3, y + 58.5, row["example"], 12, "#6B7280", mono=True)
    els.append(f'<line x1="0" y1="{y + ROW_H:.1f}" x2="{ROW_W}" y2="{y + ROW_H:.1f}" stroke="#E5E7EB" stroke-width="1"/>')

H = len(ROWS) * ROW_H + (len(ROWS) - 1) * GAP
svg = (f'<svg xmlns="http://www.w3.org/2000/svg" width="{ROW_W}" height="{H:.1f}" viewBox="0 0 {ROW_W} {H:.1f}">\n'
       + "\n".join(els) + "\n</svg>\n")
OUT.write_text(svg, encoding="utf-8")
print(OUT, f"{ROW_W}x{H:.1f}", f"{len(els)} elements")
