# API 클라이언트 컬렉션 (Insomnia · Postman 공용)

김치워리어 Django REST API v1 의 **업무 API 28개**와 **Edge AI 추론 서버(Jetson 배포 대상) API 2개**를 Insomnia · Postman 에서 바로 실행하도록 묶은 컬렉션이다.
로그인 한 번이면 토큰 · 라인 · `job_id` · `event_id` 가 다음 요청에 자동으로 이어진다.

| 파일 | 내용 |
| --- | --- |
| [`kimchi_api.postman_collection.json`](kimchi_api.postman_collection.json) | 컬렉션 (Postman Collection v2.1 — Insomnia 도 그대로 Import) |
| [`evidence/ai_inference_curl.md`](evidence/ai_inference_curl.md) | AI 추론 데이터 흐름 터미널(curl) 실행 원문 (`F-02` → `F-01` → `A-02` → `I-01` → `I-05` → `I-02` → `I-07`) |
| [`images/`](images/) | Insomnia 실행 화면 — `01` ~ `08` AI 추론 흐름 (9장), `insomnia_e2e_i07.png` 시연 흐름 (5장) |
| [`../../scripts/gen_api_collection.py`](../../scripts/gen_api_collection.py) | 컬렉션 생성 스크립트 — 요청을 바꿀 때는 JSON 대신 이 파일을 고치고 다시 생성 |

API 상세 명세는 [04_API명세서](../04_API명세서.md), 서버 실행은 [12_서비스배포및운영보고서](../12_서비스배포및운영보고서.md), 검증 기록은 [06_실행검증및연결도](../06_실행검증및연결도.md) 1-7절을 본다.

---

## 1. 한눈에 보기

```mermaid
flowchart LR
    C["Insomnia / Postman<br/>(이 컬렉션)"] -->|"A-02 로그인"| D["Django DRF :8000<br/>/api/v1/"]
    D -->|"access · refresh 발급"| C
    C -->|"Authorization: Bearer access"| D
    D -->|"I-01 접수 202"| R[("Redis 큐")]
    R --> W["Celery Worker"]
    W -->|"POST /predict (사진)"| F["FastAPI AI :8001<br/>YOLO exp050<br/>(PC Docker → Jetson 배포 예정)"]
    F -->|"detections · details JSON"| W
    C -.->|"E 폴더: F-02 /health · F-01 /predict 직접"| F
    W -->|"Job · Event · Detection 저장"| P[("PostgreSQL")]
    D -->|"I-05 · I-02 · I-07 조회<br/>D-01 Mart 갱신"| P
```

- 브라우저 화면(`SCR-01~08`)이 쓰는 API 를 **화면 없이 직접** 호출해 응답 · 상태 코드 · 권한을 확인한다.
- 화면은 FastAPI 를 직접 부르지 않지만, **Edge 장비(Jetson) 점검**용으로 `E` 폴더에서 AI 서버를 직접 호출한다 (7장).

## 2. 사용법 (3단계)

```mermaid
flowchart LR
    S1["① Import<br/>JSON 파일 선택"] --> S2["② 변수 입력<br/>username · password"] --> S3["③ 00 시연 흐름<br/>위에서부터 Send"]
```

| 단계 | Insomnia 13 | Postman |
| --- | --- | --- |
| ① Import | `Import` → `Choose Files` → `kimchi_api.postman_collection.json` → `Scan` → `Import` | `Import` → 파일 선택 |
| ② 계정 입력 | `Base Environment`(로그인한 경우 `Variables` → 연필 아이콘) → `username` · `password` 값 입력 | 컬렉션 → `Variables` 탭 → `username` · `password` |
| ③ 실행 | `00 시연 흐름` 1번부터 차례로 `Send` (`Ctrl + Enter`) | 같음 (또는 `Run collection`) |

- 서버가 먼저 떠 있어야 한다: 저장소 루트에서 `docker compose up -d` → `http://127.0.0.1:8000`.
- 계정이 없으면 `docker compose exec django python manage.py createsuperuser` 로 관리자를 만든다 (`R` · `D` 폴더는 관리자 전용).
- `I-01` 이미지 검사 접수는 Body 의 `file` 칸에서 **배추 사진을 직접 선택**해야 한다 (JPEG/PNG/WEBP, 20MB 이하).
- **Insomnia 계정으로 로그인했다면 `Local Vault` 프로젝트에 Import 한다.** `Cloud Sync` 프로젝트는 변수(비밀번호 포함)가 클라우드에 동기화된다.
- **계정 · 토큰 값이 들어간 상태로 내보내거나(Export) 커밋하지 않는다.** 저장소의 JSON 은 값이 비어 있다. 다 쓴 뒤에는 `username` · `password` · 토큰 값을 지운다.

