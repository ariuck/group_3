"""김치워리어 API v1 — Postman Collection v2.1 생성기 (Postman · Insomnia 공용).

사용: python3 scripts/gen_api_collection.py docs/api_collection/kimchi_api.postman_collection.json
요청을 추가 · 수정할 때는 JSON 을 직접 고치지 말고 이 파일을 고친 뒤 다시 생성한다.
"""
import json
import sys

BEARER = {"type": "bearer", "bearer": [{"key": "token", "value": "{{access_token}}", "type": "string"}]}
JSON_HDR = [{"key": "Content-Type", "value": "application/json"}]


def url(path, query=None):
    parts = [p for p in path.strip("/").split("/") if p]
    raw = "{{base_url}}/" + "/".join(parts) + "/"
    u = {"raw": raw, "host": ["{{base_url}}"], "path": parts + [""]}
    if query:
        u["query"] = [{"key": k, "value": v, **({"disabled": True} if off else {})} for k, v, off in query]
        on = [f"{k}={v}" for k, v, off in query if not off]
        if on:
            u["raw"] += "?" + "&".join(on)
    return u


def script(lines):
    return [{"listen": "test", "script": {"type": "text/javascript", "exec": lines}}]


def req(name, method, path, *, desc="", auth=True, body=None, query=None, formdata=None, tests=None):
    r = {"method": method, "header": [], "url": url(path, query), "description": desc}
    if auth:
        r["auth"] = BEARER
    if body is not None:
        r["header"] = list(JSON_HDR)
        r["body"] = {"mode": "raw", "raw": json.dumps(body, ensure_ascii=False, indent=2),
                     "options": {"raw": {"language": "json"}}}
    if formdata is not None:
        r["body"] = {"mode": "formdata", "formdata": formdata}
    item = {"name": name, "request": r, "response": []}
    if tests:
        item["event"] = script(tests)
    return item


def status_test(code):
    return [f'pm.test("상태 코드 {code}", function () {{ pm.expect(pm.response.code).to.eql({code}); }});']


# ---- 응답에서 다음 요청에 쓸 값을 꺼내 변수에 저장하는 스크립트 ----
LOGIN_TESTS = status_test(200) + [
    "const res = pm.response.json();",
    "if (res.access) {",
    '  pm.collectionVariables.set("access_token", res.access);',
    '  pm.collectionVariables.set("refresh_token", res.refresh);',
    "  const lines = (res.user && res.user.assigned_lines) || [];",
    "  if (lines.length > 0) {",
    '    pm.collectionVariables.set("line_id", String(lines[0].id));',
    '    pm.collectionVariables.set("device_id", lines[0].device_id);',
    '    pm.collectionVariables.set("line_name", lines[0].line_name);',
    "  }",
    "}",
    "// 오늘 날짜(KST) — 인수인계 · 대시보드 기간 기본값",
    'pm.collectionVariables.set("today", new Date(Date.now() + 9 * 3600 * 1000).toISOString().slice(0, 10));',
]
REFRESH_TESTS = status_test(200) + [
    "const res = pm.response.json();",
    'if (res.access) { pm.collectionVariables.set("access_token", res.access); }',
    'if (res.refresh) { pm.collectionVariables.set("refresh_token", res.refresh); }',
]
UPLOAD_TESTS = [
    'pm.test("접수 상태 코드 201 또는 202", function () { pm.expect(pm.response.code).to.be.oneOf([201, 202]); });',
    "const res = pm.response.json();",
    'if (res.job_id) { pm.collectionVariables.set("job_id", res.job_id); }',
]
JOB_TESTS = status_test(200) + [
    "const res = pm.response.json();",
    "// PENDING · RUNNING 이면 몇 초 뒤 다시 Send. SUCCESS 가 되면 event_id 가 저장된다.",
    'if (res.event_id) { pm.collectionVariables.set("event_id", res.event_id); }',
    'pm.test("작업 상태: " + res.status, function () { pm.expect(res.status).to.be.oneOf(["PENDING", "RUNNING", "SUCCESS", "FAILED"]); });',
]
EVENT_DETAIL_TESTS = status_test(200) + [
    "const res = pm.response.json();",
    'if (res.id) { pm.collectionVariables.set("event_pk", String(res.id)); }',
]
EVENT_LIST_TESTS = status_test(200) + [
    "const res = pm.response.json();",
    "// 목록 첫 건을 상세 · 사진 · 조치 · 검토 요청의 기본 대상으로 저장",
    "if (res.results && res.results.length > 0) {",
    '  pm.collectionVariables.set("event_id", res.results[0].event_id);',
    '  pm.collectionVariables.set("event_pk", String(res.results[0].id));',
    "}",
]
HANDOVER_SAVE_TESTS = [
    'pm.test("저장 201 또는 확인 완료 잠금 409", function () { pm.expect(pm.response.code).to.be.oneOf([200, 201, 409]); });',
    "const res = pm.response.json();",
    'if (res.id) { pm.collectionVariables.set("handover_id", String(res.id)); }',
]
REVIEW_FAILED_TESTS = status_test(200) + [
    "const res = pm.response.json();",
    'if (res.results && res.results.length > 0) { pm.collectionVariables.set("failed_job_id", res.results[0].id); }',
]
REVIEW_UNKNOWN_TESTS = status_test(200) + [
    "const res = pm.response.json();",
    'if (res.results && res.results.length > 0) { pm.collectionVariables.set("event_pk", String(res.results[0].id)); }',
]

