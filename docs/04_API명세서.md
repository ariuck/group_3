# 04. API 명세서

> **프로젝트명:** 배추 이물검출 AI 서빙 및 품질 분석 시스템 (3조 김치워리어)  
> **문서 버전:** v1.2 (7회차 — FastAPI 내부 추론 API `F-01`·`F-02`, `I-01` 이미지 입력·`R-03` 재추론 반영)  
> **최종 수정일:** 2026-12-08

---

## 1. API 목록 (전체 요약)

| 분류 | API ID | 기능 ID | 화면 ID | Method | Endpoint | 권한 | 요약 |
| --- | --- | --- | --- | :---: | --- | --- | --- |
| 인증 | `A-01` | `F-001` | SCR-01 | `POST` | `/api/v1/auth/signup/` | 공개 | 회원가입 신청 (`PENDING` 저장) |
| 인증 | `A-02` | `F-002` | SCR-02 | `POST` | `/api/v1/auth/login/` | 공개 | 로그인 (Django 세션 쿠키 발급) |
| 인증 | `A-05` | `F-002` | — (화면 미호출) | `GET` | `/api/v1/auth/me/` | 로그인 | 현재 로그인 사용자 정보·권한·담당 라인 조회 |
| 인증 | `A-06` | `F-002` | 공통 헤더 (SCR-03~08) | `POST` | `/api/v1/auth/logout/` | 로그인 | 로그아웃 (Django 세션 종료) |
| 라인 | `L-01` | `F-003` | SCR-03 | `POST` | `/api/v1/lines/{id}/start/` | 작업자(담당) | 모의 컨베이어 라인 검사 시작 |
| 라인 | `L-02` | `F-003` | SCR-03 | `POST` | `/api/v1/lines/{id}/stop/` | 작업자(담당) | 라인 검사 정지 |
| 라인 | `L-03` | `F-003` | SCR-03, SCR-05 | `GET` | `/api/v1/lines/` | 로그인 | 담당(또는 전체) 라인·장치·모델·기준 상태 조회 |
| 검사 | `I-01` | `F-003` | SCR-03 | `POST` | `/api/v1/inspections/` | 내부/로그인 | 이미지 추론 요청 (FastAPI 호출 → 판정·저장) |
| 검사 | `I-02` | `F-004` | SCR-04 | `GET` | `/api/v1/events/{event_id}/` | 로그인 | 특정 검사 결과 상세(BBox·검출 객체·근거) 조회 |
| 검사 | `I-03` | `F-004` | SCR-03, SCR-04 | `GET` | `/api/v1/events/` | 로그인 | 검사 이력 목록 조회 (날짜·교대·라인·판정 필터) |
| 검사 | `I-05` | `F-003` | — (화면 미호출) | `GET` | `/api/v1/jobs/{job_id}/` | 로그인 | 검사 작업 상태(`PENDING`/`SUCCESS`/`FAILED`) 조회 |
| 검사 | `I-06` | `F-003` | SCR-03 | `POST` | `/api/v1/events/{id}/action/` | 작업자 | NG 판정 건 작업자 조치(`REMOVE`/`REINPUT`) 기록 |
| 인수인계 | `H-01` | `F-004` | SCR-05 | `GET` | `/api/v1/handover/` | 로그인 | 날짜·교대·라인별 인수인계 보고서 조회 |
| 인수인계 | `H-02` | `F-004` | SCR-05 | `POST` | `/api/v1/handover/` | 로그인 | 교대 인수인계 메모 저장/덮어쓰기 |
| 인수인계 | `H-03` | `F-005` | SCR-05 | `POST` | `/api/v1/handover/{id}/confirm/` | 관리자 | 관리자 인수인계 메모 확인 기록 |
| 판정검토 | `R-01` | `F-005` | SCR-08 | `GET` | `/api/v1/review/?type=unknown\|failed` | 관리자 | 판정보류 Event / 작업실패 Job 대기 목록 조회 |
| 판정검토 | `R-02` | `F-005` | SCR-08 | `POST` | `/api/v1/events/{id}/review/` | 관리자 | 판정보류 최종 확정(`OK`/`NG` + 정정 사유 필수) |
| 판정검토 | `R-03` | `F-005` | SCR-08 | `POST` | `/api/v1/jobs/{id}/retry/` | 관리자 | 실패 Job 동일 이미지 재시도 (새 Job 생성) |
| 대시보드 | `D-01` | `F-005` | SCR-06 | `POST` | `/api/v1/marts/refresh/` | 관리자 | Lakehouse · Data Mart 갱신 실행 |
| 대시보드 | `D-02` | `F-005` | SCR-06 | `GET` | `/api/v1/marts/latest/` | 관리자 | 최신 `MartSnapshot` 생성 시각·요약 조회 |
| 대시보드 | `D-03` | `F-005` | SCR-06 | `GET` | `/api/v1/dashboard/summary/` | 관리자 | 기간별 KPI 요약 카드 5종 조회 |
| 대시보드 | `D-04` | `F-005` | SCR-06 | `GET` | `/api/v1/dashboard/shifts/?from=&to=` | 관리자 | 교대별 검사 현황 (`mart_shift`) |
| 대시보드 | `D-05` | `F-005` | SCR-06 | `GET` | `/api/v1/dashboard/defect-types/?from=&to=` | 관리자 | 이물 유형별 검출 현황 (`mart_defect_type`) |
| 대시보드 | `D-06` | `F-005` | SCR-06 | `GET` | `/api/v1/dashboard/devices/?from=&to=` | 관리자 | 장치별 검사·판정보류 현황 (`mart_device`) |
| 대시보드 | `D-07` | `F-005` | SCR-06 | `GET` | `/api/v1/dashboard/models/?from=&to=` | 관리자 | 모델별 추론 수·평균 응답시간 (`mart_model`) |
| 대시보드 | `D-08` | `F-005` | SCR-06 | `GET` | `/api/v1/dashboard/failures/?from=&to=` | 관리자 | 최근 작업 실패(`FAILED`) 로그 목록 조회 |
| 내부 AI | `F-01` | `F-003` | — (내부: Django → FastAPI) | `POST` | `FastAPI /predict` *(내부)* | 서버 내부 | YOLO 객체검출 + 밝기/블러 품질 지표 산출 |
| 내부 AI | `F-02` | `F-003` | — (내부) | `GET` | `FastAPI /health` *(내부)* | 서버 내부 | AI 서버 상태 및 로드된 모델 버전 확인 |

