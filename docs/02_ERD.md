# 02. ERD (데이터 구조 및 관계 설계)

> **프로젝트명:** 배추 이물검출 AI 서빙 및 품질 분석 시스템 (3조 김치워리어)  
> **문서 버전:** v1.2 (실제 ORM `drf/kimchi/models.py` v1.1 11개 테이블 100% 일치 반영)  
> **최종 수정일:** 2026-12-10

---

## 1. 엔티티 목록 (운영 DB 11개 테이블 + 분석 Mart 4종)

| 구분 | 엔티티 (ORM 모델) | 실제 DB 테이블명 | 저장 단위 (Grain) | 주요 역할 |
| --- | --- | --- | --- | --- |
| 운영 DB (1) | `User` | `accounts_user` | 사용자 1명당 1줄 | 작업자·관리자 계정, 가입 승인 상태(`PENDING`/`APPROVED`/`REJECTED`) |
| 운영 DB (2) | `Device` | `inspections_device` | 검사 장치 1대당 1줄 | 라인별 컨베이어 카메라, 운전(`is_running`)·사용(`is_active`) 상태 |
| 운영 DB (3) | `UserLine` | `inspections_userline` | 작업자 × 담당 장치 1건당 1줄 | `User` ↔ `Device` N:M 담당 라인 매핑 |
| 운영 DB (4) | `AIModel` | `inspections_aimodel` | AI 모델 버전 1개당 1줄 | YOLO 모델 키·버전 및 단일 활성(`is_active`) 관리 |
| 운영 DB (5) | `DecisionRule` | `inspections_decisionrule` | 판정 기준 버전 1개당 1줄 | `ng_threshold(0.50)`·`review_threshold(0.25)` 및 단일 활성 관리 |
| 운영 DB (6) | `DetectionClass` | `inspections_detectionclass` | 검출 클래스(`0~6`) 1개당 1줄 | 3NF 정규화 클래스 마스터 (`is_defect`, `is_enabled`) |
| 운영 DB (7) | `InspectionJob` | `inspections_inspectionjob` | 검사 요청 1회당 1줄 | 작업 상태(`PENDING`/`RUNNING`/`SUCCESS`/`FAILED`), `input_ref`, `retry_of`, 장치 추적 |
| 운영 DB (8) | `InferenceEvent` | `inspections_inferenceevent` | 최종 검사 결과 1건당 1줄 | `InspectionJob` 1:1 결과, AI 판정(`OK`/`NG`/`UNKNOWN`), 판정 검토(`final_decision`), NG 조치(`action_type`) |
| 운영 DB (9) | `DetectionResult` | `inspections_detectionresult` | 저장 기준(`>=0.25`) 검출 객체 1개당 1줄 | 개별 검출 클래스, 신뢰도, 정규화 BBox 좌표 |
| 운영 DB (10) | `HandoverNote` | `inspections_handovernote` | 날짜 × 교대 × 장치 1건당 1줄 | 교대 인수인계 메모 작성 및 관리자 확인 기록 |
| 운영 DB (11) | `MartSnapshot` | `inspections_martsnapshot` | Data Mart 집계 실행 1회당 1줄 | 집계 시각, 원본 건수, 출력 경로, 요약 JSON |
| 분석 Mart | `mart_shift`, `mart_defect_type`, `mart_device`, `mart_model` | Parquet / JSON 파일 | 날짜(KST) + 교대/유형/장치/모델별 1줄 | 대시보드·통계 API용 집계 Gold Mart |

---

## 2. 개념 ERD

![개념적 ERD](images/step04_conceptual_erd.svg)

```mermaid
flowchart TD
    U["User · 사용자"] --- UL["UserLine · 담당 라인"]
    D["Device · 검사 장치"] --- UL
    U --- J["InspectionJob · 검사 요청"]
    D --- J
    J ---|retry_of| J
    J ---|1:1| E["InferenceEvent · 최종 검사 결과"]
    A["AIModel · AI 모델 버전"] --- E
    DR["DecisionRule · 판정 기준"] --- E
    U ---|reviewed_by / action_by| E
    U ---|created_by| DR
    E --- R["DetectionResult · 검출 객체 상세"]
    C["DetectionClass · 검출 클래스 마스터"] --- R
    D --- HN["HandoverNote · 인수인계 메모"]
    U ---|written_by / confirmed_by| HN
    E -. 교대·유형별 집계 .-> M["Data Mart<br/>(mart_shift / defect_type / device / model)"]
    J -. 실패율·응답시간 집계 .-> M
    M -. 실행 이력 .-> S["MartSnapshot · 집계 이력"]
```

