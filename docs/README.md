# 배추 이물검출 AI 서빙 — 설계 및 산출물 문서 (`docs/`)

> **프로젝트명:** 배추 이물검출 AI 서빙 및 품질 분석 시스템 (3조 김치워리어)  
> **기준:** 6회차 최종 산출물 통합 기준 (7개 핵심 문서 + `images/`), 2026-12-10 현재 코드 기준 갱신 + `08` 요구사항 추적표 추가  
> **팀 피그마:** https://www.figma.com/design/l6y6xXDBbAqLZx05B7PQYF

## 최종 산출물 목록 (`01` ~ `08`)

| 번호 | 문서명 | 핵심 내용 | 회차 반영 |
| :---: | --- | --- | --- |
| 00 | [00_전체연결가이드.md](00_전체연결가이드.md) | **처음 볼 문서.** `F-001~005` 를 화면 → JS → API → 뷰 → 서비스 → ORM 순으로 코드 줄 링크와 함께 정리 (명세서 시트 `전체 연결` 탭과 같은 내용, 줄 번호는 `scripts/update_doc_links.py` 로 갱신) | 10회차 |
| 01 | [01_기능정의서.md](01_기능정의서.md) | 서비스 목적, 사용자별 기능(`F-001~005`, `FR-01~16`), 판정 기준, 관리자 통계, JWT 인증 기능 | 3·4·5회차 |
| 02 | [02_ERD.md](02_ERD.md) | 엔티티 목록, 개념·논리·물리 ERD, Lakehouse·Data Mart 구조 | 3·3-1회차 |
| 03 | [03_테이블명세서.md](03_테이블명세서.md) | 데이터 기준·정의, 운영 DB 테이블 명세(`models.py` 11개), KPI(01~12), Lakehouse·Mart·매핑, 사용자 정보, 테이블 명세 = ERD = ORM 대응, 미사용 컬럼 | 3·3-1·5회차 |
| 04 | [04_API명세서.md](04_API명세서.md) | 전체 API 목록(Django 28개 + FastAPI 내부 `F-01`·`F-02`), 업무·통계·JWT 인증 API 상세, 접근 권한, API별 요구사항 ID · 뷰 함수 · 실제 호출 요청/응답 JSON | 4·5회차 |
| 05 | [05_화면설계서.md](05_화면설계서.md) | `SCR-01~08` 화면 기본 정보, 흐름도, HTML 요소·ID 명세, 버튼 동작, 상태별 처리 | 3·5·6회차 |
| 06 | [06_실행검증및연결도.md](06_실행검증및연결도.md) | 샘플 데이터 검증 시나리오, 회차별 실행 검증표, `F-001~005` 기능구현 파이프라인, 단계별 파이프라인 연결도(`P-01~20`: 기능 · 요구사항 · API · 화면 ID + 파일 경로 · 함수명) | 3·4·5·6회차 |
| 07 | [07_공통개발규약.md](07_공통개발규약.md) | 개발 기본·기존 코드 보호·JWT 인증·HTML/CSS/JS·실행 검증·리팩토링 규약 | 5·6회차 |
| 08 | [08_요구사항추적표.md](08_요구사항추적표.md) | 기능 ID → 요구사항 ID → 화면 ID → API ID → 뷰 함수 → 테이블 추적표 (`FR-01~16`, API 29개) | 2026-12-10 |

- [spec_sheet/](spec_sheet/README.md) — 팀 명세서 시트의 기능명세서 · 화면정의서 · ORM 탭 (다른 탭은 위 문서에 들어 있음)

## 이미지 자산 (`docs/images/`)

- [images/step04_conceptual_erd.svg](images/step04_conceptual_erd.svg) — 개념적 ERD (STEP 04)
- [images/step05_logical_erd_v11.svg](images/step05_logical_erd_v11.svg) — 논리적 ERD v1.1 (STEP 05)
- [images/step06_physical_erd.svg](images/step06_physical_erd.svg) — 물리적 ERD v1.1 (STEP 06)
- [images/step06_physical_erd_v11.svg](images/step06_physical_erd_v11.svg) — 물리적 ERD v1.1 · 제약/인덱스 표시 (STEP 06-2)
- [images/step06_1_table_spec.svg](images/step06_1_table_spec.svg) — 테이블 명세서 v1.1 (STEP 06-1)
- [images/screen_flow_sketch.svg](images/screen_flow_sketch.svg) — 전체 화면 연결 스케치 (`SCR-01` ~ `SCR-08`)

