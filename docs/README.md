# 배추 이물검출 AI 서빙 — DB 설계 산출물

강사님 **AI 서빙 프로젝트 DB 설계 가이드** STEP 01~09 및 **Figma 기준선 v1.1** 기준.

- 피그마 (STEP 01~07 전체, 1페이지): https://www.figma.com/design/l6y6xXDBbAqLZx05B7PQYF
- 설계 문서 01~11 (글): 팀 드라이브 `김치워리어/손상우` — 기준선 v1.0 (Figma v1.1로 개정)

## STEP 진행 상태

| STEP | 내용 | 상태 | 어디 |
| --- | --- | --- | --- |
| 01 | 요구사항 정의 | ✅ | 피그마 v1.1 · 문서 01 |
| 02 | 데이터 기준 | ✅ | 피그마 v1.1 · 문서 02~04 |
| 03 | KPI 정의 (12개) | ✅ | 피그마 v1.1 · 문서 05 |
| 04 | 개념 ERD | ✅ | 피그마 v1.1 · [design/step04_conceptual_erd.svg](design/step04_conceptual_erd.svg) |
| 05 | 논리 ERD + Data Mart 설계 | ✅ | 피그마 v1.1 · 문서 06, 08, 09 |
| 06 | 물리 ERD + 테이블 명세서(6-1) + 제약·인덱스(6-2) | ✅ | 피그마 v1.1 · [design/step06_physical_erd.svg](design/step06_physical_erd.svg) · 문서 07 |
| 07 | 검증 · 기준선 v1.1 | ✅ | 피그마 v1.1 · 문서 10, 11 |
| 08 | DB 구현 (ORM · Admin · 시드 11개 테이블) | ✅ | [`drf/kimchi/models.py`](../drf/kimchi/models.py), [`admin.py`](../drf/kimchi/admin.py), `migrations/` |
| 09 | Lakehouse · Data Mart 집계 | ✅ 집계 · 대시보드 API / ⏳ 대시보드 UI | [`drf/kimchi/marts.py`](../drf/kimchi/marts.py) |

## 핵심 기준 (기준선 v1.1)

- **운영 DB 테이블 11개**: `User`, `Device`, `UserLine`, `AIModel`, `DecisionRule`, `DetectionClass`, `InspectionJob`, `InferenceEvent`, `DetectionResult`, `HandoverNote`, `MartSnapshot`
- **v1.1 주요 변경**:
  - 엣지 장치·수동 업로드·Google 로그인 제외 (`Device.api_key_hash`, `InferenceEvent.device` 삭제)
  - `InspectionJob`에 `input_ref`·`retry_of` 및 `status` 4종(`PENDING`/`RUNNING`/`SUCCESS`/`FAILED`) 반영, 모든 `InferenceEvent`는 `Job`과 1:1(`PROTECT`)
  - `InferenceEvent`에 판정 검토(`final_decision`, `reviewed_by/at`, `review_reason`), NG 조치(`action_type/by/at`), `decision_rule` FK 추가
- **판정 · 집계 기준**:
  - 저장 `confidence ≥ 0.25`, 기본 활성 규칙 `v1.0` NG 기준 `≥ 0.50`
  - 확정 이물 = `is_defect AND is_enabled AND confidence ≥ decision_rule.ng_threshold` → Class 0~3, 5, 6 (4 고무장갑은 `is_enabled=False`, 검출 시 `UNKNOWN` 판정보류)
  - KPI-01~06은 AI 원판정(`decision`) 기준, 사람 정정은 KPI-11(`review_correction_rate`), NG 조치는 KPI-12(`ng_action_rate`), 실패율은 종료된 Job(`SUCCESS + FAILED`) 기준
- **Lakehouse & Data Mart 출력 (`marts/<시각>/`)**:
  - `bronze/`: `bronze_jobs.jsonl`, `bronze_events.jsonl`
  - `silver/`: `silver_events.csv`, `silver_detections.csv`
  - `gold/`: `mart_shift.csv`, `mart_defect_type.csv`, `mart_device.csv`, `mart_model.csv`, `gold_summary.json` (데이터 0건이어도 CSV 헤더 항상 출력)
- **교대(KST)**: `DAY` 08~16, `NIGHT` 16~24, `OFF_SHIFT` 00~08 — Event 는 `captured_at`, Job 은 `created_at` 기준

## 실행 (drf/)

> ⚠️ 기존 `db.sqlite3`가 있으면 `AUTH_USER_MODEL`·v1.1 스키마 변경으로 `InconsistentMigrationHistory` / 마이그레이션 충돌이 날 수 있으므로 `rm -f db.sqlite3` 후 실행하세요.

```bash
cd drf
uv venv .venv && uv pip install -p .venv -r requirements.txt
rm -f db.sqlite3
.venv/bin/python manage.py migrate                 # 테이블 11개 + 초기 시드(클래스 7, 장치 2, 모델 1, 규칙 1)
.venv/bin/python manage.py test kimchi             # v1.1 제약·KPI·Lakehouse·Admin 16개 테스트
.venv/bin/python manage.py build_marts --sample    # STEP 07 v1.1 시나리오로 Bronze/Silver/Gold 생성
```

PostgreSQL 은 환경변수 `POSTGRES_DB`(+ `POSTGRES_USER`, `POSTGRES_PASSWORD`, `POSTGRES_HOST`, `POSTGRES_PORT`)를 주면 사용한다. 없으면 sqlite3.

## REST API (`/api/v1/`, 기준선 v1.1 · 26개)

- **인증 방식**: **Django 세션 쿠키(`sessionid`) + `X-CSRFToken`** (`mysite/settings.py` `REST_FRAMEWORK` 설정에 격리되어 있어 추후 `JWTAuthentication` 추가 가능)
- **권한**: `공개` / `작업자` (`UserLine` 담당 라인만) / `관리자` (`is_staff = TRUE`, 전체 라인 + 검토·재시도·대시보드)

| 영역 | 엔드포인트 |
| --- | --- |
| 인증 (`A-01·02·05·06`) | `POST /api/v1/auth/signup/` · `login/` · `logout/`, `GET /api/v1/auth/me/` |
| 라인·검사 (`L-01~03`, `I-01~03·05·06`) | `GET /api/v1/lines/`, `POST /api/v1/lines/{id}/start|stop/`, `POST /api/v1/inspections/`, `GET /api/v1/events/` · `{event_id}/`, `POST /api/v1/events/{id}/action/`, `GET /api/v1/jobs/{job_id}/` |
| 판정 검토 (`R-01~03`) | `GET /api/v1/review/?type=unknown|failed`, `POST /api/v1/events/{id}/review/`, `POST /api/v1/jobs/{job_id}/retry/` |
| 인수인계 (`H-01~03`) | `GET|POST /api/v1/handover/`, `POST /api/v1/handover/{id}/confirm/` |
| Mart·대시보드 (`D-01~08`) | `POST /api/v1/marts/refresh/`, `GET /api/v1/marts/latest/`, `GET /api/v1/dashboard/{summary|shifts|defect-types|devices|models|failures}/` |