## 3. 시연 흐름 (`00` 폴더) — 변수가 자동으로 이어지는 순서

`docs/12` 5-1절의 E2E 검증(로그인 → 업로드 → 비동기 추론 → 사진 → Mart)과 같은 순서다.

```mermaid
sequenceDiagram
    autonumber
    participant C as Insomnia
    participant D as Django :8000
    participant W as Worker + FastAPI
    C->>D: POST /auth/login/ (A-02)
    D-->>C: 200 access · refresh · 담당 라인
    Note over C: access_token · refresh_token<br/>device_id · line_name · today 저장
    C->>D: GET /auth/me/ (A-05)
    D-->>C: 200 내 정보
    C->>D: POST /inspections/ + 사진 (I-01)
    D-->>C: 202 job_id
    Note over C: job_id 저장
    D->>W: Redis 큐 → /predict → 판정 · 저장
    C->>D: GET /jobs/{job_id}/ (I-05)
    D-->>C: 200 SUCCESS + event_id
    Note over C: event_id 저장 (PENDING 이면 다시 Send)
    C->>D: GET /events/{event_id}/ (I-02)
    D-->>C: 200 BBox · 검출 객체
    C->>D: GET /events/{event_id}/image/ (I-07)
    D-->>C: 200 image/jpeg
    C->>D: POST /marts/refresh/ (D-01) · GET /dashboard/summary/ (D-03)
    D-->>C: 201 · 200
```

## 4. 자동 저장 변수

각 요청의 `Scripts`(Postman `Tests`)가 응답에서 값을 꺼내 컬렉션 변수에 넣는다. 손으로 복사할 필요가 없다.

```mermaid
flowchart LR
    A02["A-02 로그인"] --> T["access_token · refresh_token<br/>line_id · device_id · line_name · today"]
    A03["A-03 재발급"] --> T
    I01["I-01 검사 접수"] --> J["job_id"]
    I05["I-05 작업 상태"] --> E["event_id"]
    I03["I-03 이력 목록"] --> E
    I02["I-02 결과 상세"] --> K["event_pk"]
    I03 --> K
    R01u["R-01 판정보류 목록"] --> K
    H02["H-02 메모 저장"] --> H["handover_id"]
    R01f["R-01 실패 작업 목록"] --> FJ["failed_job_id"]
    T -.-> ALL["모든 Bearer 요청 · L-01/02 · I-01 · H-01/02 · D-03~08"]
    J -.-> U1["I-05"]
    E -.-> U2["I-02 · I-07"]
    K -.-> U3["I-06 · R-02"]
    H -.-> U4["H-03"]
    FJ -.-> U5["R-03"]
```

| 변수 | 채워지는 곳 | 쓰는 곳 |
| --- | --- | --- |
| `base_url` | 기본값 `http://127.0.0.1:8000` | 모든 요청 |
| `ai_url` | 기본값 `http://127.0.0.1:8001` (PC Docker) — Jetson 배포 후 `http://<jetson-ip>:8001` | E 폴더 |
| `username` · `password` | **직접 입력** | A-02 |
| `access_token` · `refresh_token` | A-02 · A-03 | Bearer 인증 · A-03 · A-06 |
| `line_id` · `device_id` · `line_name` | A-02 (담당 라인 첫 번째, 기본값 `1` · `LINE1-CAM01` · `LINE1`) | L-01 · L-02 · I-01 · H-01 · H-02 |
| `today` | A-02 (KST 오늘) | H-01 · H-02 · D-03~08 기간 |
| `job_id` | I-01 | I-05 |
| `event_id` (문자 코드) | I-05 SUCCESS · I-03 | I-02 · I-07 |
| `event_pk` (숫자 id) | I-02 · I-03 · R-01(unknown) | I-06 · R-02 |
| `handover_id` | H-02 | H-03 |
| `failed_job_id` | R-01(failed) | R-03 |

## 5. 폴더 구성 · 실서버 검증 결과 (2026-12-15)

Docker Compose(`postgres` · `redis` · `ai-server` · `django` · `worker`) 실서버에 컬렉션의 모든 요청을 순서대로 보내 확인했다. 관리자 계정 기준이다.

