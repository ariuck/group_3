# 04. API 명세서

> **프로젝트명:** 배추 이물검출 AI 서빙 및 품질 분석 시스템 (3조 김치워리어)  
> **문서 버전:** v1.3 (강사님 피드백 반영 — `API ID · 화면 ID(SCR) · 기능 ID(F) · View · DB 테이블` 교차 연결 및 전 API Request/Response JSON 보강)  
> **최종 수정일:** 2026-12-10

---

## 1. API 목록 (전체 요약 — API ID · 화면 ID · 기능 ID · View · DB 테이블 매핑)

| API ID | 화면 ID (`SCR`) | 기능 ID (`F`) | Method | Endpoint | 연관 View (`drf/kimchi/`) | 연관 DB 테이블 | 권한 | 요약 |
| --- | --- | --- | :---: | --- | --- | --- | --- | --- |
| `A-01` | `SCR-01` | `F-001` | `POST` | `/api/v1/auth/signup/` | `api_views.SignupView` | `accounts_user` | 공개 | 회원가입 신청 (`PENDING` 저장) |
| `A-02` | `SCR-02` | `F-002` | `POST` | `/api/v1/auth/login/` | `api_views.LoginView` | `accounts_user`, `inspections_userline` | 공개 | 로그인 (Django 세션 쿠키 발급) |
| `A-05` | `SCR-02~08` (GNB) | `F-002` | `GET` | `/api/v1/auth/me/` | `api_views.MeView` | `accounts_user`, `inspections_userline`, `inspections_device` | 로그인 | 현재 사용자 정보·권한·담당 라인 조회 |
| `A-06` | `SCR-03~08` (GNB) | `F-002` | `POST` | `/api/v1/auth/logout/` | `api_views.LogoutView` | Django Session | 로그인 | 로그아웃 (Django 세션 종료) |
| `L-01` | `SCR-03` | `F-003` | `POST` | `/api/v1/lines/{id}/start/` | `api_views.LineStartView` | `inspections_device`, `inspections_userline` | 작업자(담당) | 모의 컨베이어 라인 검사 시작 |
| `L-02` | `SCR-03` | `F-003` | `POST` | `/api/v1/lines/{id}/stop/` | `api_views.LineStopView` | `inspections_device`, `inspections_userline` | 작업자(담당) | 라인 검사 정지 |
| `L-03` | `SCR-03`, `SCR-04` | `F-003` | `GET` | `/api/v1/lines/` | `api_views.LineListView` | `inspections_device`, `inspections_userline` | 로그인 | 담당(또는 전체) 라인·장치 상태 조회 |
| `I-01` | `SCR-03` | `F-003` | `POST` | `/api/v1/inspections/` | `api_views.InspectionCreateView` | `inspections_inspectionjob`, `inspections_inferenceevent`, `inspections_detectionresult`, `inspections_aimodel`, `inspections_decisionrule` | 로그인(담당) | 이미지 추론 요청 (FastAPI 호출 → 판정·저장) |
| `I-02` | `SCR-04`, `SCR-03` | `F-004` | `GET` | `/api/v1/events/{event_id}/` | `api_views.EventDetailView` | `inspections_inferenceevent`, `inspections_detectionresult`, `inspections_detectionclass` | 로그인 | 특정 검사 결과 상세(BBox·검출 객체·근거) 조회 |
| `I-03` | `SCR-03`, `SCR-04` | `F-004` | `GET` | `/api/v1/events/` | `api_views.EventListView` | `inspections_inferenceevent`, `inspections_inspectionjob`, `inspections_device` | 로그인 | 검사 이력 목록 조회 (날짜·교대·라인·판정 필터) |
| `I-05` | `SCR-03` | `F-003` | `GET` | `/api/v1/jobs/{job_id}/` | `api_views.JobDetailView` | `inspections_inspectionjob`, `inspections_device` | 로그인 | 검사 작업 상태(`PENDING`/`RUNNING`/`SUCCESS`/`FAILED`) 조회 |
| `I-06` | `SCR-03`, `SCR-04` | `F-003` | `POST` | `/api/v1/events/{id}/action/` | `api_views.EventActionView` | `inspections_inferenceevent` | 작업자(담당) | NG 판정 건 작업자 조치(`REMOVED`/`REINSERTED`) 기록 |
| `H-01` | `SCR-05` | `F-004` | `GET` | `/api/v1/handover/` | `api_views.HandoverView` | `inspections_inferenceevent`, `inspections_inspectionjob`, `inspections_handovernote` | 로그인 | 날짜·교대·라인별 인수인계 보고서 조회 |
| `H-02` | `SCR-05` | `F-004` | `POST` | `/api/v1/handover/` | `api_views.HandoverView` | `inspections_handovernote`, `inspections_device` | 로그인 | 교대 인수인계 메모 저장/덮어쓰기 |
| `H-03` | `SCR-05` | `F-005` | `POST` | `/api/v1/handover/{id}/confirm/` | `api_views.HandoverConfirmView` | `inspections_handovernote` | 관리자 | 관리자 인수인계 메모 확인 기록 (잠금) |
| `R-01` | `SCR-08` | `F-005` | `GET` | `/api/v1/review/?type=unknown\|failed` | `api_views.ReviewListView` | `inspections_inferenceevent`, `inspections_inspectionjob` | 관리자 | 판정보류 Event / 작업실패 Job 대기 목록 조회 |
| `R-02` | `SCR-08` | `F-005` | `POST` | `/api/v1/events/{id}/review/` | `api_views.EventReviewView` | `inspections_inferenceevent` | 관리자 | 판정보류 최종 확정(`OK`/`NG` + 정정 사유 필수) |
| `R-03` | `SCR-08`, `SCR-06` | `F-005` | `POST` | `/api/v1/jobs/{job_id}/retry/` | `api_views.JobRetryView` | `inspections_inspectionjob`, `inspections_inferenceevent`, `inspections_detectionresult` | 관리자 | 실패 Job 동일 이미지 재시도 (새 Job 생성) |
| `D-01` | `SCR-06` | `F-005` | `POST` | `/api/v1/marts/refresh/` | `api_dashboard.MartRefreshView` | 전체 운영 테이블 → `inspections_martsnapshot` + Mart 파일 | 관리자 | Lakehouse · Data Mart 갱신 실행 |
| `D-02` | `SCR-06` | `F-005` | `GET` | `/api/v1/marts/latest/` | `api_dashboard.MartLatestView` | `inspections_martsnapshot` | 관리자 | 최신 `MartSnapshot` 생성 시각·요약 조회 |
| `D-03` | `SCR-06` | `F-005` | `GET` | `/api/v1/dashboard/summary/` | `api_dashboard.SummaryView` | `inspections_martsnapshot`, `mart_shift`, `mart_defect_type`, `mart_model` | 관리자 | 기간별 KPI 요약 카드 조회 |
| `D-04` | `SCR-06` | `F-005` | `GET` | `/api/v1/dashboard/shifts/?from=&to=` | `api_dashboard.ShiftsView` | `inspections_martsnapshot`, `mart_shift` | 관리자 | 교대별 검사 현황 (`mart_shift`) |
| `D-05` | `SCR-06` | `F-005` | `GET` | `/api/v1/dashboard/defect-types/?from=&to=` | `api_dashboard.DefectTypesView` | `inspections_martsnapshot`, `mart_defect_type` | 관리자 | 이물 유형별 검출 현황 (`mart_defect_type`) |
| `D-06` | `SCR-06` | `F-005` | `GET` | `/api/v1/dashboard/devices/?from=&to=` | `api_dashboard.DevicesView` | `inspections_martsnapshot`, `mart_device` | 관리자 | 장치별 검사·판정보류 현황 (`mart_device`) |
| `D-07` | `SCR-06` | `F-005` | `GET` | `/api/v1/dashboard/models/?from=&to=` | `api_dashboard.ModelsView` | `inspections_martsnapshot`, `mart_model` | 관리자 | 모델별 추론 수·평균 응답시간 (`mart_model`) |
| `D-08` | `SCR-06` | `F-005` | `GET` | `/api/v1/dashboard/failures/?from=&to=` | `api_dashboard.FailuresView` | `inspections_inspectionjob`, `inspections_device` | 관리자 | 최근 작업 실패(`FAILED`) 로그 목록 조회 |
| `F-01` | *(내부 호출)* | `F-003` | `POST` | `FastAPI /predict` *(내부)* | `ai-server/main.py` (`predict`) | *(DB 접근 없음)* | 서버 내부 | YOLO 객체검출 + 밝기/블러 품질 지표 산출 |
| `F-02` | *(내부 호출)* | `F-003` | `GET` | `FastAPI /health` *(내부)* | `ai-server/main.py` (`health`) | *(DB 접근 없음)* | 서버 내부 | AI 서버 상태 및 로드된 모델 버전 확인 |

