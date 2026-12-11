# 02. ERD (데이터 구조 및 관계 설계)

> **프로젝트명:** 배추 이물검출 AI 서빙 및 품질 분석 시스템 (3조 김치워리어)  
> **문서 버전:** v1.2 (현재 코드 기준 갱신 — `drf/kimchi/models.py` 테이블 11개 · 관계 · 삭제 규칙과 일치)  
> **최종 수정일:** 2026-12-10

---

## 1. 엔티티 목록

운영 DB 테이블 11개는 `drf/kimchi/models.py`의 모델 11개와 1:1로 대응한다 (테이블 이름은 `Meta.db_table`로 고정).

| 구분 | 엔티티 (모델) | 테이블 | 저장 단위 (Grain) | 주요 역할 |
| --- | --- | --- | --- | --- |
| 사용자 | `User` | `accounts_user` | 사용자 1명당 1줄 | 작업자·관리자 계정, 가입 승인 상태(`PENDING`/`APPROVED`/`REJECTED`) |
| 기준 정보 | `Device` | `inspections_device` | 라인 카메라 1대당 1줄 | 라인 이름, 운전 중(`is_running`)·사용 여부(`is_active`), 최근 접속 시각 |
| 기준 정보 | `UserLine` | `inspections_userline` | 작업자–담당 라인 연결 1건당 1줄 | `User`–`Device` N:M 연결, 작업자 권한 범위 |
| 기준 정보 | `AIModel` | `inspections_aimodel` | AI 모델 버전 1개당 1줄 | YOLO 모델 키·버전, 활성 버전 1개 |
| 기준 정보 | `DecisionRule` | `inspections_decisionrule` | 판정 기준 버전 1개당 1줄 | `ng_threshold`(0.50)·`review_threshold`(0.25), 활성 규칙 1개 |
| 기준 정보 | `DetectionClass` | `inspections_detectionclass` | 검출 클래스(`0~6`) 1개당 1줄 | 3NF 클래스 마스터 (`is_defect`, `is_enabled`) |
| 검사 기록 | `InspectionJob` | `inspections_inspectionjob` | 검사 작업 1회당 1줄 | 작업 상태(`PENDING`/`RUNNING`/`SUCCESS`/`FAILED`), 입력 이미지(`input_ref`), 재시도 원본(`retry_of`), 처리시간 |
| 검사 기록 | `InferenceEvent` | `inspections_inferenceevent` | 성공한 Job 1건당 결과 1줄 | AI 판정(`OK`/`NG`/`UNKNOWN`), 사유, 품질 지표, 판정 검토·NG 조치 기록 |
| 검사 기록 | `DetectionResult` | `inspections_detectionresult` | 저장 기준(`>=0.25`) 검출 객체 1개당 1줄 | 검출 클래스, 신뢰도, 정규화 BBox 좌표 |
| 운영 | `HandoverNote` | `inspections_handovernote` | 날짜 + 교대 + 라인 1건당 1줄 | 교대 인수인계 메모, 작성자·관리자 확인 |
| 운영 | `MartSnapshot` | `inspections_martsnapshot` | Data Mart 집계 실행 1회당 1줄 | 집계 시각, 원본 건수, 출력 폴더, 요약 JSON (FK 없음) |
| 분석 Mart | `mart_shift`, `mart_defect_type`, `mart_device`, `mart_model` | Parquet 파일 | 날짜(KST) + 교대/유형/장치/모델별 1줄 | 대시보드 집계 (`drf/kimchi/lakehouse.py`) |

---

## 2. 개념 ERD

![개념적 ERD](images/step04_conceptual_erd.svg)

```mermaid
flowchart TD
    U["User · 사용자"] --- UL["UserLine · 담당 라인"]
    D["Device · 라인 카메라"] --- UL
    U --- J["InspectionJob · 검사 작업"]
    D --- J
    J --- J2["InspectionJob · 재시도 Job (retry_of)"]
    J --- E["InferenceEvent · 검사 결과"]
    A["AIModel · AI 모델 버전"] --- E
    DR["DecisionRule · 판정 기준"] --- E
    E --- R["DetectionResult · 검출 객체"]
    C["DetectionClass · 클래스 마스터"] --- R
    D --- H["HandoverNote · 인수인계 메모"]
    U --- H
    E -. 교대·유형·장치·모델별 집계 .-> M["Data Mart<br/>(mart_shift / defect_type / device / model)"]
    J -. 실패율·응답시간 집계 .-> M
    M -. 실행 이력 .-> S["MartSnapshot · 집계 이력"]
```

