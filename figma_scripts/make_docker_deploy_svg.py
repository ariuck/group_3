"""12 Docker 배포 구성 프레임을 Figma 붙여넣기용 SVG 로 만든다.

figma_scripts/12_docker_deploy_frame.js 와 같은 내용 · 같은 좌표계 (폭 1600, 여백 80).
Figma 는 클립보드의 SVG 코드를 붙여넣으면 레이어(텍스트 · 사각형 · 벡터)로 바꾼다.
글자 폭은 Noto Sans KR 로 재서 줄바꿈한다 (없으면 대략값).

  python3 figma_scripts/make_docker_deploy_svg.py  →  figma_scripts/12_docker_deploy_frame.svg
"""
from pathlib import Path
from xml.sax.saxutils import escape

OUT = Path(__file__).with_name("12_docker_deploy_frame.svg")
SANS, MONO = "Noto Sans KR", "Roboto Mono"

try:
    from PIL import ImageFont
    _FONT_FILE = "/mnt/c/Windows/Fonts/NotoSansKR-VF.ttf"
    _fonts = {}

    def _measure(s, size):
        if size not in _fonts:
            _fonts[size] = ImageFont.truetype(_FONT_FILE, size)
        return _fonts[size].getlength(s)
except Exception:  # Pillow 나 글꼴이 없으면 대략값
    def _measure(s, size):
        return sum(size * (0.95 if ord(c) > 0x2E80 else 0.3 if c == " " else 0.56) for c in s)


def tw(s, size, bold=False, mono=False):
    if mono:
        return sum(size * (0.95 if ord(c) > 0x2E80 else 0.6) for c in s)
    return _measure(s, size) * (1.05 if bold else 1.0)


def wrap(s, size, width, bold=False, mono=False):
    lines, cur = [], ""
    for word in s.split(" "):
        cand = word if not cur else cur + " " + word
        if tw(cand, size, bold, mono) <= width:
            cur = cand
            continue
        if cur:
            lines.append(cur)
        cur = ""
        for ch in word:  # 한 단어가 칸보다 길면 글자 단위로 자른다
            if tw(cur + ch, size, bold, mono) > width and cur:
                lines.append(cur)
                cur = ""
            cur += ch
    if cur:
        lines.append(cur)
    return lines or [""]


els = []


def text(x, y, s, size=13, color="#4B5563", bold=False, mono=False, anchor="start"):
    """y 는 글자 상자 윗변. 기준선은 y + size*0.88 (Noto Sans KR 대략)."""
    fam = MONO if mono else SANS
    w = ' font-weight="700"' if bold else ""
    a = f' text-anchor="{anchor}"' if anchor != "start" else ""
    els.append(f'<text x="{x:.1f}" y="{y + size * 0.88:.1f}" font-family="{fam}" font-size="{size}"{w} fill="{color}"{a}>{escape(s)}</text>')


def para(x, y, s, size=13, color="#4B5563", width=1440, lh=None, bold=False, mono=False):
    lh = lh or round(size * 1.45)
    lines = wrap(s, size, width, bold, mono)
    for i, ln in enumerate(lines):
        text(x, y + i * lh + (lh - size * 1.2) / 2, ln, size, color, bold, mono)
    return len(lines) * lh


def rect(x, y, w, h, fill="none", stroke=None, sw=1.5, r=0, dash=None, name=None):
    s = f' stroke="{stroke}" stroke-width="{sw}"' if stroke else ""
    d = f' stroke-dasharray="{dash}"' if dash else ""
    i = f' id="{escape(name)}"' if name else ""
    els.append(f'<rect{i} x="{x:.1f}" y="{y:.1f}" width="{w:.1f}" height="{h:.1f}" rx="{r}" fill="{fill}"{s}{d}/>')


def line(x1, y1, x2, y2, color, sw=1):
    els.append(f'<line x1="{x1:.1f}" y1="{y1:.1f}" x2="{x2:.1f}" y2="{y2:.1f}" stroke="{color}" stroke-width="{sw}"/>')


