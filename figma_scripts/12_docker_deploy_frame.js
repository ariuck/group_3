// Figma 「12 Docker 배포 구성 (컨테이너 7개) — v1.3」 프레임 생성 스크립트
// 2026-12-21 작성 · Figma MCP 한도(Starter, 월 약 20회)에 걸려 아직 실행하지 못함
// 실행: Figma MCP use_figma (fileKey l6y6xXDBbAqLZx05B7PQYF) 에 이 내용을 code 로 그대로 넘긴다.
// 위치: Page 1, 모니터링 프레임(664:2) 아래 160px. 겹치면 오른쪽 빈 곳으로 옮긴다.
// 출처: compose.yaml · compose.override.yaml · drf/Dockerfile · ai-server/Dockerfile · .env.example · docs/10_서비스배포및운영보고서.md

const page = await figma.getNodeByIdAsync('0:1');
if (!page || page.type !== 'PAGE') return { pageNotFound: '0:1' };
await figma.setCurrentPageAsync(page);
await Promise.all([['Noto Sans KR', 'Regular'], ['Noto Sans KR', 'Bold'], ['Roboto Mono', 'Regular'], ['Roboto Mono', 'Bold']].map(([family, style]) => figma.loadFontAsync({ family, style })));

const P = h => ({ type: 'SOLID', color: { r: parseInt(h.slice(1, 3), 16) / 255, g: parseInt(h.slice(3, 5), 16) / 255, b: parseInt(h.slice(5, 7), 16) / 255 } });
function T(s, o = {}) {
  const t = figma.createText();
  t.fontName = o.mono ? { family: 'Roboto Mono', style: o.bold ? 'Bold' : 'Regular' } : { family: 'Noto Sans KR', style: o.bold ? 'Bold' : 'Regular' };
  t.characters = s; t.fontSize = o.size || 13; t.fills = [P(o.color || '#4B5563')];
  if (o.lh) t.lineHeight = { unit: 'PIXELS', value: o.lh };
  if (o.w) { t.resize(o.w, Math.max(1, t.height)); t.textAutoResize = 'HEIGHT'; }
  return t;
}
function edge(f, color, top) { f.strokes = [P(color)]; f.strokeTopWeight = top ? 1 : 0; f.strokeBottomWeight = top ? 0 : 1; f.strokeLeftWeight = 0; f.strokeRightWeight = 0; f.strokeAlign = 'INSIDE'; }

const root = figma.createAutoLayout('VERTICAL', { name: '12 Docker 배포 구성 (컨테이너 7개) — v1.3', itemSpacing: 56 });
root.paddingLeft = root.paddingRight = root.paddingTop = root.paddingBottom = 80;
root.fills = [P('#FFFFFF')]; root.resize(1600, 100); root.layoutSizingVertical = 'HUG';
const hb = figma.createAutoLayout('VERTICAL', { name: '머리말', itemSpacing: 8 }); hb.fills = []; root.appendChild(hb);
hb.appendChild(T('12 · 서비스 배포 및 운영 — 3조 김치워리어 v1.3 (2026-12-21)', { bold: true, size: 13, color: '#2563EB' }));
hb.appendChild(T('Docker Compose 배포 구성 — 컨테이너 7개', { bold: true, size: 28, color: '#1F2328' }));
hb.appendChild(T('compose.yaml(기본 5개)에 compose.override.yaml(모니터링 2개)이 자동으로 합쳐져 docker compose up 한 번에 7개가 뜬다. 외부 포트는 모두 127.0.0.1 에만 열린 로컬 통합 · 시연 환경이다. 2026-12-14 7개 모두 정상 기동, E2E 통과.', { size: 13, color: '#6B7280', w: 1440, lh: 20 }));