UPLOAD_FORM = [
    {"key": "device_id", "value": "{{device_id}}", "type": "text"},
    {"key": "input_ref", "value": "api_client_upload.jpg", "type": "text"},
    {"key": "file", "type": "file", "src": [],
     "description": "배추 사진(JPEG/PNG/WEBP, 20MB 이하)을 직접 선택"},
]

PERIOD = [("from", "{{today}}", False), ("to", "{{today}}", False)]

# ---- 폴더별 요청 ----
auth_items = [
    req("A-01 회원가입 신청", "POST", "/api/v1/auth/signup/", auth=False,
        body={"username": "api_worker_01", "password": "change-me-1234", "password2": "change-me-1234"},
        desc="공개. `PENDING` 으로 저장되고 관리자가 승인해야 로그인된다. 이미 있는 아이디면 400.",
        tests=status_test(201)),
    req("A-02 로그인 (토큰 자동 저장)", "POST", "/api/v1/auth/login/", auth=False,
        body={"username": "{{username}}", "password": "{{password}}"},
        desc="공개. 응답의 access · refresh 를 변수에 저장하고, 담당 라인 첫 번째를 line_id · device_id 로 저장한다. "
             "**가장 먼저 실행.**",
        tests=LOGIN_TESTS),
    req("A-03 Access 재발급", "POST", "/api/v1/auth/token/refresh/", auth=False,
        body={"refresh": "{{refresh_token}}"},
        desc="공개(Refresh 필요). Access 가 만료(30분)되면 실행해 새 access 를 저장한다.",
        tests=REFRESH_TESTS),
    req("A-05 내 정보", "GET", "/api/v1/auth/me/", desc="로그인 필요. 권한 · 담당 라인 확인.",
        tests=status_test(200)),
    req("A-06 로그아웃 (Refresh 폐기)", "POST", "/api/v1/auth/logout/",
        body={"refresh": "{{refresh_token}}"},
        desc="로그인 필요. `205`. 실행 후에는 A-02 로 다시 로그인해야 한다.",
        tests=status_test(205)),
]