def arrow(pts, color="#374151", dash=False, head=True, sw=1.5):
    pts = [list(p) for p in pts]
    if head:
        (ax, ay), (bx, by) = pts[-2], pts[-1]
        dx = (bx > ax) - (bx < ax)
        dy = (by > ay) - (by < ay)
        L, H = 9, 5
        px, py = -dy, dx
        pts[-1] = [bx - dx * L, by - dy * L]
        tri = f"{bx},{by} {bx - dx * L + px * H},{by - dy * L + py * H} {bx - dx * L - px * H},{by - dy * L - py * H}"
    d = " ".join(("M" if i == 0 else "L") + f"{x:.1f} {y:.1f}" for i, (x, y) in enumerate(pts))
    da = ' stroke-dasharray="5 4"' if dash else ""
    els.append(f'<path d="{d}" fill="none" stroke="{color}" stroke-width="{sw}"{da}/>')
    if head:
        els.append(f'<polygon points="{tri}" fill="{color}"/>')


# ───────────────────────── 머리말 ─────────────────────────
X0, W = 80, 1440
y = 80
text(X0, y, "12 · 서비스 배포 및 운영 — 3조 김치워리어 v1.3 (2026-12-21)", 13, "#2563EB", bold=True)
y += 26
text(X0, y, "Docker Compose 배포 구성 — 컨테이너 7개", 28, "#1F2328", bold=True)
y += 46
y += para(X0, y, "compose.yaml(기본 5개)에 compose.override.yaml(모니터링 2개)이 자동으로 합쳐져 docker compose up 한 번에 "
          "7개가 뜬다. 외부 포트는 모두 127.0.0.1 에만 열린 로컬 통합 · 시연 환경이다. 2026-12-14 7개 모두 정상 기동, E2E 통과.",
          13, "#6B7280", W, 20)
y += 56


def section(no, title, right=None):
    global y
    text(X0, y + 4, no, 13, "#9CA3AF", mono=True)
    text(X0 + 30, y, title, 20, "#1F2328", bold=True)
    if right:
        text(X0 + W, y + 5, right, 13, "#9CA3AF", anchor="end")
    y += 28 + 16


# ───────────────────────── 01 구성도 ─────────────────────────
section("01", "구성도 — 컨테이너 · 포트 · 볼륨", "docker compose up --build -d")
OX, OY = X0, y
K = {"user": ("#F9FAFB", "#D1D5DB"), "app": ("#EFF6FF", "#93C5FD"), "mon": ("#FFF7ED", "#FDBA74"), "alert": ("#F5F3FF", "#C4B5FD")}


def R(x, y_, w, h, stroke, fill, name):
    rect(OX + x, OY + y_, w, h, fill or "none", stroke, 1.5, 14, "6 4", name)


def L(x, y_, s, size=12, color="#6B7280", bold=False, mono=False, width=None):
    if width:
        para(OX + x, OY + y_, s, size, color, width, 16, bold, mono)
    else:
        text(OX + x, OY + y_, s, size, color, bold, mono)


def pill(x, y_, s, exposed):
    w = tw(s, 11, mono=True) + 16
    rect(x, y_, w, 19, "#DBEAFE" if exposed else "#F3F4F6", r=10)
    text(x + 8, y_ + 3, s, 11, "#1D4ED8" if exposed else "#6B7280", bold=True, mono=True)
    return w


def box(x, y_, w, h, kind, title, sub, port=None, exposed=False):
    f, s = K[kind]
    rect(OX + x, OY + y_, w, h, f, s, 1.5, 10, name=title)
    subl = wrap(sub, 12, w - 28)
    ch = 21 + 5 + len(subl) * 17 + (5 + 19 if port else 0)
    cy = OY + y_ + (h - ch) / 2
    text(OX + x + 14, cy + 2, title, 15, "#1F2328", bold=True)
    cy += 26
    for ln in subl:
        text(OX + x + 14, cy + 1, ln, 12, "#4B5563")
        cy += 17
    if port:
        pill(OX + x + 14, cy + 5, port, exposed)