> ※ 별도 설계변경이력 문서(`11_설계변경이력.md`)는 6회차 기준에 따라 Git Commit 이력으로 통합 관리합니다.

---

## 구현 현황 (DB 설계 가이드 STEP 01~09 · 기준선 v1.1, `drf/kimchi`)

- **현재 기준: DB 설계 v1.1** (2026-12-04) — 엣지 장치 · 사진 수동 검사 제외, 관리자 권한 확장, 테이블 11개
- 아래 '어디' 칸의 *문서 01~11* 은 팀 드라이브 `김치워리어/손상우` 의 설계 문서(v1.0 → Figma v1.1 개정)이며, 위 01~07 산출물로 통합되었다

### STEP 진행 상태

| STEP | 내용 | 상태 | 어디 |
| --- | --- | --- | --- |
| 01 | 요구사항 정의 (문서 01: FR-01~16 · SCR-01~08 / 피그마 v1.1은 세분화한 FR-01~23 번호) | ✅ | 피그마 v1.1 · 문서 01 · [08 추적표](08_요구사항추적표.md) |
| 02 | 데이터 기준 | ✅ | 피그마 v1.1 · 문서 02~04 |
| 03 | KPI 정의 (KPI-01~12) | ✅ | 피그마 v1.1 · 문서 05 |
| 04 | 개념 ERD | ✅ | 피그마 v1.1 · [images/step04_conceptual_erd.svg](images/step04_conceptual_erd.svg) |
| 05 | 논리 ERD + Data Mart 설계 | ✅ | 피그마 v1.1 · [images/step05_logical_erd_v11.svg](images/step05_logical_erd_v11.svg) · 문서 06, 08, 09 |
| 06 | 물리 ERD + 테이블 명세서(6-1) + 제약·인덱스(6-2) | ✅ | 피그마 v1.1 · [images/step06_physical_erd.svg](images/step06_physical_erd.svg) · [images/step06_1_table_spec.svg](images/step06_1_table_spec.svg) · [images/step06_physical_erd_v11.svg](images/step06_physical_erd_v11.svg) · 문서 07 |
| 07 | 검증 · 기준선 v1.1 | ✅ | 피그마 v1.1 · 문서 10, 11 |
| 08 | DB 구현 (ORM · Admin · 시드, 테이블 11개) | ✅ | [`drf/kimchi/models.py`](../drf/kimchi/models.py), [`admin.py`](../drf/kimchi/admin.py), `migrations/` |
| 09 | Lakehouse · Data Mart · 대시보드 | ✅ | [`drf/kimchi/lakehouse.py`](../drf/kimchi/lakehouse.py) · API D-01~08 ([`api_dashboard.py`](../drf/kimchi/api_dashboard.py)) · `/dashboard/` |
| — | REST API v1.1 (28개) | ✅ | [`drf/kimchi/api_urls.py`](../drf/kimchi/api_urls.py) · [`api_views.py`](../drf/kimchi/api_views.py) |

### 핵심 기준 (기준선 v1.1)

- **운영 DB 테이블 11개** (`drf/kimchi` 앱, 테이블 이름은 명세서대로 `Meta.db_table`)
  - 사용자: `accounts_user`
  - 기준 정보: `inspections_device` · `userline` · `aimodel` · `decisionrule` · `detectionclass`
  - 검사 기록: `inspections_inspectionjob` · `inferenceevent` · `detectionresult`
  - 운영: `inspections_handovernote` · `martsnapshot`