- **실선:** 운영 DB(OLTP) 테이블 간 업무 관계 (PK/FK 연결)
- **점선:** 분석용(OLAP) Lakehouse · Data Mart 집계 및 이력 저장 흐름
- 검사 결과의 장치·입력 이미지는 `InferenceEvent`에 따로 저장하지 않고 `job.device`, `job.input_ref`로 읽는다 (`InferenceEvent.device`, `InferenceEvent.input_ref` 프로퍼티).

---

## 3. 논리 ERD

```mermaid
erDiagram
    USER ||--o{ USER_LINE : "담당 (user_id)"
    DEVICE ||--o{ USER_LINE : "담당 (device_id)"
    USER o|--o{ INSPECTION_JOB : "요청 (user_id NULL 허용)"
    DEVICE ||--o{ INSPECTION_JOB : "검사 (device_id NOT NULL)"
    INSPECTION_JOB o|--o{ INSPECTION_JOB : "재시도 (retry_of)"
    INSPECTION_JOB ||--o| INFERENCE_EVENT : "결과 (job_id UNIQUE NOT NULL)"
    AI_MODEL o|--o{ INFERENCE_EVENT : "추론 (ai_model_id NULL 허용)"
    DECISION_RULE ||--o{ INFERENCE_EVENT : "판정 기준 (decision_rule_id)"
    USER o|--o{ INFERENCE_EVENT : "검토·조치 (reviewed_by, action_by)"
    INFERENCE_EVENT ||--o{ DETECTION_RESULT : "검출 (1 : 0..N)"
    DETECTION_CLASS ||--o{ DETECTION_RESULT : "분류 (class_id)"
    USER o|--o{ DECISION_RULE : "작성 (created_by)"
    DEVICE ||--o{ HANDOVER_NOTE : "라인 (device_id)"
    USER ||--o{ HANDOVER_NOTE : "작성·확인 (written_by, confirmed_by)"

    USER {
        bigint id PK
        string username UK
        string password
        string approval_status
        boolean is_active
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
        bigint user_id FK
        bigint device_id FK
    }
    AI_MODEL {
        bigint id PK
        string model_key
        string version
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
        int class_id PK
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
        string error_message
        uuid retry_of FK
        datetime created_at
    }
    INFERENCE_EVENT {
        bigint id PK
        string event_id UK
        uuid job_id FK,UK
        bigint ai_model_id FK
        bigint decision_rule_id FK
        string task
        string source_mode
        string predicted_label
        string expected_label
        float confidence
        string decision
        string final_decision
        bigint reviewed_by FK
        datetime reviewed_at
        string review_reason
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
        int class_id FK
        float confidence
        float bbox_x1
        float bbox_y1
        float bbox_x2
        float bbox_y2
    }
    HANDOVER_NOTE {
        bigint id PK
        date date
        string shift
        bigint device_id FK
        string note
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

### 테이블 관계 (Cardinality) 설정 기준

| 관계 | 유형 | NULL 허용 · 삭제 규칙 | 설계 이유 |
| --- | --- | --- | --- |
| `User` ↔ `Device` (`UserLine`) | `N : M` | NOT NULL · `CASCADE`, `UNIQUE(user, device)` | 작업자는 담당 라인만 시작·정지·조회 (`accessible_device_ids`) |
| `User` → `InspectionJob` | `0..1 : 0..N` | `user_id` NULL 허용 · `SET NULL` | 사용자 삭제 후에도 검사 기록 유지 |
| `Device` → `InspectionJob` | `1 : 0..N` | `device_id` **NOT NULL** · `NO ACTION` | `FAILED` 작업으로 Event가 없어도 실패 장치를 추적 |
| `InspectionJob` → `InspectionJob` | `0..1 : 0..N` | `retry_of` NULL 허용 · `SET NULL` | 실패 Job은 그대로 두고 재시도는 새 Job으로 기록 (`R-03`) |
| `InspectionJob` ↔ `InferenceEvent` | `1 : 0..1` | `job_id` **UNIQUE · NOT NULL** · `NO ACTION` | 모든 결과는 Job을 거친다. Job `FAILED`면 Event 0건 (작업 실패 ≠ 불량) |
| `AIModel` → `InferenceEvent` | `0..1 : 0..N` | `ai_model_id` NULL 허용 · `SET NULL` | 모델 정보 없는 결과는 Mart에서 `unknown`으로 집계 |
| `DecisionRule` → `InferenceEvent` | `1 : 0..N` | NOT NULL · `NO ACTION` | 결과마다 적용한 판정 기준 버전을 남긴다 |
| `User` → `InferenceEvent` (`reviewed_by`, `action_by`) | `0..1 : 0..N` | NULL 허용 · `SET NULL` | 판정 검토(`R-02`)·NG 조치(`I-06`) 기록자 |
| `InferenceEvent` → `DetectionResult` | `1 : 0..N` | NOT NULL · `CASCADE` | 정상(OK) 0건, 불량(NG) N건. 결과 삭제 시 검출도 삭제 |
| `DetectionClass` → `DetectionResult` | `1 : 0..N` | `class_id` NOT NULL · `NO ACTION` | 클래스는 지우지 않고 `is_enabled`로 끈다 |
| `Device` · `User` → `HandoverNote` | `1 : 0..N` | `written_by` NOT NULL · `NO ACTION`, `confirmed_by` `SET NULL`, `UNIQUE(date, shift, device)` | 날짜·교대·라인당 메모 1건 |

- 삭제 규칙은 DB FK에 건다 (`migrations/0003_spec_columns_defaults_on_delete.py`): `CASCADE` 3 · `SET NULL` 7 · `NO ACTION`(= PROTECT) 6.

---

## 4. 물리 ERD

![물리적 ERD](images/step06_physical_erd.svg)

- `AIModel`의 `(model_key, version)`은 복합 고유키(Composite UK)이다.
- `MartSnapshot`은 Data Mart 집계 실행 이력을 관리하며 운영 테이블과 직접 FK로 연결하지 않는다.
- 상세 컬럼·자료형·CHECK 제약·인덱스는 [03_테이블명세서.md](03_테이블명세서.md)에 정의한다.

---

## 5. Lakehouse 데이터 구조 (3-1회차 설계)

```mermaid
flowchart TD
    DB["운영 DB (SQLite / PostgreSQL)<br/>InspectionJob / InferenceEvent / DetectionResult / DetectionClass"] -->|"extract_bronze()"| B["Bronze · 원본 추출본<br/>bronze_events / jobs / detections / classes.jsonl"]
    B -->|"build_silver() · KST 날짜·교대 파생, 정제"| S["Silver · 분석용 정제<br/>silver_events / jobs / detections.parquet"]
    S -->|"build_gold() · 교대·유형·장치·모델 집계"| G["Gold / Data Mart<br/>mart_shift / mart_defect_type / mart_device / mart_model.parquet"]
    G -->|"validate() 건수 일치 확인"| M["MartSnapshot (운영 DB)<br/>generated_at · source_count · output_dir · summary"]
    M --> C["DRF API D-02~08 → Chart.js<br/>관리자 대시보드 (SCR-06)"]