line_items = [
    req("L-03 라인 목록", "GET", "/api/v1/lines/", desc="담당(관리자는 전체) 라인 · 장치 상태.",
        tests=status_test(200)),
    req("L-01 라인 시작", "POST", "/api/v1/lines/{{line_id}}/start/",
        desc="담당 라인만. 이미 운전 중이면 `409 LINE_ALREADY_RUNNING`.", tests=status_test(200)),
    req("L-02 라인 정지", "POST", "/api/v1/lines/{{line_id}}/stop/", desc="담당 라인만.",
        tests=status_test(200)),
]

inspect_items = [
    req("I-01 이미지 검사 접수", "POST", "/api/v1/inspections/", formdata=UPLOAD_FORM,
        desc="`file` 칸에서 배추 사진을 직접 고른다. 비동기 `202`(동기 비교 모드 `201`) + job_id 자동 저장.",
        tests=UPLOAD_TESTS),
    req("I-05 작업 상태 조회", "GET", "/api/v1/jobs/{{job_id}}/",
        desc="PENDING → RUNNING → SUCCESS. SUCCESS 면 event_id 자동 저장.", tests=JOB_TESTS),
    req("I-03 검사 이력 목록", "GET", "/api/v1/events/",
        query=[("decision", "NG", True), ("line", "{{line_name}}", True), ("date", "{{today}}", True)],
        desc="필터는 Query 탭에서 켜서 사용 (decision=OK|NG|UNKNOWN, line, date). 첫 건을 event_id · event_pk 로 저장.",
        tests=EVENT_LIST_TESTS),
    req("I-02 검사 결과 상세", "GET", "/api/v1/events/{{event_id}}/",
        desc="BBox · 검출 객체 · 근거. 숫자 id 를 event_pk 로 저장.", tests=EVENT_DETAIL_TESTS),
    req("I-07 검사 사진 원본", "GET", "/api/v1/events/{{event_id}}/image/",
        desc="JSON 이 아니라 이미지 바이트 — 응답 미리보기에 사진이 보인다.", tests=status_test(200)),
    req("I-06 NG 조치 기록", "POST", "/api/v1/events/{{event_pk}}/action/",
        body={"action_type": "REMOVED"},
        desc="NG 건만. action_type = REMOVED | REINSERTED. URL 은 숫자 id(event_pk).", tests=status_test(200)),
]

handover_items = [
    req("H-01 인수인계 보고서 조회", "GET", "/api/v1/handover/",
        query=[("date", "{{today}}", False), ("shift", "DAY", True), ("line", "{{line_name}}", False)],
        desc="날짜 · 교대(DAY|NIGHT, 생략 시 현재 교대) · 라인.", tests=status_test(200)),
    req("H-02 인수인계 메모 저장", "POST", "/api/v1/handover/",
        body={"date": "{{today}}", "shift": "DAY", "line": "{{line_name}}", "note": "API 클라이언트 점검용 메모"},
        desc="같은 날짜·교대·라인이면 덮어쓰기. 관리자 확인이 끝난 메모는 `409 HANDOVER_LOCKED`.",
        tests=HANDOVER_SAVE_TESTS),
    req("H-03 관리자 메모 확인", "POST", "/api/v1/handover/{{handover_id}}/confirm/",
        desc="관리자 전용.", tests=status_test(200)),
]