- **v1.1 주요 변경**:
  - 엣지 장치·수동 업로드·Google 로그인 제외 (`Device.api_key_hash`, `InferenceEvent.device` 삭제)
  - `InspectionJob`에 `input_ref`·`retry_of` 및 `status` 4종(`PENDING`/`RUNNING`/`SUCCESS`/`FAILED`) 반영. Job : Event = 1 : 0..1 (`job_id` UNIQUE · NOT NULL). 작업 실패(FAILED) ≠ 불량(NG)
  - `InferenceEvent`에 판정 검토(`final_decision`, `reviewed_by/at`, `review_reason`), NG 조치(`action_type/by/at`), `decision_rule` FK 추가
  - `HandoverNote.written_by` 는 NOT NULL · PROTECT
- **명세서(6-1)와 같게 맞춘 것** (`migrations/0003_spec_columns_defaults_on_delete.py`)
  - FK 컬럼 이름: `retry_of` · `reviewed_by` · `action_by` · `created_by` · `written_by` · `confirmed_by` · `class_id` (`db_column`)
  - 명세서 기본값 31개를 DB DEFAULT 로도 건다 (`db_default`: `now()`, `uuid4`, `'PENDING'` …)
  - 삭제 규칙은 DB FK 에 건다: CASCADE 3 · SET NULL 7 · NO ACTION(= PROTECT) 6
- **판정 · 집계 기준**:
  - 저장 `confidence ≥ 0.25`, 기본 활성 규칙 `v1.0` NG 기준 `≥ 0.50`, 그 사이는 판정보류(UNKNOWN)
  - 확정 이물 = `is_defect AND is_enabled AND confidence ≥ decision_rule.ng_threshold` → Class 0~3, 5, 6 (4 고무장갑은 `is_enabled=False`, 검출 시 `UNKNOWN` 판정보류)
  - KPI-01~06은 AI 원판정(`decision`) 기준, 사람 정정은 KPI-11(`review_correction_rate_pct`), NG 조치는 KPI-12(`ng_action_rate_pct`), 실패율은 종료된 Job(`SUCCESS + FAILED`) 기준
  - 시험용 장치 `TEST-CAM*` 는 Data Mart · 대시보드에서 뺀다
- **Lakehouse & Data Mart** (`drf/lakehouse/<KST 시각>/`, Git 제외)
  - Bronze `bronze_*.jsonl` (운영 DB 원본) → Silver `silver_*.parquet` (KST 날짜 · 교대, 정제) → Gold `mart_*.parquet` + `gold_summary.json`
  - `mart_shift` (날짜 + 교대 + 검사 종류: `total_count`, `ng_rate_pct`, `job_fail_rate_pct` …)
  - `mart_defect_type` (날짜 + 교대 + 클래스: `detection_count`)
  - `mart_device` (날짜 + 교대 + 장치)
  - `mart_model` (날짜 + 모델 + 버전: `sum_ai_http_ms`, `ai_http_count`, `avg_ai_http_ms` …)
  - 건수 검증(Bronze − 시험 장치 = Silver = 각 Mart 합계, OK + NG + 판정보류 = 전체)을 통과하면 MartSnapshot 1행이 남는다
- **교대(KST)**: `DAY` 08~16, `NIGHT` 16~24, `OFF_SHIFT` 00~08 — Event 는 `captured_at`, Job 은 `created_at` 기준

### 실행 (drf/)

> ⚠️ 예전 구조(`accounts` · `inspections` 앱 또는 v1.0 `kimchi`)로 migrate 한 DB 는 테이블 이름이 같아 충돌한다. sqlite 는 `rm -f db.sqlite3`, PostgreSQL 은 DB(스키마)를 새로 만든 뒤 migrate 하세요.