| 폴더 | API | 권한 | 결과 |
| --- | --- | --- | --- |
| `00 시연 흐름` | A-02 → A-05 → I-01 → I-05 → I-02 → I-07 → D-01 → D-03 | 관리자 | `200` · `200` · `202` · `200 SUCCESS` · `200` · `200 image/jpeg` · `201` · `200` |
| `A 인증 (JWT)` | A-01 회원가입 · A-02 로그인 · A-03 재발급 · A-05 내 정보 · A-06 로그아웃 | 공개 / 로그인 | `201` · `200` · `200` · `200` · `205` (로그아웃 후 재발급 `401` 차단 확인) |
| `L 라인 제어` | L-03 목록 · L-01 시작 · L-02 정지 | 로그인 (담당 라인) | `200` · `200` · `200` |
| `I 검사` | I-01 접수 · I-05 상태 · I-03 이력 · I-02 상세 · I-07 사진 · I-06 NG 조치 | 로그인 (담당 라인) | `202` · `200` · `200` · `200` · `200` · `200` |
| `H 인수인계` | H-01 조회 · H-02 저장 · H-03 확인 | 로그인 / 관리자 | `200` · `201` · `200` |
| `R 판정 검토` | R-01 판정보류 목록 · R-01 실패 목록 · R-02 확정 · R-03 재시도 | 관리자 | `200` · `200` · `200` · `202` |
| `D 대시보드` | D-01 갱신 · D-02 최신 · D-03 KPI · D-04 교대 · D-05 유형 · D-06 장치 · D-07 모델 · D-08 실패 로그 | 관리자 | `201` · `200` × 7 |
| `E Edge AI 서버` | F-02 `/health` · F-01 `/predict` (Django 를 거치지 않고 AI 서버 직접) | 없음 (내부망) | `200 model_ready=true` · `200` 검출 JSON (사진에 따라 개수가 다름, 9장 사진은 7개 · 1.75s CPU) |
| `S 보안 확인` | 토큰 없이 A-05 · GET 전용에 POST · POST 전용에 GET · 화면 주소에 POST | — | `401` · `405` · `405` · `403 CSRF` (모두 기대값, 8장) |

- 합계: 업무 API **28개 전부 기대 코드 확인** (요청 29개 = R-01 이 `type=unknown` · `failed` 두 가지).
- 각 요청에는 기대 상태 코드 테스트가 들어 있어 응답 패널 `Tests` 에 통과 여부가 표시된다.
- Insomnia 13.5 GUI 로 Import → 로그인 → 내 정보 → 이미지 접수 → 작업 상태 → 결과 상세 → 사진 조회까지 실행해 같은 결과를 확인했다 (아래 화면, 단계별 화면은 9장).

![Insomnia 실행 화면 — 시연 흐름 6번 I-07 검사 사진 200](images/insomnia_e2e_i07.png)

## 6. 자주 보는 응답

| 응답 | 뜻 | 할 일 |
| :---: | --- | --- |
| `401` | 토큰 없음 · 만료(Access 30분) · 로그아웃된 Refresh | `A-03 재발급` 또는 `A-02 로그인` 다시 실행 |
| `403 NOT_ASSIGNED_LINE` | 작업자 계정의 담당 라인이 아님 | 담당 라인 계정으로 로그인 (관리자는 전체 라인) |
| `403` (R · D 폴더) | 작업자 계정으로 관리자 API 호출 | 관리자(`is_staff`) 계정 사용 |
| `403 CSRF` | `/api/v1/` 밖 화면 주소(`/login/` 등)에 POST | API 주소인지 확인 (8장) |
| `404` (R-03) | 작업 실패 건이 없어 `failed_job_id` 가 비어 있음 | `R-01 실패 작업 목록` 먼저 실행. 작업 실패 건이 필요하면 이미지가 아닌 파일로 I-01 을 보내면 `FAILED` 가 만들어진다 |
| `405` | 주소는 맞는데 메서드(GET/POST)가 틀림 | 8장 표에서 메서드 확인 |
| `409` | 이미 운전 중인 라인(L-01) · 이미 확정된 판정(R-02) · 관리자 확인이 끝난 메모(H-02) | 정상 차단. 상태를 바꾸거나 다른 대상으로 실행 |
| `503 QUEUE_UNAVAILABLE` | Redis 가 꺼져 있음 | `docker compose ps` 로 `redis` · `worker` 확인 |
| I-05 가 계속 `PENDING` | Worker 또는 FastAPI 미기동 | `docker compose logs worker ai-server` 확인 |

## 7. Edge AI (Jetson) 연결 확인

Jetson 은 **AI 추론 서버(FastAPI `ai-server`)를 그대로 올리는 장비**다 ([11_EdgeAI및장비연동보고서](../11_EdgeAI및장비연동보고서.md) 1장). 데이터는 이렇게 오간다.

