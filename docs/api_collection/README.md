# API 클라이언트 컬렉션 (Insomnia · Postman 공용)

김치워리어 Django REST API v1 의 **업무 API 28개**를 Insomnia · Postman 에서 바로 실행할 수 있게 묶은 컬렉션입니다.
로그인 한 번이면 토큰 · 라인 · `job_id` · `event_id` 가 자동으로 다음 요청에 이어집니다.

| 파일 | 내용 |
| --- | --- |
| [`kimchi_api.postman_collection.json`](kimchi_api.postman_collection.json) | 컬렉션 (Postman Collection v2.1 — Insomnia 도 그대로 Import) |
| [`images/insomnia_e2e_i07.png`](images/insomnia_e2e_i07.png) | Insomnia 13.5 실행 화면 (시연 흐름 6번 검사 사진 조회 `200`) |

API 상세 명세는 [04_API명세서](../04_API명세서.md), 서버 실행은 [12_서비스배포및운영보고서](../12_서비스배포및운영보고서.md) 를 봅니다.

---

## 1. 한눈에 보기

```mermaid
flowchart LR
    C["Insomnia / Postman<br/>(이 컬렉션)"] -->|"A-02 로그인"| D["Django DRF :8000<br/>/api/v1/"]
    D -->|"access · refresh 발급"| C
    C -->|"Authorization: Bearer access"| D
    D -->|"I-01 접수 202"| R[("Redis 큐")]
    R --> W["Celery Worker"]
    W -->|"POST /predict"| F["FastAPI AI :8001<br/>YOLO exp050"]
    W -->|"Job · Event · Detection 저장"| P[("PostgreSQL")]
    D -->|"I-05 · I-02 · I-07 조회<br/>D-01 Mart 갱신"| P
```

- 브라우저 화면(`SCR-01~08`)이 쓰는 API 를 **화면 없이 직접** 호출해 응답 · 상태 코드 · 권한을 확인하는 용도입니다.
- FastAPI(`F-01`, `F-02`)는 내부 API 라 컬렉션에 넣지 않았습니다 (브라우저 · 클라이언트는 Django 만 호출).

## 2. 사용법 (3단계)

```mermaid
flowchart LR
    S1["① Import<br/>JSON 파일 선택"] --> S2["② 변수 입력<br/>username · password"] --> S3["③ 00 시연 흐름<br/>위에서부터 Send"]
```

| 단계 | Insomnia 13 | Postman |
| --- | --- | --- |
| ① Import | `Import` → `Import File` → `kimchi_api.postman_collection.json` | `Import` → 파일 선택 |
| ② 계정 입력 | `Base Environment` → ⚙ → `username` · `password` 값 입력 | 컬렉션 → `Variables` 탭 → `username` · `password` |
| ③ 실행 | `00 시연 흐름` 1번부터 차례로 `Send` | 같음 (또는 `Run collection`) |

- 서버가 먼저 떠 있어야 합니다: 저장소 루트에서 `docker compose up -d` → `http://127.0.0.1:8000`.
- 계정이 없으면 `docker compose exec django python manage.py createsuperuser` 로 관리자를 만듭니다 (`R` · `D` 폴더는 관리자 전용).
- `I-01` 이미지 검사는 Body 의 `file` 칸에서 **배추 사진을 직접 선택**해야 합니다 (jpg/png, 20MB 이하).
- **계정 · 토큰 값이 들어간 상태로 내보내거나(Export) 커밋하지 않습니다.** 저장소의 JSON 은 값이 비어 있습니다.

## 3. 시연 흐름 (`00` 폴더) — 변수가 자동으로 이어지는 순서

`docs/12` 4절의 E2E 검증(로그인 → 업로드 → 비동기 추론 → 사진 → Mart)과 같은 순서입니다.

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

각 요청의 `Scripts`(Postman `Tests`)가 응답에서 값을 꺼내 컬렉션 변수에 넣습니다. 손으로 복사할 필요가 없습니다.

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

