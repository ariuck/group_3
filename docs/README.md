# 배추 이물검출 AI 서빙 — DB 설계 산출물

강사님 **AI 서빙 프로젝트 DB 설계 가이드** STEP 01~09 기준.

- 피그마 (STEP 01~07 전체, 1페이지): https://www.figma.com/design/1AZCi3PmgqlANoTKmnptwy
- 설계 문서 01~11 (글): 팀 드라이브 `김치워리어/손상우` — **DB 설계 기준선 v1.0**

## STEP 진행 상태

| STEP | 내용 | 상태 | 어디 |
| --- | --- | --- | --- |
| 01 | 요구사항 정의 | ✅ | 피그마 · 문서 01 |
| 02 | 데이터 기준 | ✅ | 피그마 · 문서 02~04 |
| 03 | KPI 정의 | ✅ | 피그마 · 문서 05 |
| 04 | 개념 ERD | ✅ | 피그마 · [design/step04_conceptual_erd.svg](design/step04_conceptual_erd.svg) |
| 05 | 논리 ERD + Data Mart 설계 | ✅ | 피그마 · 문서 06, 08, 09 |
| 06 | 물리 ERD + 테이블 명세서(6-1) + 제약·인덱스(6-2) | ✅ | 피그마 · [design/step06_physical_erd.svg](design/step06_physical_erd.svg) · 문서 07 |
| 07 | 검증 · 기준선 v1.0 | ✅ | 피그마 · 문서 10, 11 |
| 08 | DB 구현 (ORM) | ✅ | [`drf/kimchi/models.py`](../drf/kimchi/models.py), `migrations/` |
| 09 | Data Mart 집계 | ✅ 집계 코드 / ⏳ 대시보드 | [`drf/kimchi/marts.py`](../drf/kimchi/marts.py) |

## 핵심 기준 (기준선 v1.0)

- 테이블 8개: User, Device, AIModel, DetectionClass, InspectionJob, InferenceEvent, DetectionResult, MartSnapshot
- 저장 `confidence ≥ 0.25`, NG `≥ 0.50`
- 확정 이물 = `is_defect AND is_enabled AND confidence ≥ 0.50` → Class 0~3, 5, 6 (4 고무장갑은 미사용, 검출되면 UNKNOWN)
- Mart 4개: `mart_shift`(날짜+교대+검사종류), `mart_defect_type`(날짜+교대+클래스), `mart_device`(날짜+교대+장치), `mart_model`(날짜+모델+버전)
- 교대(KST): DAY 08~16, NIGHT 16~24, OFF_SHIFT 00~08 — Event 는 `captured_at`, Job 은 `created_at` 기준

## 실행 (drf/)

```bash
cd drf
uv venv .venv && uv pip install -p .venv -r requirements.txt
.venv/bin/python manage.py migrate                 # 테이블 8개 + 초기 데이터(클래스 7, 장치 2, 모델 1)
.venv/bin/python manage.py test kimchi             # STEP 07 검증 숫자 확인
.venv/bin/python manage.py build_marts --sample    # STEP 07 시나리오로 Mart 4개 CSV 생성
```

PostgreSQL 은 환경변수 `POSTGRES_DB`(+ `POSTGRES_USER`, `POSTGRES_PASSWORD`, `POSTGRES_HOST`, `POSTGRES_PORT`)를 주면 사용한다. 없으면 sqlite3.