```mermaid
sequenceDiagram
    autonumber
    participant D as Django + Worker
    participant J as Jetson (FastAPI :8001)
    participant P as Raspberry Pi · 컨베이어
    D->>J: POST /predict (사진 multipart, X-Job-ID)
    J-->>D: 200 JSON {model_key, model_version, detections[class_id · confidence · bbox], details[밝기 · 흐림]}
    Note over D: 응답 검증 (Class 0~6 · 0~1 좌표) → OK / NG / UNKNOWN 판정 → DB 저장
    D-->>P: 판정 결과로 LED · 릴레이 제어 (⏳ 실물 연동 예정)
```

| 확인 항목 | 방법 | 결과 (2026-12-15) |
| --- | --- | --- |
| AI 서버가 사진을 받아 JSON 을 돌려주는지 | `E` 폴더 `F-01 /predict` 에 배추 사진 | ✅ `200`, `detections` 7개 · `details` 포함 (PC Docker, CPU 1.75s) — 화면 `02` |
| 모델 · 설정이 학습 확정값인지 | `E` 폴더 `F-02 /health` | ✅ `model_ready=true` · `exp050` · `imgsz=2240` · `conf=0.25` — 화면 `01` |
| Django 가 그 JSON 을 받아 판정 · 저장하는지 | `00 시연 흐름` 3~5번 (I-01 → I-05 → I-02) | ✅ `202` → `SUCCESS` → 저장된 검출 7개가 `F-01` 결과와 같음 — 화면 `05` ~ `07` |
| 인증 없는 호출 차단 (`IsAuthenticated`) | `S 보안 확인` | ✅ `401` |
| **실물 Jetson** 에서 같은 결과 | `ai_url` 을 Jetson IP 로 바꾸고 `E` 폴더 → Django 는 `AI_SERVER_URL=http://<jetson-ip>:8001` | ⏳ 장비 연결 후 |
| Raspberry Pi · 컨베이어 제어 | — | ⏳ 실물 연동 예정 (`docs/11` 3 · 4장) |

- Jetson 으로 옮길 때 바꾸는 것은 주소 하나다 — Insomnia 는 `ai_url`, Django · Worker 는 `AI_SERVER_URL`. 요청 · 응답 JSON 형식은 같다.
- AI 서버(`:8001`)에는 인증이 없다. 외부에 열지 말고 내부망(Django · Worker 만 접근)으로 둔다.

## 8. 주소별 허용 메서드 · 403 / 405 구분

같은 주소라도 **GET 만 받는 곳, POST 만 받는 곳, 둘 다 받는 곳**이 있다. 메서드를 틀리면 오류가 나지만 그 오류가 버그는 아닐 수 있다.

| 메서드 | API (`/api/v1/` 아래) |
| :---: | --- |
| **GET 만** | `auth/me/` · `lines/` · `events/` · `events/{event_id}/` · `events/{event_id}/image/` · `jobs/{job_id}/` · `review/` · `marts/latest/` · `dashboard/summary/` · `shifts/` · `defect-types/` · `devices/` · `models/` · `failures/` |
| **POST 만** | `auth/signup/` · `auth/login/` · `auth/token/refresh/` · `auth/logout/` · `lines/{id}/start/` · `lines/{id}/stop/` · `inspections/` · `events/{id}/action/` · `events/{id}/review/` · `jobs/{job_id}/retry/` · `handover/{id}/confirm/` · `marts/refresh/` |
| **GET + POST** | `handover/` (GET 조회 H-01 · POST 저장 H-02) |
| AI 서버 (`:8001`) | `GET /health` · `GET /metrics` · `POST /predict` |

실서버에서 일부러 틀리게 보내 확인한 결과 (2026-12-15):

| 보낸 요청 | 응답 | 뜻 |
| --- | :---: | --- |
| `POST /api/v1/lines/` (GET 전용) | `405` `Method "POST" not allowed.` | 메서드 틀림 — DRF 는 **405** (403 아님) |
| `GET /api/v1/lines/1/start/` · `GET /api/v1/marts/refresh/` (POST 전용) | `405` | 〃 |
| `POST /api/v1/dashboard/summary/` (GET 전용) | `405` | 〃 |
| `GET /api/v1/auth/login/` (POST 전용, 공개) | `405` | 〃 |
| `POST /api/v1/auth/me/` 토큰 없음 | `401` | 인증이 메서드 검사보다 먼저 — 토큰부터 넣는다 |
| `POST /login/` · `POST /metrics` (Django 화면 · 지표 주소) | `403` `CSRF verification failed` | **보안 동작.** 화면 주소는 Django CSRF 미들웨어가 막는다. API 가 아니므로 클라이언트로 POST 하지 않는다 |
| `POST /api/v1/auth/login/` (쿠키 · CSRF 토큰 없음) | `401 INVALID_CREDENTIALS` (틀린 계정일 때) | `/api/v1/` 은 JWT 만 써서(`DEFAULT_AUTHENTICATION_CLASSES = ApprovedJWTAuthentication`) **CSRF 검사가 없다** — 403 이 나지 않는다 |