> 브라우저는 FastAPI(`F-01`, `F-02`)를 직접 호출하지 않으며, 반드시 Django DRF API를 경유한다.

---

## 2. 업무 API 상세 명세 (실제 Serializer · View JSON 기준)

### 2-1. 라인 제어 (`L-01~03` · 화면 `SCR-03` · 기능 `F-003`)
- **`L-03` `GET /api/v1/lines/`** · **`L-01` `POST /api/v1/lines/{id}/start/`** · **`L-02` `POST /api/v1/lines/{id}/stop/`**
  - 오류: 담당 라인 아님 → `403` (`NOT_ASSIGNED_LINE`), 사용 중지 라인 → `403` (`LINE_DISABLED`), 이미 운전 중 → `409` (`LINE_ALREADY_RUNNING`).
  - **Response (`200 OK`, `DeviceSerializer` — `L-03`은 배열, `L-01`/`L-02`는 단일 객체):**
    ```json
    {
      "id": 1,
      "device_id": "LINE1-CAM01",
      "name": "1라인 카메라 1",
      "line_name": "LINE1",
      "device_type": "conveyor_sim",
      "is_running": true,
      "is_active": true,
      "last_seen_at": "2026-12-10T01:20:00Z"
    }
    ```

### 2-2. AI 검사 실행 · 결과 · 이력 · NG 조치 (`I-01~06` · 화면 `SCR-03`, `SCR-04` · 기능 `F-003`, `F-004`)
- **`I-01` `POST /api/v1/inspections/` (`InspectionCreateView`)**
  - **Request (`multipart/form-data`)**: `device_id`, `input_ref`(원본 파일명), `file`(검사 이미지 1장, 20MB 이하).
  - **이미지 보관**: `MEDIA_ROOT/inspect/<device_id>_<YYYYmmdd-HHMMSS>_<난수>.<확장자>` 저장 후 `InspectionJob.input_ref`에 기록.
  - **이미지 없음 → `400 IMAGE_REQUIRED`** (Job 미생성). 20MB 초과 → `400 IMAGE_TOO_LARGE`. 운영 기본값에서 수동 `detections` 입력 시 `400 MANUAL_INPUT_DISABLED`.
  - **FAILED `error_message`**: `IMAGE_NOT_FOUND` · `AI_SERVER_UNAVAILABLE` · `AI_TIMEOUT` · `AI_INVALID_IMAGE` · `AI_MODEL_NOT_READY` · `AI_SERVER_ERROR` · `AI_BAD_RESPONSE`.
  - **Response (`201 Created`, 성공 시 — 실패 시 `status: "FAILED"`, `event: null`):**
    ```json
    {
      "job_id": "550e8400-e29b-41d4-a716-446655440000",
      "status": "SUCCESS",
      "error_message": null,
      "event": {
        "id": 12,
        "event_id": "EVT-20261210-0012",
        "job_id": "550e8400-e29b-41d4-a716-446655440000",
        "device_id": "LINE1-CAM01",
        "line_name": "LINE1",
        "input_ref": "inspect/LINE1-CAM01_20261210-102000_a1b2c3.jpg",
        "ai_model": "yolo11s_cabbage:exp050",
        "decision_rule_version": "v1.0",
        "predicted_label": "insect",
        "confidence": 0.91,
        "decision": "NG",
        "final_decision": null,
        "effective_decision": "NG",
        "reviewed_by": null,
        "reviewed_at": null,
        "review_reason": null,
        "action_type": null,
        "action_by": null,
        "action_at": null,
        "reasons": ["벌레류 0.91"],
        "details": {"image_width": 4848, "image_height": 2704, "inference_ms": 47.2, "mean_brightness": 128.4, "blur_score": 145.2},
        "captured_at": "2026-12-10T01:20:00Z",
        "recorded_at": "2026-12-10T01:20:00Z",
        "detections": [
          {"class_id": 3, "class_name": "insect", "class_label_ko": "벌레류", "confidence": 0.91, "bbox": [0.412, 0.285, 0.498, 0.360]}
        ]
      }
    }
    ```
