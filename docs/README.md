# 배추 이물검출 AI 서빙 — DB 설계 산출물

강사님 **AI 서빙 프로젝트 DB 설계 가이드** STEP 01~09 기준.

- 피그마 (STEP 01~07 전체, 1페이지): https://www.figma.com/design/l6y6xXDBbAqLZx05B7PQYF
- 설계 문서 01~11 (글): 팀 드라이브 `김치워리어/손상우`
- **현재 기준: DB 설계 v1.1** (2026-12-04) — 엣지 장치 · 사진 수동 검사 제외, 관리자 권한 확장, 테이블 11개

## STEP 진행 상태

| STEP | 내용 | 상태 | 어디 |
| --- | --- | --- | --- |
| 01 | 요구사항 정의 (FR-01~23 · SCR-01~08) | ✅ | 피그마 · 문서 01 |
| 02 | 데이터 기준 | ✅ | 피그마 · 문서 02~04 |
| 03 | KPI 정의 (KPI-01~12) | ✅ | 피그마 · 문서 05 |
| 04 | 개념 ERD | ✅ | 피그마 · [v1.0 그림](design/step04_conceptual_erd.svg) (v1.1 은 피그마) |
| 05 | 논리 ERD + Data Mart 설계 | ✅ | 피그마 · [design/step05_logical_erd_v11.svg](design/step05_logical_erd_v11.svg) · 문서 06, 08, 09 |
| 06 | 물리 ERD + 테이블 명세서(6-1) + 제약·인덱스(6-2) | ✅ | 피그마 · [design/step06_physical_erd_v11.svg](design/step06_physical_erd_v11.svg) · 문서 07 ([v1.0 그림](design/step06_physical_erd.svg)) |
| 07 | 검증 · 기준선 | ✅ | 피그마 · 문서 10, 11 |
| 08 | DB 구현 (ORM) | ✅ | [`drf/accounts/models.py`](../drf/accounts/models.py) · [`drf/inspections/models.py`](../drf/inspections/models.py) · `migrations/` |
| 09 | Lakehouse · Data Mart · 대시보드 | ✅ | [`drf/inspections/services/lakehouse.py`](../drf/inspections/services/lakehouse.py) · API D-01~08 · `/dashboard/` |

## 핵심 기준 (v1.1)

- 테이블 11개
  - 사용자: `accounts_user`
  - 기준 정보: `inspections_device` · `userline` · `aimodel` · `decisionrule` · `detectionclass`
  - 검사 기록: `inspections_inspectionjob` · `inferenceevent` · `detectionresult`
  - 운영: `inspections_handovernote` · `martsnapshot`
- Job : Event = 1 : 0..1 (`job_id` UNIQUE · NOT NULL). 작업 실패(FAILED) ≠ 불량(NG)
- 판정 규칙(DecisionRule v1.0): 저장 `confidence ≥ 0.25`, NG `≥ 0.50`, 그 사이는 판정보류(UNKNOWN). 4번 고무장갑(사용 중지)은 판정보류
- 확정 이물 = `is_defect AND is_enabled AND confidence ≥ 판정 당시 규칙 NG 기준` → Class 0~3, 5, 6
- 삭제 규칙은 DB FK 에 건다: CASCADE 3 · SET NULL 7 · NO ACTION(= PROTECT) 6. 명세서 기본값은 DB DEFAULT 로도 건다
- Data Mart 4개 (Bronze JSONL → Silver Parquet → Gold Parquet, `drf/lakehouse/`)
  - `mart_shift` (날짜 + 교대 + 검사 종류)
  - `mart_defect_type` (날짜 + 교대 + 클래스)
  - `mart_device` (날짜 + 교대 + 장치)
  - `mart_model` (날짜 + 모델 + 버전)
  - 실행할 때마다 MartSnapshot 1행이 남는다
- 판정 집계는 AI 판정 `decision` 기준 (`final_decision` 은 KPI-11)
- 교대(KST): DAY 08~16, NIGHT 16~24, OFF_SHIFT 00~08 — Event 는 `captured_at`, Job 은 `created_at` 기준

## 실행 (drf/)

```bash
cd drf
uv venv .venv && uv pip install -p .venv -r requirements.txt
cp .env.example .env                               # PostgreSQL 쓸 때 (비밀번호 수정)
bash scripts/setup_postgres.sh                     # PostgreSQL 계정 · DB 만들기 (sudo)
.venv/bin/python manage.py migrate                 # 테이블 11개 + 기준 데이터(클래스 7 · 규칙 v1.0 · 모델 1 · 장치 1)
.venv/bin/python manage.py test                    # 제약 · 삭제 규칙 · Data Mart · 대시보드 API 테스트
.venv/bin/python manage.py seed_demo               # 시연 데이터 (장치 3대 · 14일)
.venv/bin/python manage.py refresh_marts           # D-01 과 같은 집계
.venv/bin/python manage.py createsuperuser         # 대시보드 · 관리 화면 로그인용
.venv/bin/python manage.py runserver               # http://127.0.0.1:8000/dashboard/
```

PostgreSQL 은 환경변수(또는 `drf/.env`) `POSTGRES_DB`(+ `POSTGRES_USER`, `POSTGRES_PASSWORD`, `POSTGRES_HOST`, `POSTGRES_PORT`)를 주면 사용한다. 없으면 sqlite3.

> v1.0(테이블 8개)으로 구현했던 `drf/kimchi` 의 모델 · `marts.py` 는 v1.1 구현으로 대체했다 (이력은 PR #11).