function section(no, title, right) {
  const s = figma.createAutoLayout('VERTICAL', { name: no + ' ' + title, itemSpacing: 16 }); s.fills = [];
  root.appendChild(s); s.resize(1440, 10); s.layoutSizingVertical = 'HUG';
  const hd = figma.createAutoLayout('HORIZONTAL', { name: '제목', itemSpacing: 12 }); hd.fills = [];
  s.appendChild(hd); hd.layoutSizingHorizontal = 'FILL'; hd.primaryAxisAlignItems = 'SPACE_BETWEEN'; hd.counterAxisAlignItems = 'CENTER';
  const l = figma.createAutoLayout('HORIZONTAL', { name: '번호 · 제목', itemSpacing: 12 }); l.fills = []; l.counterAxisAlignItems = 'CENTER'; hd.appendChild(l);
  l.appendChild(T(no, { mono: true, size: 13, color: '#9CA3AF' })); l.appendChild(T(title, { bold: true, size: 20, color: '#1F2328' }));
  if (right) hd.appendChild(T(right, { size: 13, color: '#9CA3AF' }));
  return s;
}
function table(parent, cols, rows) {
  const tb = figma.createAutoLayout('VERTICAL', { name: '표', itemSpacing: 0 }); tb.fills = []; parent.appendChild(tb);
  const mk = (cells, head) => {
    const r = figma.createAutoLayout('HORIZONTAL', { name: head ? '머리행' : '행', itemSpacing: 20 }); r.fills = [];
    r.paddingTop = head ? 0 : 14; r.paddingBottom = head ? 10 : 14; edge(r, head ? '#384152' : '#E5E7EB', false); tb.appendChild(r);
    cells.forEach((c, i) => {
      const spec = typeof c === 'string' ? { t: c } : c; const w = cols[i].w - 20; const st = Object.assign({}, cols[i].style || {}, spec);
      r.appendChild(head ? T(spec.t, { size: 12, color: '#9CA3AF', w }) : T(spec.t, Object.assign(st, { w, lh: st.mono ? undefined : 20 })));
    });
  };
  mk(cols.map(c => c.h), true); rows.forEach(r => mk(r, false));
  return tb;
}

