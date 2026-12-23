# 설계 · 명세 문서 (`docs/`)

> 배추 이물검출 AI 서빙 및 품질 분석 시스템 (3조 김치워리어) · [팀 피그마](https://www.figma.com/design/l6y6xXDBbAqLZx05B7PQYF)

## 문서 목록

처음이면 [전체연결가이드](reference/전체연결가이드.md)부터 본다.

### Ⅰ. 소프트웨어 설계 및 개발

| 번호 | 문서 | 내용 |
| :---: | --- | --- |
| 01 | [기능정의서](01_기능정의서.md) | 서비스 목적, 기능 · 요구사항(`F-001~005`, `FR-01~16`), 판정 기준, 인증 |
| 02 | [DB설계서](02_DB설계서.md) | 엔티티, 개념 · 논리 · 물리 ERD, 테이블 11개 명세, Lakehouse · Data Mart, KPI(01~12), 데이터 매핑, 미사용 컬럼 |
| 03 | [API명세서](03_API명세서.md) | 업무 API 29개(Django 27 + FastAPI 2), 관측용 metrics 경로는 별도 |
| 04 | [화면설계서](04_화면설계서.md) | 화면(`SCR-01~08`) 흐름, HTML ID, 버튼 동작, 상태별 문구 |
| 05 | [실행검증및연결도](05_실행검증및연결도.md) | 실행 검증 기록, 코드 리뷰 결과(`R-1~12`), 파이프라인 연결도(`P-01~20`) |

### Ⅱ. AI 모델 개발

| 번호 | 문서 | 내용 |
| :---: | --- | --- |
| 06 | [AI모델개발계획및설계서](06_AI모델개발계획및설계서.md) | AI 개발 목표 · `kimchi_v5` 데이터셋(900장) · 분할 · 기준선 · 실험계획 |
| 07 | [AI실험및성능개선보고서](07_AI실험및성능개선보고서.md) | 61회 실험 이력 · Baseline(`0.470`) → Final `exp050`(Val `0.749` · Test `0.639`) · 갈변 한계 분석 |

### Ⅲ. 모니터링 · 장비 연동 · 배포

| 번호 | 문서 | 내용 |
| :---: | --- | --- |
| 08 | [시스템모니터링및최적화보고서](08_시스템모니터링및최적화보고서.md) | 로그 · Prometheus/Grafana 계측(M01~M06) · 병목 분석 · 최적화 전후 비교 |
| 09 | [EdgeAI및장비연동보고서](09_EdgeAI및장비연동보고서.md) | Jetson · Raspberry Pi · 컨베이어 연동 아키텍처 및 통합 검증 계획 (`⏳ 실물 예정`) |
| 10 | [서비스배포및운영보고서](10_서비스배포및운영보고서.md) | Docker Compose 7개 컨테이너 구성 · 볼륨/보안 설계 · E2E 실기동 검증 · Kubernetes 배포와 자동 복구 · 확장 실험 · 운영 시나리오 K1~K7 · GPU 추론 |

### 참고 문서 (`reference/`)

| 문서 | 내용 |
| --- | --- |
| [전체연결가이드](reference/전체연결가이드.md) | **처음 볼 문서.** ID 연결표(요구사항 `FR-01~16` → 화면 → API → 뷰 → 테이블)와 기능(`F-001~005`)별 코드 흐름 · 코드 줄 링크 |
| [공통개발규약](reference/공통개발규약.md) | 개발 · 인증 · 화면 · 검증 규칙, **표준 용어** (12장), 모니터링 · 실험 기록 (13장) |
| [스마트팩토리확장계획서](reference/스마트팩토리확장계획서.md) | 작업자 동작인식(Pose) 연동 · 이상 동작 시 컨베이어 자동 정지 · MQTT 연결 규격 · 데이터 · 단계별 계획 (`계획`) |
| [스마트팩토리운영시나리오](reference/스마트팩토리운영시나리오.md) | 확장계획서 기준 하루 운영 흐름 8개 장면(손 침입 자동 정지 · 재가동 승인 · 품질 정지 · 장애 정지 · 비상정지 · 교대 KPI) · 5분 시연 대본 · 검증 시나리오 S1~S7 연결 (`계획`) |
| [이물검출성능정리](reference/이물검출성능정리.md) | 이물 5종 Test `87.3%` · 갈변 `5.6%`(전체 `73.7%`) · 모델 선택 근거 · 작은 나뭇가지 개선 실험 · 한계 |

### 이전 번호 → 새 위치 (2026-12-23 변경)

| 이전 | 지금 |
| --- | --- |
| `00_전체연결가이드.md` | `reference/전체연결가이드.md` |
| `02_ERD.md` | `02_DB설계서.md` |
| `03_테이블명세서.md` | `02_DB설계서.md` |
| `04_API명세서.md` | `03_API명세서.md` |
| `05_화면설계서.md` | `04_화면설계서.md` |
| `06_실행검증및연결도.md` | `05_실행검증및연결도.md` |
| `07_공통개발규약.md` | `reference/공통개발규약.md` |
| `08_AI모델개발계획및설계서.md` | `06_AI모델개발계획및설계서.md` |
| `09_AI실험및성능개선보고서.md` | `07_AI실험및성능개선보고서.md` |
| `10_시스템모니터링및최적화보고서.md` | `08_시스템모니터링및최적화보고서.md` |
| `11_EdgeAI및장비연동보고서.md` | `09_EdgeAI및장비연동보고서.md` |
| `12_서비스배포및운영보고서.md` | `10_서비스배포및운영보고서.md` |
| `13_스마트팩토리확장계획서.md` | `reference/스마트팩토리확장계획서.md` |
| `14_스마트팩토리운영시나리오.md` | `reference/스마트팩토리운영시나리오.md` |
| `15_이물검출성능정리.md` | `reference/이물검출성능정리.md` |

- [api_collection/](api_collection/README.md) — Insomnia · Postman 공용 API 컬렉션 (업무 API 28개 · 로그인 토큰 자동 연결 · AI 추론 증빙 캡처 · curl 기록)
- 용어는 [공통개발규약 12장](reference/공통개발규약.md#12-용어--표-작성-규칙) 표준 용어를 따른다.
- 문서 변경 이력은 Git 커밋으로 관리한다.
- **한 사실은 한 문서에만** 둔다. 같은 표를 여러 문서에 복사하지 않고 그 장으로 링크한다.

## 팀 명세서 시트 ↔ 문서

팀 구글 시트 "3조"(팀 내부 공유)는 아래 문서를 표 형식으로 옮긴 공유용 명세서다. 내용이 다르면 문서가 기준이다.

| 시트 탭 | 기준 문서 |
| --- | --- |
| API명세서 | [03](03_API명세서.md) 1장 · 7장 |
| 기능정의서 | [01](01_기능정의서.md) 2장 · 3장 |
| DB설계서 | [02](02_DB설계서.md) |
| 화면설계서 | [04](04_화면설계서.md) |
| 실행검증및연결도 | [05](05_실행검증및연결도.md) |
| 전체 연결 (코드 단계 · 줄 번호) | [전체연결가이드](reference/전체연결가이드.md) 3장 (`update_doc_links.py` 로 줄 번호 자동 갱신) |
| 파이프라인 연결도 | [05](05_실행검증및연결도.md) 3장 |

`작업일지` · `실험일지` · `사진 단위 판정` 탭은 팀 작업 · 실험 기록이라 대응 문서가 없다.

## 이미지 (`images/`)

| 파일 | 내용 |
| --- | --- |
| [step04_conceptual_erd.svg](images/step04_conceptual_erd.svg) | 개념 ERD |
| [step05_logical_erd_v11.svg](images/step05_logical_erd_v11.svg) | 논리 ERD v1.1 |
| [step06_physical_erd.svg](images/step06_physical_erd.svg) | 물리 ERD v1.1 |
| [step06_physical_erd_v11.svg](images/step06_physical_erd_v11.svg) | 물리 ERD v1.1 (제약 · 인덱스) |
| [step06_1_table_spec.svg](images/step06_1_table_spec.svg) | 테이블 명세 v1.1 |
| [screen_flow_sketch.svg](images/screen_flow_sketch.svg) | 화면 연결 (`SCR-01~08`) |

## 핵심 기준 (DB 설계 v1.1)

- **테이블 11개** (`drf/kimchi`, 이름은 `Meta.db_table`)
  - 사용자: `accounts_user`
  - 기준 정보: `inspections_device` · `userline` · `aimodel` · `decisionrule` · `detectionclass`
  - 검사 기록: `inspections_inspectionjob` · `inferenceevent` · `detectionresult`
  - 운영: `inspections_handovernote` · `martsnapshot`
- **검사 작업 · 검사 결과**: Job : Event = 1 : 0..1. 작업 실패(`FAILED`)와 불량(`NG`)은 다르다.
- **판정**: 저장 `confidence ≥ 0.25`, `NG` 기준 `≥ 0.50`(활성 판정 기준 `v1.0`), 그 사이는 판정보류(`UNKNOWN`)
- **확정 이물**: `is_defect AND is_enabled AND confidence ≥ ng_threshold` → Class 0~3, 5, 6 (4 고무장갑은 사용 안 함 → 검출되면 판정보류)
- **KPI**: KPI-01~06 은 AI 판정(`decision`) 기준. 관리자 정정은 KPI-11, NG 조치는 KPI-12, 실패율은 종료된 Job(`SUCCESS + FAILED`) 기준. 시험용 장치 `TEST-CAM*` 는 집계에서 뺀다.
- **Lakehouse**: Bronze(`jsonl`, 운영 DB 원본) → Silver(`parquet`, KST 날짜 · 교대) → Gold(`mart_shift` · `mart_defect_type` · `mart_device` · `mart_model`). 건수 검증을 통과하면 `MartSnapshot` 1행
- **교대(KST)**: 주간 `DAY` 08~16, 야간 `NIGHT` 16~24, 교대 외 `OFF_SHIFT` 00~08 — Event 는 `captured_at`, Job 은 `created_at` 기준
- **인증**: API · 화면은 JWT(Access 30분 · Refresh 12시간, 로그아웃 시 Refresh 폐기). 관리 화면(`/admin/`)만 세션
- **권한**: 작업자(담당 라인만) / 관리자(`is_staff`, 전체 라인 + 판정 검토 · 대시보드 · 관리 화면)

실행 방법은 [README](../README.md) 7장, API 전체는 [03](03_API명세서.md) 를 본다.