- **`I-02` `GET /api/v1/events/{event_id}/` (`EventDetailView`)**: 위 `event` 객체 반환 (`200 OK`, 미존재 시 `404`).
- **`I-03` `GET /api/v1/events/?date=&shift=&line=&decision=&page=&page_size=` (`EventListView`)**: 페이지네이션 목록 반환 (`{ "count", "page", "page_size", "results": [ ...event ] }`).
- **`I-05` `GET /api/v1/jobs/{job_id}/` (`JobDetailView`)**:
  ```json
  {
    "id": "550e8400-e29b-41d4-a716-446655440000",
    "device_id": "LINE1-CAM01",
    "line_name": "LINE1",
    "user": "worker01",
    "task": "cabbage_inspection",
    "status": "SUCCESS",
    "input_ref": "inspect/LINE1-CAM01_20261210-102000_a1b2c3.jpg",
    "request_id": "11111111-2222-3333-4444-555555555555",
    "durations_ms": {"ai_http": 58.3, "total": 92.1},
    "error_message": null,
    "retry_of": null,
    "event_id": "EVT-20261210-0012",
    "created_at": "2026-12-10T01:20:00Z"
  }
  ```
- **`I-06` `POST /api/v1/events/{id}/action/` (`EventActionView`)**:
  - **Request**: `{ "action_type": "REMOVED" }` *(허용값: `"REMOVED"` | `"REINSERTED"`, `InferenceEvent.ActionType` 일치)*
  - **Response (`200 OK`)**: 갱신된 `InferenceEventSerializer` JSON (`action_type`, `action_by`, `action_at` 포함).

