# 06. ERD (개념적 · 논리적 DB 설계)

> **프로젝트명:** 배추 이물검출 AI 서빙 및 품질 분석 시스템  
> **문서 버전:** DB 설계 기준선 v1.0 (v0.6 반영 확정)  
> **작성일:** 2026-12-03

---

## 1. STEP 04 — 개념적 DB 설계

### 1-1. 엔티티(Entity) 도출 (8개 운영 테이블 + 분석 Mart)

| 요구사항 (01 문서 기준) | 도출된 엔티티 | 저장 단위 (Grain) |
| --- | --- | --- |
| 회원가입 신청·승인·로그인·로그아웃 (FR-01~03, 08) | `User` | 사용자 1명당 1줄 |
| 장치 등록·라인 관리·접속 모니터링 (FR-09~10) | `Device` | 검사 장치 1대당 1줄 |
| AI 모델 버전 관리 (FR-11) | `AIModel` | 모델 버전 1개당 1줄 |
| 이물 클래스(0~6) 기준 관리 (3NF 정규화) | `DetectionClass` | 검출 클래스 1개당 1줄 |
| AI 이물 검사 요청 및 실패 추적 (FR-04, 17) | `InspectionJob` | 검사 요청 1회당 1줄 |
| 최종 검사 결과 및 판정 기록 (FR-05~06) | `InferenceEvent` | 촬영 이미지 1장 검사 결과당 1줄 |
| 개별 검출 객체(BBox·신뢰도) 기록 (FR-05, 14) | `DetectionResult` | 저장 기준(`>=0.25`) 통과 객체 1개당 1줄 |
| Data Mart 집계 실행 이력 관리 (FR-12) | `MartSnapshot` | 집계 실행 1회당 1줄 |

### 1-2. 개념 ERD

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
- **점선:** 분석용(OLAP) Data Mart 집계 및 이력 저장 흐름

---

## 2. STEP 05 — 논리적 DB 설계 (운영 DB 논리 ERD)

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
        string api_key_hash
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

- `AI_MODEL`의 `(model_key, version)`은 **복합 고유키(Composite UK)**입니다.
- `MART_SNAPSHOT`은 Data Mart 집계 실행 이력을 관리하며, 운영 테이블(`INFERENCE_EVENT`)과 직접 FK로 연결하지 않습니다.

---

## 3. 테이블 관계(Cardinality) 설정 기준

| 관계 | 유형 | NULL 허용 여부 | 설계 이유 |
| --- | --- | --- | --- |
| `User` → `InspectionJob` | `0..1 : 0..N` | `user_id` NULL 허용 | 작업자가 여러 번 검사를 요청할 수 있으며, 모의 컨베이어 자동 스케줄러 실행 시에는 작업자 없이 Job이 생성됨 |
| `Device` → `InspectionJob` | `1 : 0..N` | `device_id` **NOT NULL** | 작업이 `FAILED`되어 `InferenceEvent`가 생기지 않아도 어느 장치에서 실패했는지 로그·인수인계에 표시해야 함 |
| `InspectionJob` ↔ `InferenceEvent` | `0..1 : 0..1` | `job_id` NULL 허용 (UK) | Job이 `FAILED`이면 Event가 0건이고, Jetson 등 Edge 직접 전송은 Job 없이 Event만 저장 가능 |
| `Device` → `InferenceEvent` | `1 : 0..N` | `device_id` **NOT NULL** | Job 경유 건은 `Job.device_id`를 그대로 복사하고, Edge 직접 전송 건은 `api_key_hash`로 장치를 항상 식별 |
| `AIModel` → `InferenceEvent` | `0..1 : 0..N` | `ai_model_id` NULL 허용 | 한 모델 버전으로 여러 추론을 수행하며, 초기 미등록 모델 fallback 시 NULL 허용 |
| `InferenceEvent` → `DetectionResult` | `1 : 0..N` | `inference_event_id` **NOT NULL** | 정상(OK) 이미지에는 검출 0건, 불량(NG) 이미지에는 이물 여러 개(N건)가 검출될 수 있음 (제품 수 vs 이물 수 분리) |
| `DetectionClass` → `DetectionResult` | `1 : 0..N` | `class_id` **NOT NULL** | `class_name`과 `is_defect` 중복 저장을 제거(3NF 정규화)하고 허용된 클래스(`0~6`)만 참조하도록 강제 |