// ── 01 구성도 ──
const s1 = section('01', '구성도 — 컨테이너 · 포트 · 볼륨', 'docker compose up --build -d');
const D = figma.createFrame(); D.name = '구성도'; D.fills = []; D.clipsContent = false; s1.appendChild(D); D.resize(1440, 660);
const K = { user: { f: '#F9FAFB', s: '#D1D5DB' }, app: { f: '#EFF6FF', s: '#93C5FD' }, mon: { f: '#FFF7ED', s: '#FDBA74' }, alert: { f: '#F5F3FF', s: '#C4B5FD' } };
function region(x, y, w, h, stroke, fill, name) {
  const r = figma.createRectangle(); r.name = name; r.resize(w, h); r.cornerRadius = 14; r.fills = fill ? [P(fill)] : [];
  r.strokes = [P(stroke)]; r.strokeWeight = 1.5; r.dashPattern = [6, 4]; D.appendChild(r); r.x = x; r.y = y; return r;
}
function lbl(x, y, s, o = {}) { const t = T(s, Object.assign({ size: 12, color: '#6B7280' }, o)); D.appendChild(t); t.x = x; t.y = y; return t; }
function pill(s, exposed) {
  const b = figma.createAutoLayout('HORIZONTAL', { name: '포트 ' + s }); b.paddingLeft = b.paddingRight = 8; b.paddingTop = b.paddingBottom = 3; b.cornerRadius = 10;
  b.fills = [P(exposed ? '#DBEAFE' : '#F3F4F6')];
  b.appendChild(T(s, { mono: true, bold: true, size: 11, color: exposed ? '#1D4ED8' : '#6B7280' })); return b;
}
function box(x, y, w, h, kind, title, sub, port, exposed) {
  const k = K[kind]; const b = figma.createAutoLayout('VERTICAL', { name: title, itemSpacing: 5 });
  b.resize(w, h); b.primaryAxisAlignItems = 'CENTER'; b.counterAxisAlignItems = 'MIN';
  b.paddingLeft = b.paddingRight = 14; b.paddingTop = b.paddingBottom = 10; b.cornerRadius = 10;
  b.fills = [P(k.f)]; b.strokes = [P(k.s)]; b.strokeWeight = 1.5; b.clipsContent = false;
  b.appendChild(T(title, { bold: true, size: 15, color: '#1F2328', w: w - 28 }));
  b.appendChild(T(sub, { size: 12, color: '#4B5563', w: w - 28 }));
  if (port) b.appendChild(pill(port, exposed));
  D.appendChild(b); b.x = x; b.y = y; return b;
}
function vol(x, y, w, h, title, sub) {
  const b = figma.createAutoLayout('VERTICAL', { name: '볼륨 ' + title, itemSpacing: 3 });
  b.resize(w, h); b.primaryAxisAlignItems = 'CENTER'; b.paddingLeft = b.paddingRight = 12; b.paddingTop = b.paddingBottom = 8; b.cornerRadius = 8;
  b.fills = [P('#F3F4F6')]; b.strokes = [P('#9CA3AF')]; b.strokeWeight = 1.2; b.dashPattern = [4, 3];
  b.appendChild(T(title, { bold: true, size: 13, color: '#374151', w: w - 24 }));
  if (sub) b.appendChild(T(sub, { size: 11, color: '#6B7280', w: w - 24 }));
  D.appendChild(b); b.x = x; b.y = y; return b;
}
function arrow(pts, o = {}) {
  const color = o.color || '#374151', dash = !!o.dash, head = o.head !== false, sw = o.sw || 1.5;
  const xs = pts.map(p => p[0]), ys = pts.map(p => p[1]), pad = 8;
  const mx = Math.min(...xs) - pad, my = Math.min(...ys) - pad, W = Math.max(...xs) - mx + pad, H = Math.max(...ys) - my + pad;
  const q = pts.map(([x, y]) => [x - mx, y - my]); let hp = '';
  if (head) {
    const [ax, ay] = q[q.length - 2], [bx, by] = q[q.length - 1]; const dx = Math.sign(bx - ax), dy = Math.sign(by - ay), L = 9, Hh = 5, px = -dy, py = dx;
    q[q.length - 1] = [bx - dx * L, by - dy * L];
    hp = `<path d="M${bx} ${by} L${bx - dx * L + px * Hh} ${by - dy * L + py * Hh} L${bx - dx * L - px * Hh} ${by - dy * L - py * Hh} Z" fill="${color}"/>`;
  }
  const d = q.map((p, i) => (i ? 'L' : 'M') + p[0] + ' ' + p[1]).join(' ');
  const n = figma.createNodeFromSvg(`<svg width="${W}" height="${H}" viewBox="0 0 ${W} ${H}" fill="none" xmlns="http://www.w3.org/2000/svg"><path d="${d}" stroke="${color}" stroke-width="${sw}" fill="none"${dash ? ' stroke-dasharray="5 4"' : ''}/>${hp}</svg>`);
  n.name = o.name || '화살표'; n.fills = []; D.appendChild(n); n.x = mx; n.y = my;
  if (dash) for (const v of n.findAll(c => c.type === 'VECTOR')) { if (v.strokes.length) v.dashPattern = [5, 4]; }
  return n;
}

region(180, 0, 1080, 650, '#9CA3AF', '#FAFAFA', 'Docker 호스트');
lbl(196, 8, 'Docker 호스트 (로컬 · WSL) — 외부 포트는 모두 127.0.0.1 에만 열림', { bold: true });
region(200, 30, 700, 490, '#93C5FD', null, 'compose.yaml');
region(920, 30, 320, 490, '#FDBA74', null, 'compose.override.yaml');
lbl(460, 496, 'compose.yaml · 기본 5개', { bold: true, color: '#2563EB' });
lbl(934, 496, 'compose.override.yaml · 모니터링 2개', { bold: true, color: '#C2410C' });