review_items = [
    req("R-01 판정보류 목록", "GET", "/api/v1/review/", query=[("type", "unknown", False)],
        desc="관리자 전용. 첫 건을 event_pk 로 저장 → R-02 대상.", tests=REVIEW_UNKNOWN_TESTS),
    req("R-01 실패 작업 목록", "GET", "/api/v1/review/", query=[("type", "failed", False)],
        desc="관리자 전용. 첫 건을 failed_job_id 로 저장 → R-03 대상.", tests=REVIEW_FAILED_TESTS),
    req("R-02 판정보류 최종 확정", "POST", "/api/v1/events/{{event_pk}}/review/",
        body={"final_decision": "NG", "review_reason": "API 클라이언트 점검: 육안 확인 결과 이물 있음"},
        desc="관리자 전용. 대상은 R-01 판정보류 목록 첫 건(목록이 비면 직전에 조회한 event_pk). "
             "final_decision = OK | NG, 사유 필수. 이미 확정된 건은 `409`.",
        tests=['pm.test("확정 200 또는 이미 확정 409", function () { pm.expect(pm.response.code).to.be.oneOf([200, 409]); });']),
    req("R-03 실패 작업 재시도", "POST", "/api/v1/jobs/{{failed_job_id}}/retry/",
        desc="관리자 전용. 먼저 `R-01 실패 작업 목록` 을 실행해 failed_job_id 를 채운다. 새 Job 을 만들고 `202`. "
             "실패 작업이 하나도 없으면 failed_job_id 가 비어 `404` — 이미지가 아닌 파일로 I-01 을 보내면 FAILED Job 을 만들 수 있다.",
        tests=status_test(202)),
]

dash_items = [
    req("D-01 Data Mart 갱신", "POST", "/api/v1/marts/refresh/", desc="관리자 전용. `201`.",
        tests=status_test(201)),
    req("D-02 최신 Mart 정보", "GET", "/api/v1/marts/latest/", desc="관리자 전용.", tests=status_test(200)),
    req("D-03 KPI 요약", "GET", "/api/v1/dashboard/summary/", query=PERIOD + [("shift", "DAY", True)],
        desc="관리자 전용.", tests=status_test(200)),
    req("D-04 교대별 현황", "GET", "/api/v1/dashboard/shifts/", query=PERIOD, desc="관리자 전용.",
        tests=status_test(200)),
    req("D-05 이물 유형별 현황", "GET", "/api/v1/dashboard/defect-types/", query=PERIOD, desc="관리자 전용.",
        tests=status_test(200)),
    req("D-06 장치별 현황", "GET", "/api/v1/dashboard/devices/", query=PERIOD, desc="관리자 전용.",
        tests=status_test(200)),
    req("D-07 모델별 현황", "GET", "/api/v1/dashboard/models/", query=PERIOD, desc="관리자 전용.",
        tests=status_test(200)),
    req("D-08 최근 작업 실패 로그", "GET", "/api/v1/dashboard/failures/",
        query=PERIOD + [("page", "1", True), ("page_size", "20", True)], desc="관리자 전용.",
        tests=status_test(200)),
]

flow_items = [
    req("1. 로그인 (A-02)", "POST", "/api/v1/auth/login/", auth=False,
        body={"username": "{{username}}", "password": "{{password}}"}, tests=LOGIN_TESTS,
        desc="토큰 · 담당 라인 자동 저장."),
    req("2. 내 정보 (A-05)", "GET", "/api/v1/auth/me/", tests=status_test(200)),
    req("3. 이미지 검사 접수 (I-01)", "POST", "/api/v1/inspections/", formdata=UPLOAD_FORM,
        tests=UPLOAD_TESTS, desc="file 칸에서 배추 사진 선택 → 비동기 `202`(동기 비교 모드 `201`) + job_id."),
    req("4. 작업 상태 조회 (I-05)", "GET", "/api/v1/jobs/{{job_id}}/", tests=JOB_TESTS,
        desc="SUCCESS 가 될 때까지 몇 초 간격으로 다시 Send."),
    req("5. 검사 결과 상세 (I-02)", "GET", "/api/v1/events/{{event_id}}/", tests=EVENT_DETAIL_TESTS),
    req("6. 검사 사진 (I-07)", "GET", "/api/v1/events/{{event_id}}/image/", tests=status_test(200)),
    req("7. Data Mart 갱신 (D-01)", "POST", "/api/v1/marts/refresh/", tests=status_test(201),
        desc="관리자 계정일 때만 `201` (작업자는 403)."),
    req("8. KPI 요약 (D-03)", "GET", "/api/v1/dashboard/summary/", query=PERIOD, tests=status_test(200)),
]


