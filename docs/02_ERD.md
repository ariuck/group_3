# 02. ERD (데이터 구조 및 관계 설계)

> **프로젝트명:** 배추 이물검출 AI 서빙 및 품질 분석 시스템 (3조 김치워리어)  
> **문서 버전:** v1.1 (6회차 최종 산출물 통합 기준)  
> **최종 수정일:** 2026-12-07

---

## 1. 엔티티 목록

| 구분 | 엔티티 (테이블) | 저장 단위 (Grain) | 주요 역할 |
| --- | --- | --- | --- |
| 운영 DB | `User` | 사용자 1명당 1줄 | 작업자·관리자 계정, 가입 승인 상태(`PENDING`/`APPROVED`/`REJECTED`) |
| 운영 DB | `Device` | 검사 장치 1대당 1줄 | 라인별 카메라·컨베이어 장치 정보 및 운전·사용 상태 |
| 운영 DB | `AIModel` | AI 모델 버전 1개당 1줄 | YOLO 모델 키·버전 및 활성 버전 관리 |
| 운영 DB | `DetectionClass` | 검출 클래스(`0~6`) 1개당 1줄 | 3NF 정규화 클래스 마스터 (`is_defect`, `is_enabled`) |
| 운영 DB | `InspectionJob` | 검사 요청 1회당 1줄 | 작업 처리 상태(`PENDING`/`SUCCESS`/`FAILED`), 처리시간, 장치 추적 |
| 운영 DB | `InferenceEvent` | 최종 검사 결과 1건당 1줄 | 촬영 이미지 1장의 AI 판정(`OK`/`NG`/`UNKNOWN`), 사유, 품질 지표 |
| 운영 DB | `DetectionResult` | 저장 기준(`>=0.25`) 검출 객체 1개당 1줄 | 개별 검출 클래스, 신뢰도, 정규화 BBox 좌표 |
| 운영 DB | `MartSnapshot` | Data Mart 집계 실행 1회당 1줄 | 집계 시각, 원본 건수, 출력 경로, 요약 JSON |
| 확장(v1.1) | `UserLine` / `DecisionRule` / `HandoverNote` | 담당라인 / 판정기준 / 교대메모 | v1.1 작업자 담당 라인, 임계값 버전, 인수인계 메모 관리 |
| 분석 Mart | `mart_shift`, `mart_defect_type`, `mart_device`, `mart_model` | 날짜(KST) + 교대/유형/장치/모델별 1줄 | 대시보드·인수인계 보고서용 집계 Parquet/JSON |

---

## 2. 개념 ERD

![개념적 ERD](images/step04_conceptual_erd.svg)

```mermaid
flowchart TD
    U["User · 사용자"] --- J["InspectionJob · 검사 요청"]
    D["Device · 검사 장치"] --- J
    J --- E["InferenceEvent · 최종 검사 결과"]
    D --- E
    A["AIModel · AI 모델 버전"] --- E
    E --- R["DetectionResult · 검출 객체 상세"]
    C["DetectionClass · 검출 클래스 마스터"] --- R
    E -. 교대·유형별 집계 .-> M["Data Mart<br/>(mart_shift / defect_type / device / model)"]
    J -. 실패율·응답시간 집계 .-> M
    M -. 실행 이력 .-> S["MartSnapshot · 집계 이력"]
```

- **실선:** 운영 DB(OLTP) 테이블 간 업무 관계 (PK/FK 연결)
- **점선:** 분석용(OLAP) Lakehouse · Data Mart 집계 및 이력 저장 흐름

---

## 3. 논리 ERD