- 정리: `/api/v1/` 에서 **403** 이 나오면 권한 문제(작업자로 관리자 API, 담당 라인 아님)이고, 메서드 문제는 **405**, 토큰 문제는 **401** 이다. CSRF 403 은 `/api/v1/` 밖 주소에서만 난다.
- 컬렉션 `S 보안 확인` 폴더에 401 · 405 · CSRF 403 을 재현하는 요청이 들어 있다 (기대 코드가 4xx 인 테스트).

## 9. AI 추론 흐름 확인 순서 · 화면 증빙

컬렉션 없이 `New Request` 로 하나씩 만들 때의 순서다. 컬렉션을 쓰면 `E` 폴더(1 · 2번)와 `00 시연 흐름`(3 ~ 8번)이 같은 요청이다. 토큰이 보이는 로그인 응답은 캡처하지 않는다.

| # | 메서드 · 주소 | Body / Auth 탭 | 성공 화면 (확인할 것) | 화면 (`images/`) |
| :---: | --- | --- | --- | --- |
| 1 | `GET http://127.0.0.1:8001/health` | 없음 | `200 OK`, `model_ready: true` · `model_version: exp050` | [`01_f02_health.png`](images/01_f02_health.png) |
| 2 | `POST http://127.0.0.1:8001/predict` | Body → **Multipart** → 이름 `file`, 오른쪽 ▼ 에서 **File** 로 바꾸고 배추 사진 선택 | `200 OK`, `detections` 배열(class_id · confidence · bbox) · `details`(밝기 · 흐림) | [`02_f01_predict_json.png`](images/02_f01_predict_json.png) |
| 3 | `POST http://127.0.0.1:8000/api/v1/auth/login/` | Body → **JSON** `{"username": "…", "password": "…"}` | `200 OK`, 응답의 `access` 값 복사 | (캡처 안 함 — 토큰) |
| 4 | `GET http://127.0.0.1:8000/api/v1/auth/me/` | Auth → **Bearer Token** → 3번 `access` 붙여넣기 | `200 OK`, `is_staff: true` | [`04_a05_me.png`](images/04_a05_me.png) |
| 5 | `POST http://127.0.0.1:8000/api/v1/inspections/` | Auth Bearer · Body **Multipart**: `device_id`=`LINE1-CAM01`, `input_ref`=`test.jpg`, `file`=(File) 사진 | `202 Accepted`, `job_id` 복사 | [`05_i01_accept_202.png`](images/05_i01_accept_202.png) |
| 6 | `GET http://127.0.0.1:8000/api/v1/jobs/<job_id>/` | Auth Bearer | `200 OK`, `status: SUCCESS` (PENDING 이면 다시 Send), `event_id` 복사 | [`06_i05_job_success.png`](images/06_i05_job_success.png) |
| 7 | `GET http://127.0.0.1:8000/api/v1/events/<event_id>/` | Auth Bearer | `200 OK`, `decision`(OK · NG · UNKNOWN) · `detections` 가 2번과 같은지 | [`07_i02_event_detections.png`](images/07_i02_event_detections.png) |
| 8 | `GET http://127.0.0.1:8000/api/v1/events/<event_id>/image/` | Auth Bearer | `200 OK`, 미리보기에 사진 | [`08_i07_image.png`](images/08_i07_image.png) |

- **NG 는 오류가 아니다.** 7번의 `decision: NG` 는 사진에 이물이 있다는 판정이다. 통신 오류면 6번이 `FAILED` 로 끝나고 `error_message` 에 원인이 적힌다.
- Django `:8000` 에는 `/health/` 주소가 없다. 상태 확인은 AI 서버 `:8001/health` (GET) 이다. 화면 주소(`/login/` 등)에 POST 하면 CSRF `403` 이 나는 것은 정상이다 (8장).
- 단계별 결과 표와 화면 7장: [`docs/06` 1-7](../06_실행검증및연결도.md#1-7-ai-추론-데이터-전달-증빙--insomnia-화면-2026-12-15) · 같은 흐름의 터미널 원문: [`evidence/ai_inference_curl.md`](evidence/ai_inference_curl.md)
