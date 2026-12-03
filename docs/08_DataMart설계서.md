# 08. Data Mart 설계서

> **프로젝트명:** 배추 이물검출 AI 서빙 및 품질 분석 시스템  
> **문서 버전:** DB 설계 기준선 v1.0 (v0.6 반영 확정)  
> **작성일:** 2026-12-03

---

## 1. Lakehouse 및 Data Mart 아키텍처

```mermaid
flowchart TD
    DB["PostgreSQL · 운영 DB (OLTP)<br/>InspectionJob / InferenceEvent / DetectionResult"] -->|ORM 데이터 추출| B["Bronze · 원본 추출본<br/>data/bronze/bronze_events.jsonl<br/>data/bronze/bronze_jobs.jsonl"]
    B -->|KST 교대 파생·자료형 정리| S["Silver · 분석용 정제<br/>data/silver/silver_events.parquet<br/>data/silver/silver_detections.parquet"]
    S -->|교대·유형·장치·모델 집계| G["Gold / Data Mart<br/>mart_shift.parquet<br/>mart_defect_type.parquet<br/>mart_device.parquet<br/>mart_model.parquet"]
    G --> M["MartSnapshot (PostgreSQL)<br/>generated_at · source_count · output_dir · summary"]
    M --> C["DRF API → Chart.js<br/>관리자 대시보드 & 교대 인수인계"]
```

- **MartSnapshot vs Data Mart 구분:**
  - `MartSnapshot`은 PostgreSQL에 저장되는 **집계 실행 1회당 1줄**의 이력·요약 테이블이다.
  - `Data Mart`는 `data/gold/`에 생성되는 **Parquet·JSON 분석 파일**이다. 둘은 서로 다른 원본이 아니라 동일 집계 실행의 산출물이다.

---

## 2. Data Mart 목록 및 설계 명세

### 2-1. `mart_shift` (교대별 검사 현황 — 핵심 Mart)

| 항목 | 정의 |
| --- | --- |
| 목적 | 교대(주간·야간·교대 외) 및 일별 검사 건수, 불량 판정률, 인수인계 보고서 집계 |
| 원본 데이터 | `InferenceEvent` (검사 결과), `InspectionJob` (작업 실패 수) |
| 저장 단위 (Grain) | **날짜(KST) + 교대(`shift`) + 검사 종류(`task`)별 1줄** |
| 교대 기준 시각 | 검사 결과: `InferenceEvent.captured_at`(KST) / 작업·실패율: `InspectionJob.created_at`(KST) |
| 저장 형식 | `data/gold/mart_shift.parquet`, `gold_summary.json` |
| 검증 기준 | 동일 원본 기간의 `InferenceEvent` 총 건수 == `SUM(mart_shift.total_count)` |

**컬럼 명세**

| 컬럼명 | 역할 | 자료형 | 설명 |
| --- | --- | --- | --- |
| `date` | Dimension | `Date` (`YYYY-MM-DD`) | KST 기준 날짜 |
| `shift` | Dimension | `String` | `DAY` (08~16), `NIGHT` (16~24), `OFF_SHIFT` (00~08) |
| `task` | Dimension | `String` | `cabbage_inspection` |
| `ok_count` | Measure | `Integer` | 정상 판정 건수 |
| `ng_count` | Measure | `Integer` | 불량 판정 건수 |
| `unknown_count` | Measure | `Integer` | 판정불가 건수 |
| `total_count` | Measure | `Integer` | 전체 검사 결과 건수 (`ok + ng + unknown`) |
| `ng_rate_pct` | Measure | `Float (NULL 허용)` | `NG ÷ (OK + NG) × 100` (분모 0이면 `NULL` → 화면 `N/A`) |
| `finished_job_count` | Measure | `Integer` | 해당 교대 종료 작업 수 (`SUCCESS + FAILED`, `Job.created_at` 기준) |
| `failed_job_count` | Measure | `Integer` | 해당 교대 실패 작업 수 (`FAILED`, `Job.created_at` 기준) |
| `job_fail_rate_pct` | Measure | `Float (NULL 허용)` | `failed_job_count ÷ finished_job_count × 100` (분모 0이면 `NULL`) |

---