```mermaid
erDiagram
    USER o|--o{ INSPECTION_JOB : "requests (user_id NULL 허용)"
    DEVICE ||--o{ INSPECTION_JOB : "executes (device_id NOT NULL)"
    INSPECTION_JOB o|--o| INFERENCE_EVENT : "produces (0..1 : 0..1)"
    DEVICE ||--o{ INFERENCE_EVENT : "generates (device_id NOT NULL)"
    AI_MODEL o|--o{ INFERENCE_EVENT : "predicts (ai_model_id NULL 허용)"
    INFERENCE_EVENT ||--o{ DETECTION_RESULT : "contains (1 : 0..N)"
    DETECTION_CLASS ||--o{ DETECTION_RESULT : "classifies (1 : 0..N)"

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
        datetime last_seen_at
    }
    AI_MODEL {
        bigint id PK
        string model_key UK
        string name
        string version UK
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
        uuid request_id
        json durations_ms
        string error_message
        datetime created_at
    }
    INFERENCE_EVENT {
        bigint id PK
        string event_id UK
        uuid job_id FK,UK
        bigint device_id FK
        bigint ai_model_id FK
        string task
        string source_mode
        string input_ref
        string predicted_label
        string expected_label
        float confidence
        string decision
        string rule_version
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
    MART_SNAPSHOT {
        bigint id PK
        datetime generated_at
        int source_count
        string output_dir
        json summary
    }
```

### 테이블 관계 (Cardinality) 설정 기준

| 관계 | 유형 | NULL 허용 | 설계 이유 |
| --- | --- | --- | --- |
| `User` → `InspectionJob` | `0..1 : 0..N` | `user_id` NULL 허용 | 모의 컨베이어 자동 스케줄러 실행 시 작업자 없이 Job 생성 가능 |
| `Device` → `InspectionJob` | `1 : 0..N` | `device_id` **NOT NULL** | `FAILED` 작업으로 Event가 없어도 실패 발생 장치를 로그·인수인계에 추적 |
| `InspectionJob` ↔ `InferenceEvent` | `0..1 : 0..1` | `job_id` NULL 허용 (UK) | Job `FAILED` 시 Event 0건, Edge 직접 전송 시 Job 없이 Event 저장 가능 |
| `Device` → `InferenceEvent` | `1 : 0..N` | `device_id` **NOT NULL** | Job 경유 건은 `Job.device_id` 복사, Edge 전송 건은 장치 식별 |
| `AIModel` → `InferenceEvent` | `0..1 : 0..N` | `ai_model_id` NULL 허용 | 초기 미등록 모델 fallback 시 NULL 허용 |
| `InferenceEvent` → `DetectionResult` | `1 : 0..N` | `inference_event_id` **NOT NULL** | 정상(OK) 0건, 불량(NG) N건 (제품 수 vs 이물 수 분리) |
| `DetectionClass` → `DetectionResult` | `1 : 0..N` | `class_id` **NOT NULL** | 3NF 정규화(중복 제거) 및 허용 클래스(`0~6`) 강제 |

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
    DB["PostgreSQL · 운영 DB (OLTP)<br/>InspectionJob / InferenceEvent / DetectionResult"] -->|ORM 데이터 추출| B["Bronze · 원본 추출본<br/>bronze_events.jsonl / bronze_jobs.jsonl"]
    B -->|KST 교대 파생·자료형 정제| S["Silver · 분석용 정제<br/>silver_events.parquet / silver_detections.parquet"]
    S -->|교대·유형·장치·모델 집계| G["Gold / Data Mart<br/>mart_shift / mart_defect_type / mart_device / mart_model"]
    G --> M["MartSnapshot (PostgreSQL)<br/>generated_at · source_count · output_dir · summary"]
    M --> C["DRF API → Chart.js<br/>관리자 대시보드 & 교대 인수인계"]
```

---

## 6. Data Mart 구조

| Mart 파일명 | 저장 단위 (Grain) | 주요 활용 화면 |
| --- | --- | --- |
| `mart_shift.parquet` | 날짜(KST) + 교대(`shift`) + 검사 종류(`task`) | 대시보드 교대 차트 · 인수인계 요약 카드 |
| `mart_defect_type.parquet` | 날짜(KST) + 교대(`shift`) + 이물 클래스(`class_id`) | 대시보드 이물 차트 · 인수인계 이물 TOP 3 |
| `mart_device.parquet` | 날짜(KST) + 교대(`shift`) + 장치(`device_id`) | 대시보드 장치별 검사·판정보류 차트 |
| `mart_model.parquet` | 날짜(KST) + 모델(`model_key`) + 버전(`model_version`) | 대시보드 모델별 추론 수·평균 응답시간 차트 |
| `MartSnapshot` (DB 테이블) | 집계 실행 1회당 1줄 | 마지막 집계 시각 및 요약 JSON 캐시 |
