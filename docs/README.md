# 배추 이물검출 AI 서빙 — 설계 및 산출물 문서 (`docs/`)

> **프로젝트명:** 배추 이물검출 AI 서빙 및 품질 분석 시스템 (3조 김치워리어)  
> **기준:** 6회차 최종 산출물 통합 기준 (7개 핵심 문서 + `images/`)  
> **팀 피그마:** https://www.figma.com/design/l6y6xXDBbAqLZx05B7PQYF

## 최종 산출물 목록 (`01` ~ `07`)

| 번호 | 문서명 | 핵심 내용 | 회차 반영 |
| :---: | --- | --- | --- |
| 01 | [01_기능정의서.md](01_기능정의서.md) | 서비스 목적, 사용자별 기능(`F-001~005`, `FR-01~16`), 판정 기준, 관리자 통계, JWT 인증 기능 | 3·4·5회차 |
| 02 | [02_ERD.md](02_ERD.md) | 엔티티 목록, 개념·논리·물리 ERD, Lakehouse·Data Mart 구조 | 3·3-1회차 |
| 03 | [03_테이블명세서.md](03_테이블명세서.md) | 데이터 기준·정의, 운영 DB 테이블 명세, KPI(01~12), Lakehouse·Mart·매핑, 사용자 정보 | 3·3-1·5회차 |
| 04 | [04_API명세서.md](04_API명세서.md) | 전체 API 목록(26개+내부 AI), 업무·통계·인증(JWT) API 상세, 접근 권한 | 4·5회차 |
| 05 | [05_화면설계서.md](05_화면설계서.md) | `SCR-01~08` 화면 기본 정보, 흐름도, HTML 요소·ID 명세, 버튼 동작, 상태별 처리 | 3·5·6회차 |
| 06 | [06_실행검증및연결도.md](06_실행검증및연결도.md) | 샘플 데이터 검증 시나리오, 회차별 실행 검증표, `F-001~005` 기능구현 파이프라인 | 3·4·5·6회차 |
| 07 | [07_공통개발규약.md](07_공통개발규약.md) | 개발 기본·기존 코드 보호·JWT 인증·HTML/CSS/JS·실행 검증·리팩토링 규약 | 5·6회차 |

## 이미지 자산 (`docs/images/`)

- [images/step04_conceptual_erd.svg](images/step04_conceptual_erd.svg) — 개념적 ERD
- [images/step06_physical_erd.svg](images/step06_physical_erd.svg) — 물리적 ERD
- [images/screen_flow_sketch.svg](images/screen_flow_sketch.svg) — 전체 화면 연결 스케치 (`SCR-01` ~ `SCR-08`)

> ※ 별도 설계변경이력 문서(`11_설계변경이력.md`)는 6회차 기준에 따라 Git Commit 이력으로 통합 관리합니다.