> 브라우저는 FastAPI(`F-01`, `F-02`)를 직접 호출하지 않으며, 반드시 Django DRF API를 경유한다.
>
> **화면 ID 기준 (중간검사 보완, 2026-12-10)**: 각 화면의 JS(`static/kimchi/js/*.js`, `dashboard.html`)가 실제로 호출하는 API 로 적었다. `A-05`(내 정보)와 `I-05`(작업 상태)는 현재 어느 화면도 호출하지 않는다 (서버 템플릿이 사용자 정보를 표시하고, 검사는 동기 처리라 `I-01` 응답에 결과가 담긴다). 10회차 비동기 전환 시 `I-05` 를 `SCR-03` 상태 조회(Polling)에 연결한다.
>
> **ID 표기 주의**: 내부 AI API `F-01`·`F-02` 는 기능 ID `F-001`~`F-005` 와 접두어가 같아 헷갈릴 수 있다. 이름을 바꿀 경우 팀 합의 후 `AI-01`·`AI-02` 등으로 통일한다.

---

## 2. 업무 API 상세 명세

### 2-1. 라인 제어 및 검사 실행 (`L-01~03`, `I-01~06`)
- **`L-01` `POST /api/v1/lines/{id}/start/`**: 담당 라인 확인 후 `is_running = TRUE` 전환.
  - 오류: 담당 라인 아님 → `403` (`NOT_ASSIGNED_LINE`), 사용 중지 라인 → `403` (`LINE_DISABLED`), 이미 운전 중 → `200`/`409` (`LINE_ALREADY_RUNNING`).