### 2-3. 교대 인수인계 (`H-01~03` · 화면 `SCR-05` · 기능 `F-004`, `F-005`)
- **`H-01` `GET /api/v1/handover/?date=YYYY-MM-DD&shift=DAY&line=LINE1` (`HandoverView`)**:
  ```json
  {
    "date": "2026-12-10",
    "shift": "DAY",
    "line": "LINE1",
    "summary": {"total": 24, "ok": 20, "ng": 3, "unknown": 1, "ng_rate_pct": 13.0, "failed_job": 1},
    "top_defects": [{"class_id": 3, "class_name": "insect", "class_label_ko": "벌레류", "count": 2}],
    "issues": [{"type": "UNKNOWN", "id": 15, "event_id": "EVT-...", "time": "2026-12-10T02:10:00Z", "reason": "초점 흐림"}],
    "note": {"id": 1, "date": "2026-12-10", "shift": "DAY", "line": "LINE1", "device_id": "LINE1-CAM01", "note": "2호 조명 점검 필요", "written_by": "worker01", "written_at": "2026-12-10T06:50:00Z", "confirmed_by": null, "confirmed_at": null}
  }
  ```
- **`H-02` `POST /api/v1/handover/` (`HandoverView`)**:
  - **Request**: `{ "date": "2026-12-10", "shift": "DAY", "line": "LINE1", "note": "2호 조명 점검 필요" }`
  - **Response (`201 Created`)**: `HandoverNoteSerializer` JSON (이미 확인 잠금 시 `409 HANDOVER_LOCKED`).
- **`H-03` `POST /api/v1/handover/{id}/confirm/` (`HandoverConfirmView`)**: 관리자 전용, `confirmed_by`·`confirmed_at` 기록 후 `HandoverNoteSerializer` 반환 (`200 OK`, 일반 사용자 `403`).

### 2-4. 판정 검토 (`R-01~03` · 화면 `SCR-08`, `SCR-06` · 기능 `F-005` — 관리자 전용)
- **`R-01` `GET /api/v1/review/?type=unknown|failed` (`ReviewListView`)**: 미확정 `UNKNOWN` Event 목록(`InferenceEventSerializer`) 또는 `FAILED` Job 목록(`InspectionJobSerializer`) 반환 (`200 OK`).
- **`R-02` `POST /api/v1/events/{id}/review/` (`EventReviewView`)**:
  - **Request**: `{ "final_decision": "NG", "review_reason": "경계 구간 육안 확인 결과 벌레 확정" }` *(사유 누락 시 `400`)*
  - **Response (`200 OK`)**: 갱신된 `InferenceEventSerializer` JSON (`final_decision`, `effective_decision`, `reviewed_by`, `reviewed_at`, `review_reason` 반영).
- **`R-03` `POST /api/v1/jobs/{job_id}/retry/` (`JobRetryView`)**:
  - 원래 `FAILED` Job은 유지하고 동일 `input_ref`로 새 Job(`retry_of`) 생성 후 동기 재추론 실행 (`201 Created`, 응답 형식은 `I-01`과 동일).

---

## 3. 관리자 통계 API (`D-01` ~ `D-08` · 화면 `SCR-06` · 기능 `F-005` — 관리자 전용)