def raw_req(name, method, raw_url, *, desc="", formdata=None, tests=None, headers=None):
    """Django 밖(FastAPI AI 서버 · Jetson) 요청 — base_url 대신 ai_url 사용, 인증 없음."""
    base, _, rest = raw_url.partition("}}")
    path = [p for p in rest.strip("/").split("/") if p]
    r = {"method": method, "header": headers or [], "description": desc,
         "url": {"raw": raw_url, "host": [base + "}}"], "path": path}}
    if formdata is not None:
        r["body"] = {"mode": "formdata", "formdata": formdata}
    item = {"name": name, "request": r, "response": []}
    if tests:
        item["event"] = script(tests)
    return item


PREDICT_TESTS = status_test(200) + [
    "const res = pm.response.json();",
    'pm.test("detections 배열 · details(밝기 · 흐림) 포함", function () {',
    "  pm.expect(res.detections).to.be.an(\"array\");",
    "  pm.expect(res.details).to.be.an(\"object\");",
    "});",
    'pm.test("bbox 는 0~1 정규화 좌표, class_id 0~6", function () {',
    "  res.detections.forEach(function (d) {",
    "    pm.expect(d.class_id).to.be.within(0, 6);",
    "    d.bbox.forEach(function (v) { pm.expect(v).to.be.within(0, 1); });",
    "  });",
    "});",
]

edge_items = [
    raw_req("F-02 AI 서버 상태 (health)", "GET", "{{ai_url}}/health", tests=status_test(200) + [
        "const res = pm.response.json();",
        'pm.test("모델 로드 완료", function () { pm.expect(res.model_ready).to.eql(true); });',
    ], desc="Jetson(또는 PC Docker) AI 서버가 켜져 있고 모델(`exp050`)을 올렸는지 확인. `ai_url` 을 Jetson IP 로 바꿔 사용."),
    raw_req("F-01 이미지 추론 (predict) — JSON 응답 확인", "POST", "{{ai_url}}/predict",
            formdata=[{"key": "file", "type": "file", "src": [], "description": "배추 사진 직접 선택"}],
            headers=[{"key": "X-Job-ID", "value": "insomnia-edge-check", "description": "로그 추적용 (선택)"}],
            tests=PREDICT_TESTS,
            desc="Django Worker 가 Jetson 에 보내는 것과 같은 요청. 사진을 보내면 `detections`(class_id · confidence · bbox) "
                 "+ `details`(밝기 · 흐림) JSON 이 돌아온다. Django 는 이 JSON 을 검증 · 판정해 DB 에 저장한다."),
]

security_items = [
    req("토큰 없이 내 정보 → 401", "GET", "/api/v1/auth/me/", auth=False, tests=status_test(401),
        desc="`permission_classes = [IsAuthenticated]` 확인 — Bearer 토큰이 없으면 `401` 이 정상."),
    req("GET 전용 API 에 POST → 405", "POST", "/api/v1/lines/", tests=status_test(405),
        desc="메서드가 틀리면 DRF 는 `405 Method Not Allowed` (403 아님). 각 주소의 GET/POST 는 README 8장 표."),
    req("POST 전용 API 에 GET → 405", "GET", "/api/v1/marts/refresh/", tests=status_test(405),
        desc="D-01 Mart 갱신은 POST 만 받는다."),
    req("Django 화면 주소에 POST → 403 CSRF", "POST", "/login/", auth=False, tests=status_test(403),
        desc="`/login/` · `/metrics` 같은 화면(비 API) 주소는 Django CSRF 미들웨어가 막아 `403 CSRF verification failed`. "
             "버그가 아니라 보안 동작이다. `/api/v1/` 은 JWT 만 쓰므로 CSRF 토큰이 필요 없다."),
]


def folder(name, desc, items):
    return {"name": name, "description": desc, "item": items}


