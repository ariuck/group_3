# 설계 · 명세 문서 (`docs/`)

> 배추 이물검출 AI 서빙 및 품질 분석 시스템 (3조 김치워리어) · [팀 피그마](https://www.figma.com/design/l6y6xXDBbAqLZx05B7PQYF)

## 문서 목록

| 번호 | 문서 | 내용 |
| :---: | --- | --- |
| 00 | [전체연결가이드](00_전체연결가이드.md) | **처음 볼 문서.** ID 연결표(요구사항 `FR-01~16` → 화면 → API → 뷰 → 테이블)와 기능(`F-001~005`)별 코드 흐름 · 코드 줄 링크 |
| 01 | [기능정의서](01_기능정의서.md) | 서비스 목적, 기능 · 요구사항(`F-001~005`, `FR-01~16`), 판정 기준, 인증 |
| 02 | [ERD](02_ERD.md) | 엔티티, 개념 · 논리 · 물리 ERD, Lakehouse · Data Mart 구조 |
| 03 | [테이블명세서](03_테이블명세서.md) | 테이블 11개 명세, KPI(01~12), Lakehouse · Mart, 미사용 컬럼 |
| 04 | [API명세서](04_API명세서.md) | 업무 API 29개(Django 27 + FastAPI 2), 관측용 metrics 경로는 별도 |
| 05 | [화면설계서](05_화면설계서.md) | 화면(`SCR-01~08`) 흐름, HTML ID, 버튼 동작, 상태별 문구 |
| 06 | [실행검증및연결도](06_실행검증및연결도.md) | 실행 검증 기록, 코드 리뷰 결과(`R-1~12`), 파이프라인 연결도(`P-01~20`) |
| 07 | [공통개발규약](07_공통개발규약.md) | 개발 · 인증 · 화면 · 검증 규칙, **표준 용어** (12장), 모니터링 · 실험 기록 (13장) |
| 08 | [AI모델개발계획및설계서](08_AI모델개발계획및설계서.md) | AI 개발 목표 · 데이터셋(`kimchi_v5` · `kimchi_v10`) · 분할 · 기준선 · 실험계획표 |
| 09 | [AI실험및성능개선보고서](09_AI실험및성능개선보고서.md) | 실험 이력 · Baseline(`0.470`) → `exp050`(Val `0.749`) → `ens_v10_2` · 오탐 · 미탐 · 재현 정보 |
| 10 | [시스템모니터링및최적화보고서](10_시스템모니터링및최적화보고서.md) | 로그 · Prometheus/Grafana 계측(M01~M06) · 병목 분석 · 최적화 전후 비교 |
| 11 | [EdgeAI및장비연동보고서](11_EdgeAI및장비연동보고서.md) | Jetson · Raspberry Pi · 컨베이어 연동 아키텍처 및 통합 검증 계획 (`⏳ 실물 예정`) |
| 12 | [서비스배포및운영보고서](12_서비스배포및운영보고서.md) | Docker Compose 7개 컨테이너 구성 · CI · E2E 실기동 검증 · 확장 · 장애 복구 · Kubernetes 배포와 자동 복구 · 확장 실험 · 운영 시나리오 K1~K8 · GPU 추론 (EC2 는 예정) |
| 13 | [스마트팩토리확장계획서](13_스마트팩토리확장계획서.md) | 작업자 동작인식(Pose) 연동 · 이상 동작 시 컨베이어 자동 정지 · MQTT 연결 규격 · 데이터 · 단계별 계획 (`계획`) |
| 14 | [스마트팩토리운영시나리오](14_스마트팩토리운영시나리오.md) | 13번 계획 기준 하루 운영 흐름 8개 장면(손 침입 자동 정지 · 재가동 승인 · 품질 정지 · 장애 정지 · 비상정지 · 교대 KPI) · 5분 시연 대본 · 검증 시나리오 S1~S7 연결 (`계획`) |
| 15 | [이물검출성능정리](15_이물검출성능정리.md) | 이물 5종 Test `87.3%` · 갈변 `5.6%`(전체 `73.7%`) · 모델 선택 근거 · 작은 나뭇가지 개선 실험 · 한계 |
| 16 | [복합장애시나리오_자동확장비교](16_복합장애시나리오_자동확장비교.md) | 요청 증가 · 지연 · `500` 오류 · 서버 삭제를 동시에 넣고 자동 확장(HPA)을 끈 것과 켠 것 비교 · `AI_TIMEOUT` 유실 1건 |

- [api_collection/](api_collection/README.md) — Insomnia · Postman 공용 API 컬렉션 (업무 API 28개 · 로그인 토큰 자동 연결 · AI 추론 증빙 캡처 · curl 기록)
- 용어는 [07 12장](07_공통개발규약.md#12-용어--표-작성-규칙) 표준 용어를 따른다.
- 문서 변경 이력은 Git 커밋으로 관리한다.
- **한 사실은 한 문서에만** 둔다. 같은 표를 여러 문서에 복사하지 않고 그 장으로 링크한다.

## 팀 명세서 시트 ↔ 문서

팀 구글 시트 "3조"(팀 내부 공유)는 아래 문서를 표 형식으로 옮긴 공유용 명세서다. 내용이 다르면 문서가 기준이다.

| 시트 탭 | 기준 문서 |
| --- | --- |
| API명세서 | [04](04_API명세서.md) 1장 · 7장 |
| 기능정의서 | [01](01_기능정의서.md) 2장 · 3장 |
| DB설계서 | [02](02_ERD.md) · [03](03_테이블명세서.md) |
| 화면설계서 | [05](05_화면설계서.md) |
| 실행검증및연결도 | [06](06_실행검증및연결도.md) |
| 전체 연결 (코드 단계 · 줄 번호) | [00](00_전체연결가이드.md) 3장 (`update_doc_links.py` 로 줄 번호 자동 갱신) |
| 파이프라인 연결도 | [06](06_실행검증및연결도.md) 3장 |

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

실행 방법은 [README](../README.md) 7장, API 전체는 [04](04_API명세서.md) 를 본다.