- 공통 검증: `from > to` 또는 31일 초과 시 `400 Bad Request`. 분모가 0인 비율은 `null` 반환(화면에서 `N/A` 표시).
- **`D-01` `POST /api/v1/marts/refresh/` (`MartRefreshView`)** & **`D-02` `GET /api/v1/marts/latest/` (`MartLatestView`)**:
  ```json
  {
    "id": 3,
    "generated_at": "2026-12-10T01:30:00Z",
    "source_count": 68,
    "output_dir": "lakehouse/gold",
    "range": {"from": "2026-12-01", "to": "2026-12-10"},
    "rows": {"mart_shift": 12, "mart_defect_type": 18, "mart_device": 10, "mart_model": 5}
  }
  ```
- **`D-03` `GET /api/v1/dashboard/summary/?from=&to=&shift=` (`SummaryView`)**:
  ```json
  {
    "shift": null, "total": 68, "ok": 50, "ng": 14, "unknown": 4,
    "ng_rate_pct": 21.9, "unknown_rate_pct": 5.9,
    "finished_job_count": 70, "failed_job_count": 2, "job_fail_rate_pct": 2.9,
    "avg_ai_http_ms": 54.2, "confirmed_defect_count": 19,
    "reviewed_count": 3, "review_correction_rate_pct": 66.7, "ng_action_rate_pct": 85.7
  }
  ```
- **`D-04` `GET /api/v1/dashboard/shifts/?from=&to=` (`ShiftsView`)**:
  ```json
  {
    "rows": [{"date": "2026-12-10", "shift": "DAY", "ok": 20, "ng": 3, "unknown": 1, "total": 24, "ng_rate_pct": 13.0, "failed_job_count": 1}],
    "by_shift": [{"shift": "DAY", "ok": 20, "ng": 3, "unknown": 1, "total": 24, "ng_rate_pct": 13.0}]
  }
  ```
- **`D-05` `GET /api/v1/dashboard/defect-types/?from=&to=` (`DefectTypesView`)**:
  ```json
  { "items": [{"class_id": 6, "class_name": "green_onion_pepper", "class_label_ko": "파·고추", "count": 9}], "total": 19 }
  ```
- **`D-06` `GET /api/v1/dashboard/devices/?from=&to=` (`DevicesView`)**:
  ```json
  { "items": [{"device_id": "LINE1-CAM01", "line_name": "LINE1", "total": 40, "ng": 8, "unknown": 2, "unknown_rate_pct": 5.0}] }
  ```
- **`D-07` `GET /api/v1/dashboard/models/?from=&to=` (`ModelsView`)**:
  ```json
  { "items": [{"model_key": "yolo11s_cabbage", "model_version": "exp050", "event_count": 68, "avg_ai_http_ms": 54.2, "avg_inference_ms": 47.5}] }
  ```
- **`D-08` `GET /api/v1/dashboard/failures/?from=&to=&page=&page_size=` (`FailuresView`)**:
  ```json
  {
    "count": 2, "page": 1, "page_size": 10, "num_pages": 1,
    "items": [{"id": "550e8400-...", "device_id": "LINE1-CAM01", "line_name": "LINE1", "error_message": "AI_TIMEOUT", "request_id": "11111111-...", "created_at": "2026-12-10T01:15:00Z"}]
  }
  ```

---

## 4. 회원가입 · 세션 인증 API (`A-01`, `A-02`, `A-05`, `A-06` · 화면 `SCR-01`, `SCR-02` · 기능 `F-001`, `F-002`)

### `A-01` 회원가입 신청 (`POST /api/v1/auth/signup/` · `SignupView`)
- **Request**: `{ "username": "worker01", "password": "********", "password2": "********" }` *(CSRF 토큰 포함)*
- **Response (`201 Created`)**: `{ "id": 3, "username": "worker01", "approval_status": "PENDING", "message": "가입 신청이 접수되었습니다. 관리자 승인 후 로그인할 수 있습니다." }`
- **오류 (`400`)**: 아이디 중복, 비밀번호 규칙 위반(8자 미만), `password != password2`

### `A-02` 로그인 (`POST /api/v1/auth/login/` · `LoginView`)
- **Request**: `{ "username": "worker01", "password": "********" }` *(CSRF 토큰 포함)*
- **Response (`200 OK`, `UserMeSerializer`)**: Django `sessionid` 쿠키 설정 +
  ```json
  {
    "id": 3,
    "username": "worker01",
    "is_staff": false,
    "approval_status": "APPROVED",
    "assigned_lines": [{"id": 1, "device_id": "LINE1-CAM01", "name": "1라인 카메라 1", "line_name": "LINE1"}]
  }
  ```