def vol(x, y_, w, h, title, sub=None):
    rect(OX + x, OY + y_, w, h, "#F3F4F6", "#9CA3AF", 1.2, 8, "4 3", "볼륨 " + title)
    ch = 18 + (16 if sub else 0)
    cy = OY + y_ + (h - ch) / 2
    text(OX + x + 12, cy, title, 13, "#374151", bold=True)
    if sub:
        text(OX + x + 12, cy + 19, sub, 11, "#6B7280")


def A(pts, **k):
    arrow([(OX + px, OY + py) for px, py in pts], **k)


R(180, 0, 1080, 650, "#9CA3AF", "#FAFAFA", "Docker 호스트")
L(196, 8, "Docker 호스트 (로컬 · WSL) — 외부 포트는 모두 127.0.0.1 에만 열림", bold=True)
R(200, 30, 700, 490, "#93C5FD", None, "compose.yaml")
R(920, 30, 320, 490, "#FDBA74", None, "compose.override.yaml")
L(460, 496, "compose.yaml · 기본 5개", color="#2563EB", bold=True)
L(934, 496, "compose.override.yaml · 모니터링 2개", color="#C2410C", bold=True)

box(0, 60, 150, 110, "user", "브라우저", "작업자 · 관리자 화면 :8000 · Grafana :3000")
box(230, 60, 200, 110, "app", "django", "kimchi-backend:1.0 · Django + DRF", "127.0.0.1:8000", True)
box(230, 210, 200, 110, "app", "redis", "redis:7-alpine · Celery 작업 큐", "internal 6379")
box(230, 360, 200, 110, "app", "worker", "kimchi-backend:1.0 · Celery -c 4", "internal 9101")
box(470, 60, 200, 110, "app", "postgres", "postgres:17-alpine · kimchi_db", "internal 5432")
box(690, 360, 200, 110, "app", "ai-server", "kimchi-ai:1.0 · FastAPI + YOLO11s exp050", "127.0.0.1:8001", True)
vol(690, 88, 200, 54, "postgres_data", "DB 데이터 보존")
box(950, 60, 230, 120, "mon", "prometheus", "prom/prometheus:v3.5.0 · 5초 수집 · 2일 보존", "127.0.0.1:9090", True)
box(950, 290, 230, 120, "mon", "grafana", "grafana/grafana:12.1.1 · 대시보드 · 알림", "127.0.0.1:3000", True)
box(1290, 315, 150, 80, "alert", "Discord", "kimchi-discord 채널")

L(200, 534, "볼륨 · 바인드 마운트", color="#9CA3AF", bold=True)
vol(230, 560, 236, 64, "media_data · lakehouse_data", "검사 사진 · Mart 파일 (공용)")
vol(690, 560, 200, 64, "final_best.pt (읽기 전용)", "→ /app/models/best.pt")

A([(150, 115), (230, 115)])
A([(430, 115), (470, 115)]); L(434, 120, "ORM", 11)
A([(330, 170), (330, 210)]); L(340, 182, "작업 등록 (job_id)")
A([(330, 320), (330, 360)]); L(340, 332, "작업 꺼냄")
A([(430, 390), (570, 390), (570, 170)]); L(580, 262, "결과 저장")
A([(430, 440), (690, 440)]); L(560, 446, "POST /predict", 11, mono=True)
G = "#9CA3AF"
A([(670, 115), (690, 115)], color=G, head=False, sw=1.2)
A([(330, 470), (330, 560)], color=G, head=False, sw=1.2)
A([(230, 150), (212, 150), (212, 592), (230, 592)], color=G, head=False, sw=1.2)
A([(790, 470), (790, 560)], color=G, head=False, sw=1.2)
OR = "#EA580C"
A([(950, 165), (902, 165)], color=OR, dash=True)
L(950, 190, "← 5초마다 /metrics 수집 (django · worker · ai-server · /pipeline-metrics)", color=OR, width=190)
A([(1150, 290), (1150, 180)], color=OR); L(1158, 228, "PromQL", 11, OR)
A([(1180, 355), (1290, 355)], color="#7C3AED"); L(1190, 336, "Webhook", 11, "#7C3AED")
y = OY + 660 + 16

# 범례
lx = X0