- **`L-02` `POST /api/v1/lines/{id}/stop/`**: `is_running = FALSE` 전환 (이미 생성된 Job은 끝까지 처리).
- **`I-01` `POST /api/v1/inspections/`**: `InspectionJob` 생성 → FastAPI 추론 → Django 판정 규칙(`rule_version`) 적용 → `InferenceEvent` + `DetectionResult`(`>= 0.25`) 저장 → `201 Created`. AI 서버 오류/타임아웃 시 `Job.status = 'FAILED'`, `event = null` 반환.
  - **Request (7회차)**: `multipart/form-data` — `device_id`, `input_ref`(원본 파일명), `file`(검사 이미지 1장, 20MB 이하).
  - **이미지 보관**: Django가 `MEDIA_ROOT/inspect/<device_id>_<YYYYmmdd-HHMMSS>_<난수>.<확장자>` 로 저장하고, 그 경로(`inspect/...`)를 `InspectionJob.input_ref` 에 기록한다 (사용자 파일명을 서버 경로로 쓰지 않음). 이미지 파일은 Git 에 올리지 않는다.
  - **이미지 없음 → `400 IMAGE_REQUIRED`** (Job 미생성). 20MB 초과 → `400 IMAGE_TOO_LARGE`. 이미지 없이 OK 로 저장하는 Mock 경로는 없다.
  - **시뮬레이터 입력**: 요청 본문의 `detections`·`details`·`ai_http_ms`·`simulate_error` 는 판정 규칙 테스트 전용이다. `AI_ALLOW_MANUAL_DETECTIONS=1` 일 때만 받고, 기본값(운영)에서는 `400 MANUAL_INPUT_DISABLED`.
  - **FAILED `error_message`**: `IMAGE_NOT_FOUND` · `AI_SERVER_UNAVAILABLE`(연결 실패) · `AI_TIMEOUT`(10초 초과) · `AI_INVALID_IMAGE`(FastAPI 400·413·422) · `AI_MODEL_NOT_READY`(503) · `AI_SERVER_ERROR`(그 밖의 오류) · `AI_BAD_RESPONSE`(응답이 6장 `F-01` 형식이 아님 — Class 0~6, confidence·bbox 0~1 확인).
- **`I-03` `GET /api/v1/events/?date=&shift=&line=&decision=`**: 날짜·교대·라인·판정 필터 조회 (`200 OK`).
- **`I-02` `GET /api/v1/events/{event_id}/`**: 해당 `event_id`의 BBox·검출 객체 목록·판정 근거 상세 반환 (`200 OK`, 미존재 시 `404`).
- **`I-06` `POST /api/v1/events/{id}/action/`**: 요청 `{ "action_type": "REMOVE" | "REINPUT" }` → NG 조치 기록 (`200 OK`).

### 2-2. 교대 인수인계 (`H-01~03`)
- **`H-01` `GET /api/v1/handover/?date=YYYY-MM-DD&shift=DAY&line=LINE1`**: 요약 카드(`total`, `ok`, `ng`, `unknown`, `ng_rate_pct`, `failed_job`), 이물 TOP 3, 특이사항(`UNKNOWN`/`FAILED`), 메모 반환 (`200 OK`).
- **`H-02` `POST /api/v1/handover/`**: 요청 `{ "date", "shift", "line", "note" }` → 같은 날짜·교대·라인 메모 저장/덮어쓰기 (`200`/`201`).
- **`H-03` `POST /api/v1/handover/{id}/confirm/`**: 관리자 전용, `confirmed_by`·`confirmed_at` 기록 (`200 OK`, 일반 사용자 `403`).