### 2-2. `mart_defect_type` (이물 유형별 검출 현황)

| 항목 | 정의 |
| --- | --- |
| 목적 | 교대·날짜별 확정 이물 유형(Class 0~3, 5, 6) 검출 빈도 및 TOP 이물 분석 |
| 원본 데이터 | `DetectionResult` JOIN `DetectionClass` JOIN `InferenceEvent` |
| 저장 단위 (Grain) | **날짜(KST) + 교대(`shift`) + `class_id`별 1줄** |
| 필터 조건 | `DetectionClass.is_defect = TRUE AND is_enabled = TRUE` **AND** `DetectionResult.confidence >= 0.50` |

**컬럼 명세**

| 컬럼명 | 역할 | 자료형 | 설명 |
| --- | --- | --- | --- |
| `date` | Dimension | `Date` | `InferenceEvent.captured_at` (KST) 기준 날짜 |
| `shift` | Dimension | `String` | `DAY` / `NIGHT` / `OFF_SHIFT` |
| `class_id` | Dimension | `Integer` | 이물 클래스 ID (`0~3, 5, 6`) |
| `class_name` | Dimension | `String` | 영문 클래스명 (`DetectionClass` 조인) |
| `class_label_ko` | Dimension | `String` | 한글 클래스명 (`DetectionClass` 조인) |
| `detection_count` | Measure | `Integer` | 확정 이물 검출 개수 (단위: 개) |

---

### 2-3. `mart_device` (장치별 검사 · 판정불가 현황)

| 항목 | 정의 |
| --- | --- |
| 목적 | 장치·라인별 검사량, 불량 건수, 카메라 이상 징후(`UNKNOWN` 급증) 모니터링 |
| 원본 데이터 | `InferenceEvent` JOIN `Device` |
| 저장 단위 (Grain) | **날짜(KST) + 교대(`shift`) + `device_id`별 1줄** |

**컬럼 명세**

| 컬럼명 | 역할 | 자료형 | 설명 |
| --- | --- | --- | --- |
| `date` | Dimension | `Date` | `captured_at` (KST) 기준 날짜 |
| `shift` | Dimension | `String` | `DAY` / `NIGHT` / `OFF_SHIFT` |
| `device_id` | Dimension | `String` | 장치 고유코드 (`LINE1-CAM01`) |
| `line_name` | Dimension | `String` | 소속 라인 (`Line1`, `Line2`) |
| `total_count` | Measure | `Integer` | 장치별 전체 검사 건수 |
| `ng_count` | Measure | `Integer` | 장치별 불량 판정 건수 |
| `unknown_count` | Measure | `Integer` | 장치별 판정불가 건수 |

---

### 2-4. `mart_model` (모델 버전별 추론 성능 현황)

| 항목 | 정의 |
| --- | --- |
| 목적 | YOLO 모델 버전별 추론 건수 및 평균 응답시간(`ai_http`) 비교 |
| 원본 데이터 | `InferenceEvent` LEFT JOIN `InspectionJob` LEFT JOIN `AIModel` |
| 저장 단위 (Grain) | **날짜(KST) + 모델(`model_key`) + 버전(`model_version`)별 1줄** |

**컬럼 명세**

| 컬럼명 | 역할 | 자료형 | 설명 |
| --- | --- | --- | --- |
| `date` | Dimension | `Date` | `captured_at` (KST) 기준 날짜 |
| `model_key` | Dimension | `String` | 모델 식별키 (미연결 시 `'unknown'`) |
| `model_version` | Dimension | `String` | 모델 버전 (미연결 시 `'unknown'`) |
| `event_count` | Measure | `Integer` | 전체 추론 건수 (Edge 포함) |
| `job_linked_count` | Measure | `Integer` | `job_id IS NOT NULL`인 Job 경유 건수 |
| `avg_ai_http_ms` | Measure | `Float (NULL 허용)` | Job 경유 건의 `durations_ms->>'ai_http'` 평균 (Edge 직접 전송 건 제외, Job 경유 0건이면 `NULL`) |
| `avg_inference_ms` | Measure | `Float (NULL 허용)` | `details->>'inference_ms'` 평균 (Edge 포함 순수 추론시간) |