def leg_label(s):
    global lx
    text(lx, y + 2, s, 12, "#6B7280")
    lx += tw(s, 12) + 24


lx += pill(lx, y + 1, "127.0.0.1:8000", True) + 8; leg_label("호스트에 열린 포트")
lx += pill(lx, y + 1, "internal 6379", False) + 8; leg_label("컨테이너끼리만 쓰는 포트")
for color, dash, head, s in (("#374151", False, True, "호출"), (OR, True, True, "지표 수집"), (G, False, False, "볼륨 연결")):
    arrow([(lx, y + 10), (lx + 38, y + 10)], color=color, dash=dash, head=head)
    lx += 46
    leg_label(s)
rect(lx, y + 3, 18, 14, "#F3F4F6", G, 1, 4, "4 3"); lx += 26; leg_label("볼륨 · 바인드 마운트")
y += 21 + 56


# ───────────────────────── 표 ─────────────────────────
def table(cols, rows):
    """cols: (머리글, 폭, 스타일 dict). 스타일 키: mono, bold, color, size."""
    global y
    x = X0
    for h, w, _ in cols:
        text(x, y, h, 12, "#9CA3AF")
        x += w
    y += 18 + 10
    line(X0, y, X0 + W, y, "#384152")
    for row in rows:
        cells, hmax = [], 0
        for (h, w, st), v in zip(cols, row):
            size = st.get("size", 13)
            ls = wrap(v, size, w - 20, st.get("bold", False), st.get("mono", False))
            cells.append(ls)
            hmax = max(hmax, len(ls) * 20)
        x = X0
        for (h, w, st), ls in zip(cols, cells):
            size = st.get("size", 13)
            for i, ln in enumerate(ls):
                text(x, y + 14 + i * 20 + (20 - size * 1.2) / 2, ln, size, st.get("color", "#4B5563"),
                     st.get("bold", False), st.get("mono", False))
            x += w
        y += 14 + hmax + 14
        line(X0, y, X0 + W, y, "#E5E7EB")
    y += 56


SVC = {"mono": True, "bold": True, "color": "#2563EB"}
MON = {"mono": True, "size": 12}
section("02", "컨테이너 7개", "기본 5개 + 모니터링 2개 · 모두 restart: unless-stopped")
table([("서비스", 140, SVC), ("이미지 · 빌드", 360, {}), ("포트", 170, MON), ("역할", 450, {}), ("헬스체크 · 시작 순서", 320, {})], [
    ("postgres", "postgres:17-alpine", "internal 5432", "운영 DB kimchi_db · 업무 계정 kimchi_user 자동 생성 (슈퍼유저와 분리)", "pg_isready (5초)"),
    ("redis", "redis:7-alpine", "internal 6379", "Celery 작업 큐 (job_id 만 전달)", "redis-cli ping (5초)"),
    ("ai-server", "kimchi-ai:1.0 · ai-server/Dockerfile (python:3.14-slim)", "127.0.0.1:8001", "FastAPI + YOLO11s exp050 · imgsz 2240 · CPU · /metrics", "GET /health (10초, 시작 30초 유예)"),
    ("django", "kimchi-backend:1.0 · drf/Dockerfile (python:3.12-slim)", "127.0.0.1:8000", "DRF API · JWT · 웹 화면 · /metrics · /pipeline-metrics", "GET /login/ · postgres · redis 가 healthy 된 뒤 시작"),
    ("worker", "kimchi-backend:1.0 (django 와 같은 이미지)", "internal 9101", "Celery Worker 4개 · 비동기 추론 · 지표 /metrics", "postgres · redis · ai-server 가 healthy 된 뒤 시작"),
    ("prometheus", "prom/prometheus:v3.5.0", "127.0.0.1:9090", "수집 대상 5개를 5초마다 수집 · 2일 보존", "—"),
    ("grafana", "grafana/grafana:12.1.1-ubuntu", "127.0.0.1:3000", "대시보드 · Discord 알림 (파일로 자동 등록)", "prometheus 뒤 시작"),
])