- **오류**: 아이디/비밀번호 불일치(`401`), `PENDING`/`REJECTED`/비활성 계정(`403`, 사유별 메시지 구분)

### `A-05` 내 정보 조회 (`GET /api/v1/auth/me/` · `MeView`) & `A-06` 로그아웃 (`POST /api/v1/auth/logout/` · `LogoutView`)
- **내 정보 (`A-05`)**: 위 `UserMeSerializer` JSON 반환 (미로그인 시 `403`).
- **로그아웃 (`A-06`)**: Django `logout(request)`로 서버 세션 종료 후 `204 No Content` 반환.

---

## 5. API별 인증 및 접근 권한 요약

> 모든 `POST`/`PUT`/`PATCH`/`DELETE` 요청은 브라우저 쿠키의 `csrftoken` 값을 `X-CSRFToken` 헤더에 담아 전송한다 (`credentials: "same-origin"`).

| 권한 수준 | DRF Permission | 대상 API | 위반 시 응답 |
| --- | --- | --- | :---: |
| 공개 | `AllowAny` | `A-01`, `A-02` | - |
| 로그인 사용자 | `IsAuthenticated` | `A-05`, `A-06`, `L-03`, `I-02`, `I-03`, `I-05`, `H-01`, `H-02` | `401` / `403` |
| 담당 라인 제한 | `IsAuthenticated` + `accessible_device_ids()` 검증 | `L-01`, `L-02`, `I-01`, `I-06` (작업자 담당 라인 외 차단) | `403 Forbidden` |
| 관리자 전용 | `IsAdminStaff` (`is_staff = TRUE`) | `H-03`, `R-01~03`, `D-01~08`, `/admin/` | `403 Forbidden` |

---

## 6. FastAPI 내부 AI 추론 API 상세 명세 (7회차 추가)

> 브라우저는 FastAPI(`http://127.0.0.1:8001`)를 직접 호출하지 않으며, Django 서버(`drf/kimchi/ai_client.py` · `services.py`)만 내부 HTTP로 호출한다. FastAPI는 순수 객체검출 추론과 이미지 품질 지표 산출만 전담하며, OK/NG/UNKNOWN 판정 및 DB 저장은 Django가 전담한다.

### `F-02` AI 서버 상태 확인 (`GET http://127.0.0.1:8001/health`)
- **역할**: FastAPI 서버 기동 여부 및 `best.pt` 모델 로딩 준비 상태 확인
- **Response (`200 OK`)**:
  ```json
  {
    "status": "ok",
    "model_ready": true,
    "model_key": "yolo11s_cabbage",
    "model_version": "exp050",
    "weight_path": "models/best.pt",
    "imgsz": 2240,
    "conf": 0.25,
    "classes": {"0": "leaf_paper", "1": "plastic_stone_metal", "2": "branch", "3": "insect", "4": "rubber_glove_unused", "5": "disease_browning", "6": "green_onion_pepper"}
  }
  ```
- **모델 미준비 시**: `503 Service Unavailable` (`model_ready: false`)

### `F-01` 배추 이미지 이물검출 추론 (`POST http://127.0.0.1:8001/predict`)
- **참조 기능 ID**: `F-003` (AI 검사 시작) · **참조 화면 ID**: `SCR-03`
- **Request**: `multipart/form-data`, `file` 필드에 검사 이미지 1장 (`jpg`/`jpeg`/`png`, 20MB 이하)
- **추론 설정 (교과 8 Final 확정값)**: 모델 `exp050`(YOLO11s) · `imgsz 2240` · `conf 0.25` · `iou` 기본값 `0.7`
- **Response (`200 OK`)**:
  ```json
  {
    "model_key": "yolo11s_cabbage",
    "model_version": "exp050",
    "detections": [
      {"class_id": 3, "class_name": "insect", "confidence": 0.91, "bbox": [0.412, 0.285, 0.498, 0.360]}
    ],
    "details": {
      "image_width": 4848,
      "image_height": 2704,
      "inference_ms": 47.2,
      "mean_brightness": 128.4,
      "blur_score": 145.2
    }
  }
  ```
- **오류 기준**: `400`(이미지 손상·미지원 형식), `413`(20MB 초과), `422`(`file` 누락), `503`(모델 미로딩), `500`/타임아웃(Django `InspectionJob.status = 'FAILED'`).