- **실선:** 운영 DB(OLTP) 11개 테이블 간 업무 관계 (PK/FK 연결)
- **점선:** 분석용(OLAP) Lakehouse · Data Mart 집계 및 이력 저장 흐름

---

## 3. 논리 ERD (`drf/kimchi/models.py` v1.1 기준)

![논리적 ERD v1.1](images/step05_logical_erd_v11.svg)

```mermaid
erDiagram
    USER ||--o{ USER_LINE : "assigned"
    DEVICE ||--o{ USER_LINE : "assigned_to"
    USER o|--o{ INSPECTION_JOB : "requests (user_id NULL 허용)"
    DEVICE ||--o{ INSPECTION_JOB : "executes (device_id NOT NULL)"
    INSPECTION_JOB o|--o{ INSPECTION_JOB : "retries (retry_of)"
    INSPECTION_JOB ||--o| INFERENCE_EVENT : "produces (1:1, job_id NOT NULL UK)"
    AI_MODEL o|--o{ INFERENCE_EVENT : "predicts (ai_model_id NULL 허용)"
    DECISION_RULE ||--o{ INFERENCE_EVENT : "applies (decision_rule_id NOT NULL)"
    USER o|--o{ DECISION_RULE : "creates (created_by)"
    USER o|--o{ INFERENCE_EVENT : "reviews / actions (reviewed_by, action_by)"
    INFERENCE_EVENT ||--o{ DETECTION_RESULT : "contains (1 : 0..N)"
    DETECTION_CLASS ||--o{ DETECTION_RESULT : "classifies (1 : 0..N)"
    DEVICE ||--o{ HANDOVER_NOTE : "records (device_id NOT NULL)"
    USER ||--o{ HANDOVER_NOTE : "writes (written_by NOT NULL)"
    USER o|--o{ HANDOVER_NOTE : "confirms (confirmed_by NULL 허용)"

    USER {
        bigint id PK
        string username UK
        string password
        boolean is_active
        string approval_status
        boolean is_staff
        datetime date_joined
    }
    DEVICE {
        bigint id PK
        string device_id UK
        string name
        string line_name
        string device_type
        boolean is_running
        boolean is_active
        datetime last_seen_at
    }
    USER_LINE {
        bigint id PK
        bigint user_id FK,UK
        bigint device_id FK,UK
    }
    AI_MODEL {
        bigint id PK
        string model_key UK
        string version UK
        string name
        boolean is_active
    }
    DECISION_RULE {
        bigint id PK
        string version UK
        float ng_threshold
        float review_threshold
        boolean is_active
        bigint created_by FK
        datetime created_at
    }
    DETECTION_CLASS {
        smallint class_id PK
        string class_name UK
        string class_label_ko
        boolean is_defect
        boolean is_enabled
    }
    INSPECTION_JOB {
        uuid id PK
        bigint user_id FK
        bigint device_id FK
        string task
        string status
        string input_ref
        uuid request_id UK
        json durations_ms
        text error_message
        uuid retry_of FK
        datetime created_at
    }
    INFERENCE_EVENT {
        bigint id PK
        string event_id UK
        uuid job_id FK,UK
        bigint ai_model_id FK
        string task
        string source_mode
        string predicted_label
        string expected_label
        float confidence
        string decision
        bigint decision_rule_id FK
        string final_decision
        bigint reviewed_by FK
        datetime reviewed_at
        text review_reason
        string action_type
        bigint action_by FK
        datetime action_at
        json reasons
        json details
        datetime captured_at
        datetime recorded_at
    }
    DETECTION_RESULT {
        bigint id PK
        bigint inference_event_id FK
        smallint class_id FK
        float confidence
        float bbox_x1
        float bbox_y1
        float bbox_x2
        float bbox_y2
    }
    HANDOVER_NOTE {
        bigint id PK
        date date UK
        string shift UK
        bigint device_id FK,UK
        text note
        bigint written_by FK
        datetime written_at
        bigint confirmed_by FK
        datetime confirmed_at
    }
    MART_SNAPSHOT {
        bigint id PK
        datetime generated_at
        int source_count
        string output_dir
        json summary
    }
```

### 테이블 관계 (Cardinality) 설정 기준 (`models.py` v1.1 일치)