collection = {
    "info": {
        "name": "김치워리어 API v1",
        "description": (
            "배추 이물검출 AI 서빙 — Django DRF REST API (docs/04_API명세서.md 기준 업무 API 28개: A · L · I · H · R · D).\n\n"
            "Postman · Insomnia 공용 (Postman Collection v2.1). 사용법은 docs/api_collection/README.md.\n\n"
            "1) 컬렉션 변수 username · password 입력 → 2) `A-02 로그인` 실행 → 토큰 자동 저장 → 나머지 요청 실행."
        ),
        "schema": "https://schema.getpostman.com/json/collection/v2.1.0/collection.json",
    },
    "item": [
        folder("00 시연 흐름 (로그인 → 검사 → 결과 → 대시보드)",
               "docs/12 5-1절 E2E 검증과 같은 순서. 위에서부터 차례로 실행.", flow_items),
        folder("A 인증 (JWT)", "A-01 · A-02 · A-03 은 공개, 나머지는 Bearer 토큰.", auth_items),
        folder("L 라인 제어", "", line_items),
        folder("I 검사", "", inspect_items),
        folder("H 인수인계", "", handover_items),
        folder("R 판정 검토 (관리자)", "", review_items),
        folder("D 대시보드 (관리자)", "", dash_items),
        folder("E Edge AI 서버 (Jetson · FastAPI 직접)",
               "Django 를 거치지 않고 AI 추론 서버를 직접 호출해 사진 → JSON 응답을 확인. "
               "ai_url 기본값은 PC Docker(:8001), Jetson 배포 후에는 http://<jetson-ip>:8001 로 변경.", edge_items),
        folder("S 보안 확인", "인증 없이 호출하면 막히는지 확인 (기대 코드가 4xx).", security_items),
    ],
    "variable": [
        {"key": "base_url", "value": "http://127.0.0.1:8000", "description": "Django 서버 주소"},
        {"key": "ai_url", "value": "http://127.0.0.1:8001", "description": "AI 추론 서버 주소 — Jetson 배포 후 http://<jetson-ip>:8001"},
        {"key": "username", "value": "", "description": "로그인 아이디 (직접 입력, 커밋 금지)"},
        {"key": "password", "value": "", "description": "로그인 비밀번호 (직접 입력, 커밋 금지)"},
        {"key": "access_token", "value": "", "description": "A-02 로그인 시 자동 저장"},
        {"key": "refresh_token", "value": "", "description": "A-02 로그인 시 자동 저장"},
        {"key": "line_id", "value": "1", "description": "라인(Device) 숫자 id — 로그인 시 담당 라인 첫 번째로 저장"},
        {"key": "device_id", "value": "LINE1-CAM01", "description": "장치 코드 — 로그인 시 자동 저장"},
        {"key": "line_name", "value": "LINE1", "description": "라인 이름 — 로그인 시 자동 저장"},
        {"key": "today", "value": "", "description": "오늘 날짜(KST) — 로그인 시 자동 저장"},
        {"key": "job_id", "value": "", "description": "I-01 접수 시 자동 저장"},
        {"key": "event_id", "value": "", "description": "검사 결과 코드 — I-05 SUCCESS · I-03 에서 자동 저장"},
        {"key": "event_pk", "value": "", "description": "검사 결과 숫자 id — I-02 · I-03 · R-01 에서 자동 저장"},
        {"key": "handover_id", "value": "", "description": "H-02 저장 시 자동 저장"},
        {"key": "failed_job_id", "value": "", "description": "R-01(type=failed) 에서 자동 저장"},
    ],
}

count = sum(len(f["item"]) for f in collection["item"][1:7])
assert count == 29, count  # 업무 API 28개 + R-01 type 2가지(unknown · failed)
with open(sys.argv[1], "w", encoding="utf-8") as fp:
    json.dump(collection, fp, ensure_ascii=False, indent=2)
    fp.write("\n")
print("written", sys.argv[1], "requests(by ID folders):", count)