### 2-3. 판정 검토 (`R-01~03` — 관리자 전용)
- **`R-01` `GET /api/v1/review/?type=unknown|failed`**: 미확정 `UNKNOWN` Event 또는 `FAILED` Job 목록을 오래된 순으로 반환 (`200 OK`).
- **`R-02` `POST /api/v1/events/{id}/review/`**: 요청 `{ "final_decision": "OK" | "NG", "review_reason": "필수 사유" }` → 확정 저장 (`review_reason` 누락 시 `400`).
- **`R-03` `POST /api/v1/jobs/{id}/retry/`**: 원래 `FAILED` Job은 유지하고 동일 `input_ref`로 새 Job(`retry_of`) 생성·재요청 (`201`/`202`). 이미 재시도한 Job 을 다시 재시도하면 `409` (`ALREADY_RETRIED`) — *8회차 추가 (중복 재시도 방지)*
  - **7회차**: 새 Job 을 동기로 바로 처리한다 — `MEDIA_ROOT` 에 저장된 같은 이미지를 FastAPI 로 다시 보내 판정·저장. 이미지가 없으면 새 Job 도 `FAILED`(`IMAGE_NOT_FOUND`)로 남긴다.

---

## 3. 관리자 통계 API (`D-01` ~ `D-08`)

- **`D-01` `POST /api/v1/marts/refresh/`**: 운영 DB → Bronze → Silver → Gold Mart 4종 생성 → 정합성 검증 통과 시 `MartSnapshot` 기록 (`200`/`201`).
- **`D-02` `GET /api/v1/marts/latest/`**: 가장 최근 `MartSnapshot`의 `generated_at`, `source_count`, `summary` 반환.
- **`D-03` ~ `D-08` `GET /api/v1/dashboard/.../?from=YYYY-MM-DD&to=YYYY-MM-DD`**:
  - 공통 검증: `from > to` 또는 31일 초과 시 `400 Bad Request`.
  - 분모가 0인 비율(`ng_rate_pct`, `job_fail_rate_pct`)은 `null` 반환(화면에서 `N/A` 표시).

---

## 4. 회원가입 · 세션 인증 API (5회차 반영)

### `A-01` 회원가입 신청 (`POST /api/v1/auth/signup/`)
- **Request**: `{ "username": "worker01", "password": "********", "password2": "********" }` *(CSRF 토큰 포함)*
- **Response (`201 Created`)**: `{ "id": 3, "username": "worker01", "approval_status": "PENDING", "message": "가입 신청이 접수되었습니다. 관리자 승인 후 로그인할 수 있습니다." }`
- **오류 (`400`)**: 아이디 중복, 비밀번호 규칙 위반, `password != password2`

### `A-02` 로그인 (`POST /api/v1/auth/login/`)
- **Request**: `{ "username": "worker01", "password": "********" }` *(CSRF 토큰 포함)*
- **Response (`200 OK`)**: Django `sessionid` 쿠키 설정 + `{ "user": { "id": 3, "username": "worker01", "is_staff": false } }`
- **오류**: 아이디/비밀번호 불일치(`401`), `PENDING`/`REJECTED`/비활성 계정(`403`, 사유별 메시지 구분)

### `A-05` 내 정보 조회 (`GET /api/v1/auth/me/`) & `A-06` 로그아웃 (`POST /api/v1/auth/logout/`)
- **내 정보 (`A-05`)**: 세션 인증된 사용자의 `id`, `username`, `is_staff`, 담당 라인 목록 반환 (미로그인 시 `401`/`403`)
- **로그아웃 (`A-06`)**: Django `logout(request)`로 서버 세션 종료 후 `200`/`204` 반환 (브라우저는 `/login/` 이동)

---

## 5. API별 인증 및 접근 권한 요약 (5회차 보완)

> 모든 `POST`/`PUT`/`PATCH`/`DELETE` 요청은 브라우저 쿠키의 `csrftoken` 값을 `X-CSRFToken` 헤더에 담아 전송한다 (`credentials: "same-origin"`).