box(0, 60, 150, 110, 'user', '브라우저', '작업자 · 관리자 화면 :8000 · Grafana :3000');
box(230, 60, 200, 110, 'app', 'django', 'kimchi-backend:1.0 · Django + DRF', '127.0.0.1:8000', true);
box(230, 210, 200, 110, 'app', 'redis', 'redis:7-alpine · Celery 작업 큐', 'internal 6379', false);
box(230, 360, 200, 110, 'app', 'worker', 'kimchi-backend:1.0 · Celery -c 4', 'internal 9101', false);
box(470, 60, 200, 110, 'app', 'postgres', 'postgres:17-alpine · kimchi_db', 'internal 5432', false);
box(690, 360, 200, 110, 'app', 'ai-server', 'kimchi-ai:1.0 · FastAPI + YOLO11s exp050', '127.0.0.1:8001', true);
vol(690, 88, 200, 54, 'postgres_data', 'DB 데이터 보존');
box(950, 60, 230, 120, 'mon', 'prometheus', 'prom/prometheus:v3.5.0 · 5초 수집 · 2일 보존', '127.0.0.1:9090', true);
box(950, 290, 230, 120, 'mon', 'grafana', 'grafana/grafana:12.1.1 · 대시보드 · 알림', '127.0.0.1:3000', true);
box(1290, 315, 150, 80, 'alert', 'Discord', 'kimchi-discord 채널');

lbl(200, 534, '볼륨 · 바인드 마운트', { bold: true, color: '#9CA3AF' });
vol(230, 560, 200, 64, 'media_data · lakehouse_data', '검사 사진 · Mart 파일 (django · worker 공용)');
vol(690, 560, 200, 64, 'final_best.pt (읽기 전용)', '호스트 모델 파일 → /app/models/best.pt');

// 호출 흐름
arrow([[150, 115], [230, 115]]);
arrow([[430, 115], [470, 115]]); lbl(432, 122, 'ORM', { size: 11 });
arrow([[330, 170], [330, 210]]); lbl(340, 182, '작업 등록 (job_id)');
arrow([[330, 320], [330, 360]]); lbl(340, 332, '작업 꺼냄');
arrow([[430, 390], [570, 390], [570, 170]]); lbl(580, 262, '결과 저장');
arrow([[430, 440], [690, 440]]); lbl(590, 446, 'POST /predict', { mono: true, size: 11 });
// 볼륨 연결 (회색)
const G = '#9CA3AF';
arrow([[670, 115], [690, 115]], { color: G, head: false, sw: 1.2, name: '볼륨 연결' });
arrow([[330, 470], [330, 560]], { color: G, head: false, sw: 1.2, name: '볼륨 연결' });
arrow([[230, 150], [212, 150], [212, 592], [230, 592]], { color: G, head: false, sw: 1.2, name: '볼륨 연결' });
arrow([[790, 470], [790, 560]], { color: G, head: false, sw: 1.2, name: '바인드 마운트' });
// 모니터링
const OR = '#EA580C';
arrow([[950, 140], [902, 140]], { color: OR, dash: true, name: '지표 수집' });
lbl(950, 188, '← 5초마다 /metrics 수집 (django · worker · ai-server · /pipeline-metrics)', { color: OR, w: 180 });
arrow([[1150, 290], [1150, 180]], { color: OR }); lbl(1158, 228, 'PromQL', { color: OR, size: 11 });
arrow([[1180, 355], [1290, 355]], { color: '#7C3AED' }); lbl(1190, 334, 'Webhook', { color: '#7C3AED', size: 11 });