```bash
cd drf
uv venv .venv && uv pip install -p .venv -r requirements.txt
cp .env.example .env                               # PostgreSQL 쓸 때 (비밀번호 수정)
bash scripts/setup_postgres.sh                     # PostgreSQL 계정 · DB 만들기 (sudo)
.venv/bin/python manage.py migrate                 # 테이블 11개 + 초기 시드(클래스 7, 장치 2, 모델 1, 규칙 1)
.venv/bin/python manage.py test kimchi             # 제약 · 명세서 · 삭제 규칙 · API 28개 · Data Mart 테스트
.venv/bin/python manage.py seed_demo               # 시연 데이터 (장치 3대 · 14일)
.venv/bin/python manage.py refresh_marts           # D-01 과 같은 집계 (Bronze → Silver → Gold)
.venv/bin/python manage.py createsuperuser         # 대시보드 · 관리 화면 로그인용
.venv/bin/python manage.py runserver               # http://127.0.0.1:8000/dashboard/
```

운영 DB 는 PostgreSQL 이다 (9회차 전환). 환경변수(또는 `drf/.env`) `POSTGRES_DB` · `POSTGRES_USER` · `POSTGRES_PASSWORD` · `POSTGRES_HOST` · `POSTGRES_PORT` 로 접속하며, `POSTGRES_DB` 가 없으면 테스트용 sqlite3 로 동작한다.

### REST API (`/api/v1/`, 기준선 v1.1 26개 + 재발급 `A-03` · 검사 사진 `I-07`)

- **인증 방식**: API(`/api/v1/`)는 **JWT** — 로그인(`A-02`)이 Access(30분) · Refresh(12시간)를 발급하고 `api.js` 가 `Authorization: Bearer` 로 보낸다. 화면 접근도 같은 토큰으로 `A-05` 를 불러 확인한다. Django 관리자 사이트(`/admin/`)만 세션 (`mysite/settings.py` `REST_FRAMEWORK` · `SIMPLE_JWT`, 2026-12-11 팀 결정으로 처음 설계인 JWT 로 되돌림)
- **권한**: `공개` / `작업자` (`UserLine` 담당 라인만) / `관리자` (`is_staff = TRUE`, 전체 라인 + 검토·재시도·대시보드)
- **오류 응답**: `{"code": "...", "message": "..."}`

| 영역 | 엔드포인트 |
| --- | --- |
| 인증 (`A-01·02·05·06`) | `POST /api/v1/auth/signup/` · `login/` · `logout/`, `GET /api/v1/auth/me/` |
| 라인·검사 (`L-01~03`, `I-01~03·05~07`) | `GET /api/v1/lines/`, `POST /api/v1/lines/{id}/start|stop/`, `POST /api/v1/inspections/`, `GET /api/v1/events/` · `{event_id}/` · `{event_id}/image/`, `POST /api/v1/events/{id}/action/`, `GET /api/v1/jobs/{job_id}/` |
| 판정 검토 (`R-01~03`) | `GET /api/v1/review/?type=unknown|failed`, `POST /api/v1/events/{id}/review/`, `POST /api/v1/jobs/{job_id}/retry/` |
| 인수인계 (`H-01~03`) | `GET|POST /api/v1/handover/`, `POST /api/v1/handover/{id}/confirm/` |
| Mart·대시보드 (`D-01~08`) | `POST /api/v1/marts/refresh/`, `GET /api/v1/marts/latest/`, `GET /api/v1/dashboard/{summary|shifts|defect-types|devices|models|failures}/` |

- D-03 ~ D-07 은 마지막 MartSnapshot 의 Mart 파일을 읽는다 (`?from=YYYY-MM-DD&to=YYYY-MM-DD`, D-03 은 `&shift=`). 스냅샷이 없으면 404 `NO_SNAPSHOT`, D-02 는 200 + `id: null`
- D-08 은 운영 DB 의 FAILED Job 을 쪽 나눔(`page`, `page_size`)으로 돌려준다 (`error_code` = `error_message` 앞 코드)
- 관리 화면(SCR-07, 피그마 07 M-01~M-07)은 Django Admin. 피그마 주소 `/admin/accounts/…` · `/admin/inspections/…` 는 실제 주소 `/admin/kimchi/…` 로 연결된다
- 화면 `/dashboard/` (SCR-06, 관리자 전용): KPI 카드 · 교대별 · 이물 종류별 · 장치별 · 모델별 차트 + 작업 실패 목록, [데이터 갱신] = D-01