```

- 저장 위치: `drf/lakehouse/<KST 실행 시각>/` (Git 제외). 코드: `drf/kimchi/lakehouse.py` `refresh_marts()`.
- 교대 인수인계 보고서(`H-01`)는 Mart가 아니라 운영 DB를 직접 집계한다 (`services.py` `build_handover_report()`).

---

## 6. Data Mart 구조

| Mart 파일명 | 저장 단위 (Grain) | 주요 활용 화면 |
| --- | --- | --- |
| `mart_shift.parquet` | 날짜(KST) + 교대(`shift`) + 검사 종류(`task`) | 대시보드 KPI 카드(`D-03`) · 교대 차트(`D-04`) |
| `mart_defect_type.parquet` | 날짜(KST) + 교대(`shift`) + 이물 클래스(`class_id`) | 대시보드 이물 유형 차트(`D-05`) |
| `mart_device.parquet` | 날짜(KST) + 교대(`shift`) + 장치(`device_id`) | 대시보드 장치별 검사·판정보류 차트 |
| `mart_model.parquet` | 날짜(KST) + 모델(`model_key`) + 버전(`model_version`) | 대시보드 모델별 추론 수·평균 응답시간 차트 |
| `MartSnapshot` (DB 테이블) | 집계 실행 1회당 1줄 | 마지막 집계 시각 및 요약 JSON 캐시 |