section("03", "볼륨 · 비밀값", "이미지에는 사진 · 가중치 · 비밀값을 넣지 않음")
table([("이름", 300, {"bold": True, "color": "#2563EB"}), ("연결", 440, {}), ("용도", 700, {})], [
    ("postgres_data", "postgres → /var/lib/postgresql/data", "DB 데이터 보존"),
    ("media_data", "django · worker → /app/media", "django 가 저장한 검사 사진을 worker 가 읽어 FastAPI 로 보냄 (두 컨테이너 공용)"),
    ("lakehouse_data", "django · worker → /app/lakehouse", "Bronze · Silver · Gold Mart 스냅샷 보존"),
    ("final_best.pt (바인드)", "ai-server → /app/models/best.pt (읽기 전용)", "가중치를 이미지에 굽지 않음 (ai-server/.dockerignore 의 *.pt)"),
    ("prometheus_data · grafana_data", "prometheus · grafana", "지표 시계열 · 대시보드 상태 보존"),
    (".env (Git 제외)", "모든 컨테이너의 환경변수", "DB 비밀번호 2개 · DJANGO_SECRET_KEY · JWT_SIGNING_KEY · GRAFANA_ADMIN_PASSWORD · DISCORD_WEBHOOK_URL — 저장소에는 .env.example 만 올림"),
])

section("04", "실행 순서", "저장소 루트에서")
table([("단계", 80, SVC), ("명령", 640, MON), ("설명", 720, {})], [
    ("1", "cp .env.example .env", "비밀번호 3개 · 운영 키 2개를 각각 다른 임의 값으로 채움"),
    ("2", "docker compose up --build -d", "compose.override.yaml 까지 합쳐 7개 기동 (기본 5개만: -f compose.yaml)"),
    ("3", "docker compose exec django python manage.py migrate", "최초 1회 · 0001 ~ 0005 (ens_v8 등록 포함) + token_blacklist"),
    ("4", "docker compose exec django python manage.py createsuperuser", "관리자 계정 만들기"),
    ("5", "docker compose stop | start | down", "중지 · 재개 · 정리 — 볼륨은 남음 (지우려면 down -v)"),
])

section("05", "검증 결과 · 배포 범위", "2026-12-14 실기동")
for i, s in enumerate((
    "· docker compose config --quiet 오류 없음 · docker compose ps 7개 모두 정상 기동 (postgres · redis healthy)",
    "· E2E: JWT 로그인 200 → I-01 사진 업로드 202 → Celery 비동기 추론 약 2초 SUCCESS → I-07 사진 조회 200 → D-01 Mart 생성 201",
    "· 모니터링: Prometheus 수집 대상 5개 모두 UP · Grafana 데이터소스 · 대시보드 · 알림 자동 등록",
    "· 배포 범위: 로컬 통합 · 시연용. django 가 개발 서버(runserver --insecure)이고 포트가 127.0.0.1 에만 열려 있어 인터넷 공개 운영 서버로 쓰지 않는다.",
    "· 예정: 운영 배포 전 Gunicorn · HTTPS 리버스 프록시 · 정적 파일 제공 · 비밀값 회전 · 백업 복구 절차, ens_v8 용 ai-server GPU 설정과 AI_ENSEMBLE_CONFIG (지금 compose 에는 없음)",
)):
    y += para(X0, y, s, 13, "#B45309" if i == 4 else "#4B5563", W, 22)
y += 56
y += para(X0, y, "출처: compose.yaml · compose.override.yaml · drf/Dockerfile · ai-server/Dockerfile · .env.example · "
          "docs/10_서비스배포및운영보고서.md (2026-12-21 코드 기준)", 12, "#9CA3AF", W, 18)
H = round(y + 80)

svg = (f'<svg xmlns="http://www.w3.org/2000/svg" width="1600" height="{H}" viewBox="0 0 1600 {H}">\n'
       f'<rect id="12 Docker 배포 구성 (컨테이너 7개) — v1.3" width="1600" height="{H}" fill="#FFFFFF"/>\n'
       + "\n".join(els) + "\n</svg>\n")
OUT.write_text(svg, encoding="utf-8")
print(OUT, f"1600x{H}", f"{len(svg.encode()) / 1024:.0f} KiB", f"{len(els)} elements")