// 범례
const lg = figma.createAutoLayout('HORIZONTAL', { name: '범례', itemSpacing: 24 }); lg.fills = []; lg.counterAxisAlignItems = 'CENTER'; s1.appendChild(lg);
function legItem(node, text) { const it = figma.createAutoLayout('HORIZONTAL', { itemSpacing: 8 }); it.fills = []; it.counterAxisAlignItems = 'CENTER'; it.appendChild(node); it.appendChild(T(text, { size: 12, color: '#6B7280' })); lg.appendChild(it); }
function mini(color, dash, head) {
  const n = figma.createNodeFromSvg(`<svg width="40" height="12" viewBox="0 0 40 12" fill="none" xmlns="http://www.w3.org/2000/svg"><path d="M2 6 L${head ? 30 : 38} 6" stroke="${color}" stroke-width="1.5"${dash ? ' stroke-dasharray="5 4"' : ''}/>${head ? `<path d="M38 6 L29 1.5 L29 10.5 Z" fill="${color}"/>` : ''}</svg>`);
  n.fills = []; if (dash) for (const v of n.findAll(c => c.type === 'VECTOR')) { if (v.strokes.length) v.dashPattern = [5, 4]; } return n;
}
legItem(pill('127.0.0.1:8000', true), '호스트에 열린 포트'); legItem(pill('internal 6379', false), '컨테이너끼리만 쓰는 포트');
legItem(mini('#374151', false, true), '호출'); legItem(mini(OR, true, true), '지표 수집'); legItem(mini(G, false, false), '볼륨 연결');
const vk = figma.createRectangle(); vk.resize(18, 14); vk.cornerRadius = 4; vk.fills = [P('#F3F4F6')]; vk.strokes = [P(G)]; vk.dashPattern = [4, 3]; legItem(vk, '볼륨 · 바인드 마운트');

// ── 02 컨테이너 ──
const s2 = section('02', '컨테이너 7개', '기본 5개 + 모니터링 2개 · 모두 restart: unless-stopped');
const SVC = { mono: true, bold: true, color: '#2563EB' }, MONO = { mono: true, size: 12, color: '#4B5563' };
table(s2, [{ h: '서비스', w: 140, style: SVC }, { h: '이미지 · 빌드', w: 360 }, { h: '포트', w: 170, style: MONO }, { h: '역할', w: 450 }, { h: '헬스체크 · 시작 순서', w: 320 }], [
  ['postgres', 'postgres:17-alpine', 'internal 5432', '운영 DB kimchi_db · 업무 계정 kimchi_user 자동 생성 (슈퍼유저와 분리)', 'pg_isready (5초)'],
  ['redis', 'redis:7-alpine', 'internal 6379', 'Celery 작업 큐 (job_id 만 전달)', 'redis-cli ping (5초)'],
  ['ai-server', 'kimchi-ai:1.0 · ai-server/Dockerfile (python:3.14-slim)', '127.0.0.1:8001', 'FastAPI + YOLO11s exp050 · imgsz 2240 · CPU · /metrics', 'GET /health (10초, 시작 30초 유예)'],
  ['django', 'kimchi-backend:1.0 · drf/Dockerfile (python:3.12-slim)', '127.0.0.1:8000', 'DRF API · JWT · 웹 화면 · /metrics · /pipeline-metrics', 'GET /login/ · postgres · redis 가 healthy 된 뒤 시작'],
  ['worker', 'kimchi-backend:1.0 (django 와 같은 이미지)', 'internal 9101', 'Celery Worker 4개 · 비동기 추론 · 지표 /metrics', 'postgres · redis · ai-server 가 healthy 된 뒤 시작'],
  ['prometheus', 'prom/prometheus:v3.5.0', '127.0.0.1:9090', '수집 대상 5개를 5초마다 수집 · 2일 보존', '—'],
  ['grafana', 'grafana/grafana:12.1.1-ubuntu', '127.0.0.1:3000', '대시보드 · Discord 알림 (파일로 자동 등록)', 'prometheus 뒤 시작'],
]);

// ── 03 볼륨 · 비밀값 ──
const s3 = section('03', '볼륨 · 비밀값', '이미지에는 사진 · 가중치 · 비밀값을 넣지 않음');
table(s3, [{ h: '이름', w: 300, style: { bold: true, color: '#2563EB' } }, { h: '연결', w: 440 }, { h: '용도', w: 700 }], [
  ['postgres_data', 'postgres → /var/lib/postgresql/data', 'DB 데이터 보존'],
  ['media_data', 'django · worker → /app/media', 'django 가 저장한 검사 사진을 worker 가 읽어 FastAPI 로 보냄 (두 컨테이너 공용)'],
  ['lakehouse_data', 'django · worker → /app/lakehouse', 'Bronze · Silver · Gold Mart 스냅샷 보존'],
  ['final_best.pt (바인드)', 'ai-server → /app/models/best.pt (읽기 전용)', '가중치를 이미지에 굽지 않음 (ai-server/.dockerignore 의 *.pt)'],
  ['prometheus_data · grafana_data', 'prometheus · grafana', '지표 시계열 · 대시보드 상태 보존'],
  ['.env (Git 제외)', '모든 컨테이너의 환경변수', 'DB 비밀번호 2개 · DJANGO_SECRET_KEY · JWT_SIGNING_KEY · GRAFANA_ADMIN_PASSWORD · DISCORD_WEBHOOK_URL — 저장소에는 .env.example 만 올림'],
]);

