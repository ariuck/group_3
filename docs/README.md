# 배추 이물검출 AI 서빙 — DB 설계 산출물

강사님 **AI 서빙 프로젝트 DB 설계 가이드** STEP 01~09 및 **Figma 기준선 v1.1** 기준.

- 피그마 (STEP 01~07 전체, 1페이지): https://www.figma.com/design/l6y6xXDBbAqLZx05B7PQYF
- 설계 문서 01~11 (글): 팀 드라이브 `김치워리어/손상우` — 기준선 v1.0 (Figma v1.1로 개정)
- **현재 기준: DB 설계 v1.1** (2026-12-04) — 엣지 장치 · 사진 수동 검사 제외, 관리자 권한 확장, 테이블 11개

## STEP 진행 상태

| STEP | 내용 | 상태 | 어디 |
| --- | --- | --- | --- |
| 01 | 요구사항 정의 (FR-01~23 · SCR-01~08) | ✅ | 피그마 v1.1 · 문서 01 |
| 02 | 데이터 기준 | ✅ | 피그마 v1.1 · 문서 02~04 |
| 03 | KPI 정의 (KPI-01~12) | ✅ | 피그마 v1.1 · 문서 05 |
| 04 | 개념 ERD | ✅ | 피그마 v1.1 · [design/step04_conceptual_erd.svg](design/step04_conceptual_erd.svg) |
| 05 | 논리 ERD + Data Mart 설계 | ✅ | 피그마 v1.1 · [design/step05_logical_erd_v11.svg](design/step05_logical_erd_v11.svg) · 문서 06, 08, 09 |
| 06 | 물리 ERD + 테이블 명세서(6-1) + 제약·인덱스(6-2) | ✅ | 피그마 v1.1 · [design/step06_physical_erd.svg](design/step06_physical_erd.svg) · [design/step06_1_table_spec.svg](design/step06_1_table_spec.svg) · [design/step06_physical_erd_v11.svg](design/step06_physical_erd_v11.svg) · 문서 07 |
| 07 | 검증 · 기준선 v1.1 | ✅ | 피그마 v1.1 · 문서 10, 11 |
| 08 | DB 구현 (ORM · Admin · 시드, 테이블 11개) | ✅ | [`drf/kimchi/models.py`](../drf/kimchi/models.py), [`admin.py`](../drf/kimchi/admin.py), `migrations/` |
| 09 | Lakehouse · Data Mart · 대시보드 | ✅ | [`drf/kimchi/lakehouse.py`](../drf/kimchi/lakehouse.py) · API D-01~08 ([`api_dashboard.py`](../drf/kimchi/api_dashboard.py)) · `/dashboard/` |
| — | REST API v1.1 (26개) | ✅ | [`drf/kimchi/api_urls.py`](../drf/kimchi/api_urls.py) · [`api_views.py`](../drf/kimchi/api_views.py) |

## 핵심 기준 (기준선 v1.1)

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
  - 건수 검증(운영 DB = Bronze = Silver = Mart 합계)을 통과하면 MartSnapshot 1행이 남는다
- **교대(KST)**: `DAY` 08~16, `NIGHT` 16~24, `OFF_SHIFT` 00~08 — Event 는 `captured_at`, Job 은 `created_at` 기준

## 실행 (drf/)

> ⚠️ 예전 구조(`accounts` · `inspections` 앱 또는 v1.0 `kimchi`)로 migrate 한 DB 는 테이블 이름이 같아 충돌한다. sqlite 는 `rm -f db.sqlite3`, PostgreSQL 은 DB(스키마)를 새로 만든 뒤 migrate 하세요.

```bash
cd drf
uv venv .venv && uv pip install -p .venv -r requirements.txt
cp .env.example .env                               # PostgreSQL 쓸 때 (비밀번호 수정)
bash scripts/setup_postgres.sh                     # PostgreSQL 계정 · DB 만들기 (sudo)
.venv/bin/python manage.py migrate                 # 테이블 11개 + 초기 시드(클래스 7, 장치 2, 모델 1, 규칙 1)
.venv/bin/python manage.py test kimchi             # 제약 · 명세서 · 삭제 규칙 · API 26개 · Data Mart 테스트
.venv/bin/python manage.py seed_demo               # 시연 데이터 (장치 3대 · 14일)
.venv/bin/python manage.py refresh_marts           # D-01 과 같은 집계 (Bronze → Silver → Gold)
.venv/bin/python manage.py createsuperuser         # 대시보드 · 관리 화면 로그인용
.venv/bin/python manage.py runserver               # http://127.0.0.1:8000/dashboard/
```

PostgreSQL 은 환경변수(또는 `drf/.env`) `POSTGRES_DB`(+ `POSTGRES_USER`, `POSTGRES_PASSWORD`, `POSTGRES_HOST`, `POSTGRES_PORT`)를 주면 사용한다. 없으면 sqlite3.

## REST API (`/api/v1/`, 기준선 v1.1 · 26개)

- **인증 방식**: **Django 세션 쿠키(`sessionid`) + `X-CSRFToken`** (`mysite/settings.py` `REST_FRAMEWORK` 설정에 격리되어 있어 추후 `JWTAuthentication` 추가 가능)
- **권한**: `공개` / `작업자` (`UserLine` 담당 라인만) / `관리자` (`is_staff = TRUE`, 전체 라인 + 검토·재시도·대시보드)
- **오류 응답**: `{"code": "...", "message": "..."}`

| 영역 | 엔드포인트 |
| --- | --- |
| 인증 (`A-01·02·05·06`) | `POST /api/v1/auth/signup/` · `login/` · `logout/`, `GET /api/v1/auth/me/` |
| 라인·검사 (`L-01~03`, `I-01~03·05·06`) | `GET /api/v1/lines/`, `POST /api/v1/lines/{id}/start|stop/`, `POST /api/v1/inspections/`, `GET /api/v1/events/` · `{event_id}/`, `POST /api/v1/events/{id}/action/`, `GET /api/v1/jobs/{job_id}/` |
| 판정 검토 (`R-01~03`) | `GET /api/v1/review/?type=unknown|failed`, `POST /api/v1/events/{id}/review/`, `POST /api/v1/jobs/{job_id}/retry/` |
| 인수인계 (`H-01~03`) | `GET|POST /api/v1/handover/`, `POST /api/v1/handover/{id}/confirm/` |
| Mart·대시보드 (`D-01~08`) | `POST /api/v1/marts/refresh/`, `GET /api/v1/marts/latest/`, `GET /api/v1/dashboard/{summary|shifts|defect-types|devices|models|failures}/` |

- D-03 ~ D-07 은 마지막 MartSnapshot 의 Mart 파일을 읽는다 (`?from=YYYY-MM-DD&to=YYYY-MM-DD`, D-03 은 `&shift=`). 스냅샷이 없으면 404 `NO_SNAPSHOT`, D-02 는 200 + `id: null`
- D-08 은 운영 DB 의 FAILED Job 을 쪽 나눔(`page`, `page_size`)으로 돌려준다 (`error_code` = `error_message` 앞 코드)
- 관리 화면(SCR-07, 피그마 07 M-01~M-07)은 Django Admin. 피그마 주소 `/admin/accounts/…` · `/admin/inspections/…` 는 실제 주소 `/admin/kimchi/…` 로 연결된다
- 화면 `/dashboard/` (SCR-06, 관리자 전용): KPI 카드 · 교대별 · 이물 종류별 · 장치별 · 모델별 차트 + 작업 실패 목록, [데이터 갱신] = D-01