| 관계 | 유형 | NULL / 삭제 규칙 | 설계 이유 |
| --- | --- | --- | --- |
| `User` ↔ `Device` (`UserLine`) | `N : M` | `NOT NULL`, `ON DELETE CASCADE` | 작업자별 담당 라인(장치) 접근 제어 |
| `User` → `InspectionJob` | `0..1 : 0..N` | `user_id` NULL 허용, `SET NULL` | 자동 스케줄러 실행 시 작업자 없이 Job 생성 가능 |
| `Device` → `InspectionJob` | `1 : 0..N` | `device_id` **NOT NULL**, `NO ACTION` | `FAILED` 작업으로 Event가 없어도 실패 발생 장치를 추적 |
| `InspectionJob` → `InspectionJob` | `0..1 : 0..N` | `retry_of` NULL 허용, `SET NULL` | 실패 Job 재시도(`R-03`) 시 원본 Job 이력 보존 |
| `InspectionJob` ↔ `InferenceEvent` | `1 : 0..1` | `job_id` **NOT NULL (1:1 UK)**, `NO ACTION` | v1.1에서 Edge 직접 전송 제외 — 모든 Event는 Job을 경유하며 `device`/`input_ref`는 Job에서 조회(`@property`) |
| `AIModel` → `InferenceEvent` | `0..1 : 0..N` | `ai_model_id` NULL 허용, `SET NULL` | 모델 정보 누락 시 Mart에서 `"unknown"`으로 집계 |
| `DecisionRule` → `InferenceEvent` | `1 : 0..N` | `decision_rule_id` **NOT NULL**, `NO ACTION` | 어떤 판정 기준 버전으로 판정했는지 이력 추적 |
| `InferenceEvent` → `DetectionResult` | `1 : 0..N` | `inference_event_id` **NOT NULL**, `CASCADE` | 정상(`OK`) 0건, 불량(`NG`) N건 (제품 수 vs 이물 수 분리) |
| `DetectionClass` → `DetectionResult` | `1 : 0..N` | `class_id` **NOT NULL**, `NO ACTION` | 3NF 정규화(중복 제거) 및 허용 클래스(`0~6`) 강제 |
| `Device` · `User` → `HandoverNote` | `1 : 0..N` | `device_id`/`written_by` **NOT NULL**, `confirmed_by` NULL 허용 | `(date, shift, device)` 복합 UNIQUE로 교대당 메모 1건 보장 |

---

## 4. 물리 ERD

![물리적 ERD v1.1](images/step06_physical_erd_v11.svg)

- `AIModel`의 `(model_key, version)` 복합 고유키 및 `is_active = TRUE` 단일 활성 부분 유니크(`uq_aimodel_single_active`)를 적용한다.
- `DecisionRule`의 `is_active = TRUE` 단일 활성 부분 유니크(`uq_decisionrule_single_active`)를 적용한다.
- `MartSnapshot`은 Data Mart 집계 실행 이력을 관리하며 운영 테이블과 직접 FK로 연결하지 않는다.
- 상세 컬럼·자료형·CHECK 제약·인덱스 및 미사용(확장 예약) 컬럼 분석은 [03_테이블명세서.md](03_테이블명세서.md)에 정의한다.

---

## 5. Lakehouse 데이터 구조 (3-1회차 설계)

```mermaid
flowchart TD
    DB["PostgreSQL / SQLite · 운영 DB (OLTP)<br/>InspectionJob / InferenceEvent / DetectionResult"] -->|ORM 데이터 추출| B["Bronze · 원본 추출본<br/>bronze_events.jsonl / bronze_jobs.jsonl"]
    B -->|KST 교대 파생·자료형 정제| S["Silver · 분석용 정제<br/>silver_events.parquet / silver_detections.parquet"]
    S -->|교대·유형·장치·모델 집계| G["Gold / Data Mart<br/>mart_shift / mart_defect_type / mart_device / mart_model"]
    G --> M["MartSnapshot (운영 DB)<br/>generated_at · source_count · output_dir · summary"]
    M --> C["DRF API → Chart.js<br/>관리자 대시보드 & 교대 인수인계"]
```

---

## 6. Data Mart 구조

| Mart 파일명 | 저장 단위 (Grain) | 주요 활용 화면 |
| --- | --- | --- |
| `mart_shift.parquet` | 날짜(KST) + 교대(`shift`) + 검사 종류(`task`) | 대시보드(`SCR-06`) 교대 차트 · KPI 요약 |
| `mart_defect_type.parquet` | 날짜(KST) + 교대(`shift`) + 이물 클래스(`class_id`) | 대시보드(`SCR-06`) 이물 유형별 차트 |
| `mart_device.parquet` | 날짜(KST) + 교대(`shift`) + 장치(`device_id`) | 대시보드(`SCR-06`) 장치별 검사·판정보류 차트 |
| `mart_model.parquet` | 날짜(KST) + 모델(`model_key`) + 버전(`model_version`) | 대시보드(`SCR-06`) 모델별 추론 수·평균 응답시간 차트 |
| `MartSnapshot` (`inspections_martsnapshot`) | 집계 실행 1회당 1줄 | 마지막 집계 시각 및 요약 JSON 캐시 |