// ── 04 실행 순서 ──
const s4 = section('04', '실행 순서', '저장소 루트에서');
table(s4, [{ h: '단계', w: 80, style: SVC }, { h: '명령', w: 640, style: MONO }, { h: '설명', w: 720 }], [
  ['1', 'cp .env.example .env', '비밀번호 3개 · 운영 키 2개를 각각 다른 임의 값으로 채움'],
  ['2', 'docker compose up --build -d', 'compose.override.yaml 까지 합쳐 7개 기동 (기본 5개만: -f compose.yaml)'],
  ['3', 'docker compose exec django python manage.py migrate', '최초 1회 · 0001 ~ 0005 (ens_v8 등록 포함) + token_blacklist'],
  ['4', 'docker compose exec django python manage.py createsuperuser', '관리자 계정 만들기'],
  ['5', 'docker compose stop | start | down', '중지 · 재개 · 정리 — 볼륨은 남음 (지우려면 down -v)'],
]);

// ── 05 검증 · 범위 ──
const s5 = section('05', '검증 결과 · 배포 범위', '2026-12-14 실기동');
[
  '· docker compose config --quiet 오류 없음 · docker compose ps 7개 모두 정상 기동 (postgres · redis healthy)',
  '· E2E: JWT 로그인 200 → I-01 사진 업로드 202 → Celery 비동기 추론 약 2초 SUCCESS → I-07 사진 조회 200 → D-01 Mart 생성 201',
  '· 모니터링: Prometheus 수집 대상 5개 모두 UP · Grafana 데이터소스 · 대시보드 · 알림 자동 등록',
  '· 배포 범위: 로컬 통합 · 시연용. django 가 개발 서버(runserver --insecure)이고 포트가 127.0.0.1 에만 열려 있어 인터넷 공개 운영 서버로 쓰지 않는다.',
  '· 예정: 운영 배포 전 Gunicorn · HTTPS 리버스 프록시 · 정적 파일 제공 · 비밀값 회전 · 백업 복구 절차, ens_v8 용 ai-server GPU 설정과 AI_ENSEMBLE_CONFIG (지금 compose 에는 없음)',
].forEach((s, i) => s5.appendChild(T(s, { size: 13, color: i === 4 ? '#B45309' : '#4B5563', w: 1440, lh: 22 })));

root.appendChild(T('출처: compose.yaml · compose.override.yaml · drf/Dockerfile · ai-server/Dockerfile · .env.example · docs/10_서비스배포및운영보고서.md (2026-12-21 코드 기준)', { size: 12, color: '#9CA3AF', w: 1440, lh: 18 }));

// 배치: 모니터링 프레임(664:2) 아래
const mon = await figma.getNodeByIdAsync('664:2');
root.x = 5170; root.y = mon ? mon.y + mon.height + 160 : 8378;
const hit = n => n.id !== root.id && n.x < root.x + root.width && n.x + n.width > root.x && n.y < root.y + root.height && n.y + n.height > root.y;
const overlaps = figma.currentPage.children.filter(hit).map(n => n.name);
let moved = false;
if (overlaps.length) { root.x = Math.max(...figma.currentPage.children.filter(n => n.id !== root.id).map(n => n.x + n.width)) + 200; moved = true; }
return { rootId: root.id, name: root.name, x: root.x, y: root.y, w: root.width, h: root.height, overlaps, moved, nodeCount: root.findAll(() => true).length };