Docker Compose(`postgres` · `redis` · `ai-server` · `django` · `worker`) 실서버에 컬렉션의 모든 요청을 순서대로 보내 확인했습니다. 관리자 계정 기준입니다.

| 폴더 | API | 권한 | 결과 |
| --- | --- | --- | --- |
| `00 시연 흐름` | A-02 → A-05 → I-01 → I-05 → I-02 → I-07 → D-01 → D-03 | 관리자 | `200` · `200` · `202` · `200 SUCCESS` · `200` · `200 image/jpeg` · `201` · `200` |
| `A 인증 (JWT)` | A-01 회원가입 · A-02 로그인 · A-03 재발급 · A-05 내 정보 · A-06 로그아웃 | 공개 / 로그인 | `201` · `200` · `200` · `200` · `205` (로그아웃 후 재발급 `401` 차단 확인) |
| `L 라인 제어` | L-03 목록 · L-01 시작 · L-02 정지 | 로그인 (담당 라인) | `200` · `200` · `200` |
| `I 검사` | I-01 접수 · I-05 상태 · I-03 이력 · I-02 상세 · I-07 사진 · I-06 NG 조치 | 로그인 (담당 라인) | `202` · `200` · `200` · `200` · `200` · `200` |
| `H 인수인계` | H-01 조회 · H-02 저장 · H-03 확인 | 로그인 / 관리자 | `200` · `201` · `200` |
| `R 판정 검토` | R-01 보류 목록 · R-01 실패 목록 · R-02 확정 · R-03 재시도 | 관리자 | `200` · `200` · `200` · `202` |
| `D 대시보드` | D-01 갱신 · D-02 최신 · D-03 KPI · D-04 교대 · D-05 유형 · D-06 장치 · D-07 모델 · D-08 실패 로그 | 관리자 | `201` · `200` × 7 |

- 합계: 업무 API **28개 전부 기대 코드 확인** (요청 29개 = R-01 이 `type=unknown` · `failed` 두 가지).
- Insomnia 13.5 에서 Import → 로그인 → 내 정보 → 이미지 접수 → 작업 상태 → 결과 상세 → 사진 조회까지 GUI 로 실행해 같은 결과를 확인했습니다 (아래 화면).
- 각 요청에는 기대 상태 코드 테스트가 들어 있어 응답 패널 `Tests` 에 통과 여부가 표시됩니다.

![Insomnia 실행 화면 — 시연 흐름 6번 I-07 검사 사진 200](images/insomnia_e2e_i07.png)

## 6. 자주 보는 응답

| 응답 | 뜻 | 할 일 |
| :---: | --- | --- |
| `401` | 토큰 없음 · 만료(Access 30분) · 로그아웃된 Refresh | `A-03 재발급` 또는 `A-02 로그인` 다시 실행 |
| `403 NOT_ASSIGNED_LINE` | 작업자 계정의 담당 라인이 아님 | 담당 라인 계정으로 로그인 (관리자는 전체 라인) |
| `403` (R · D 폴더) | 작업자 계정으로 관리자 API 호출 | 관리자(`is_staff`) 계정 사용 |
| `404` (R-03) | 실패 작업이 없어 `failed_job_id` 가 비어 있음 | `R-01 실패 작업 목록` 먼저 실행. 실패 Job 이 필요하면 이미지가 아닌 파일로 I-01 을 보내면 `FAILED` 가 만들어짐 |
| `409` | 이미 운전 중인 라인(L-01) · 이미 확정된 판정(R-02) · 관리자 확인이 끝난 메모(H-02) | 정상 차단. 상태를 바꾸거나 다른 대상으로 실행 |
| `503 QUEUE_UNAVAILABLE` | Redis 가 꺼져 있음 | `docker compose ps` 로 `redis` · `worker` 확인 |
| I-05 가 계속 `PENDING` | Worker 또는 FastAPI 미기동 | `docker compose logs worker ai-server` 확인 |