| 권한 수준 | DRF Permission | 대상 API | 위반 시 응답 |
| --- | --- | --- | :---: |
| 공개 | `AllowAny` | `A-01`, `A-02` | - |
| 로그인 사용자 | `IsAuthenticated` | `A-05`, `A-06`, `L-01~03`, `I-02~06`, `H-01~02` | `401` / `403` |
| 담당 라인 제한 | `IsAuthenticated` + 소유/라인 검증 | `L-01`, `L-02` (작업자 담당 라인 외 차단) | `403 Forbidden` |
| 관리자 전용 | `IsAdminUser` (`is_staff = TRUE`) | `H-03`, `R-01~03`, `D-01~08`, `/admin/` | `403 Forbidden` |

---

## 6. FastAPI 내부 AI 추론 API 상세 명세 (7회차 추가)

> 브라우저는 FastAPI(`http://127.0.0.1:8001`)를 직접 호출하지 않으며, Django 서버(`drf/kimchi/services.py`)만 내부 HTTP로 호출한다. FastAPI는 순수 객체검출 추론과 이미지 품질 지표 산출만 전담하며, OK/NG/UNKNOWN 판정 및 DB 저장은 Django가 전담한다.

### `F-02` AI 서버 상태 확인 (`GET http://127.0.0.1:8001/health`)
- **역할**: FastAPI 서버 기동 여부 및 `final_best.pt` 모델 로딩 준비 상태 확인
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
- **참조 기능 ID**: `F-003` (AI 검사 시작)
- **Request**: `multipart/form-data`, `file` 필드에 검사 이미지 1장 (`jpg`/`jpeg`/`png`, 20MB 이하 — 실제 촬영본 4848×2704 약 3MB)
- **추론 설정 (교과 8 Final 확정값, 임의 변경 금지)**: 모델 `exp050`(YOLO11s) · `imgsz 2240` · `conf 0.25` · `iou` 기본값 0.7 — 근거 `ai/subject8/reports/final_model_selection.md`. 서버 시작 시 모델을 한 번 로딩·예열하고 요청마다 재사용한다.
- **Response (`200 OK`)**:
  ```json
  {
    "model_key": "yolo11s_cabbage",
    "model_version": "exp050",
    "detections": [
      {"class_id": 3, "class_name": "insect", "confidence": 0.91, "bbox": [0.412, 0.285, 0.498, 0.360]}
    ],
    "details": {
      "image_width": 1920,
      "image_height": 1080,
      "inference_ms": 42.5,
      "mean_brightness": 128.4,
      "blur_score": 145.2
    }
  }
  ```
- **데이터 기준**:
  - `confidence`: `0.0 ~ 1.0` (`conf >= 0.25` 검출 반환, 검출 없음은 정상 응답으로 `detections: []`)
  - `bbox`: 원본 이미지 대비 정규화 좌표 `[x1, y1, x2, y2]` (`0.0 ~ 1.0`)
  - `mean_brightness`: 원본 흑백 평균 (`0 ~ 255`)
  - `blur_score`: **가로 1280 으로 줄인 흑백 이미지**의 Laplacian 분산. 원본(4848×2704)에서 계산하면 선명한 사진도 24 ~ 29 로 낮게 나와 판정 기준에 모두 걸리므로, 해상도와 무관하게 같은 기준을 쓰도록 축소 후 계산한다 (Validation 104장: 선명 125 ~ 167, 인공 흐림 3.6 ~ 34.5).
- **오류 기준**:
  - `400 Bad Request`: 이미지 파일 누락·손상·지원하지 않는 형식 (Django는 `FAILED` 또는 오류 안내 처리, 절대 `OK`로 저장하지 않음)
  - `413 Content Too Large`: 20MB 초과
  - `422 Unprocessable Entity`: multipart `file` 필드 누락
  - `503 Service Unavailable`: 모델 미로딩 상태
  - `500 Internal Server Error` / 타임아웃: 추론 실패 (Django `InspectionJob.status = 'FAILED'`, `error_message` 기록)
