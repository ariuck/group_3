# 조각김치(배추) 이물검출 AI 서빙 및 품질 분석 시스템

> **AI Campus · 3조 김치워리어**  
> 팀 피그마: [3조 김치워리어 (v1.1)](https://www.figma.com/design/l6y6xXDBbAqLZx05B7PQYF) · 교과 7·8 보존 태그: [`subject7-8-final`](https://github.com/ariuck/group_3/tree/subject7-8-final)

---

## 1. 프로젝트 소개 및 개발 목적

제조 라인에서 촬영된 배추(조각김치) 이미지의 이물을 YOLO 객체검출 AI 모델로 탐지하고, Django + DRF 백엔드가 업무 판정 규칙(`OK` / `NG` / `UNKNOWN`)을 적용해 운영 DB에 저장하며, Lakehouse(`Bronze → Silver → Gold Data Mart`) 집계를 통해 **교대별(주간·야간·교대 외) 품질 대시보드·인수인계 보고서·판정 검토**를 제공하는 End-to-End AI 서빙 웹 시스템입니다.

---

## 2. 주요 기능

- **회원가입 · 로그인 · 권한 관리 (`F-001`, `F-002`)**: 가입 신청 시 승인 대기(`PENDING`) 저장, 관리자 승인 후 Django 세션+CSRF 로그인, 작업자/관리자 접근 제어
- **배추 이물 검사 및 NG 조치 (`F-003`)**: 담당 라인 시작·정지, 단건 검사 실행, BBox 시각화, NG 판정 건 `[제거]`/`[재투입]` 조치 기록
- **검사 이력 · 교대 인수인계 (`F-004`)**: 날짜·교대·라인·판정 필터 조회, 상세 BBox·판정 근거 확인, 교대별 인수인계 보고서·메모 작성 및 관리자 확인
- **관리자 통계 · 판정 검토 · 관리 (`F-005`)**: Data Mart 갱신, KPI 카드 및 4종 차트(Chart.js), 판정보류(`UNKNOWN`) 최종 확정 및 실패(`FAILED`) 작업 재시도, Django Admin 마스터 관리

---

## 3. 사용 기술 및 개발 환경

| 영역 | 기술 스택 |
| --- | --- |
| AI 모델 (교과 7·8) | Python, Ultralytics YOLO11 (`yolo11s_cabbage`), OpenCV |
| AI 서빙 (7회차) | FastAPI 0.150, Uvicorn 0.54, Ultralytics 8.4.175, PyTorch 2.14.1, OpenCV 5.0 |
| 백엔드 / API | Python 3.14, Django 6.1, Django REST Framework 3.18 (세션 + CSRF) |
| 데이터 / 분석 | SQLite3 / PostgreSQL, Pandas 3.1, PyArrow 22 (Parquet Lakehouse · Data Mart) |
| 프론트엔드 | Django Templates, HTML5, CSS3, Vanilla JS (`fetch`), Chart.js |

---

## 4. 시스템 아키텍처

```mermaid
flowchart LR
    UI["웹 화면 (SCR-01 ~ SCR-08)<br/>Django Templates · HTML · JS"] <-->|"REST API (/api/v1/)<br/>Session + CSRF"| DRF["Django + DRF (drf/kimchi)<br/>인증 · 판정 규칙 · ORM · Admin"]
    DRF <-->|"OLTP 저장·조회"| DB[("SQLite / PostgreSQL")]
    DRF -->|"내부 HTTP POST /predict (:8001)"| AI["FastAPI AI 서빙 (ai-server/main.py)<br/>YOLO best.pt · OpenCV 품질 지표"]
    DB -->|"Bronze → Silver → Gold"| LH["Lakehouse · Data Mart<br/>(Parquet / JSON)"]
    LH -->|"D-01 ~ D-08"| UI
```

---

## 5. 프로젝트 디렉토리 구조

```text
group_3/
├── README.md
├── docs/                                # 6회차 최종 산출물 (7개 핵심 문서 + images)
│   ├── 01_기능정의서.md
│   ├── 02_ERD.md
│   ├── 03_테이블명세서.md
│   ├── 04_API명세서.md
│   ├── 05_화면설계서.md
│   ├── 06_실행검증및연결도.md
│   ├── 07_공통개발규약.md
│   ├── README.md
│   └── images/                          # ERD · 화면 흐름도 SVG
├── drf/                                 # Django + DRF 웹·API·템플릿 프로젝트
│   ├── manage.py
│   ├── requirements.txt
│   ├── mysite/                          # settings.py, urls.py
│   ├── kimchi/                          # 운영 DB 11테이블 · API 26개 · Lakehouse · 화면
│   │   ├── models.py, serializers.py, services.py, lakehouse.py
│   │   ├── api_views.py, api_dashboard.py, api_urls.py, views.py
│   │   ├── templates/kimchi/            # base, login, signup, inspection, history_detail, handover, review, dashboard
│   │   └── static/kimchi/               # common.css, api.js, auth.js, inspection.js, history.js, handover.js, review.js
│   └── ai_gateway/                      # AI 서빙 연동 게이트웨이 앱
├── ai-server/                           # 7회차 FastAPI AI 추론 서버 (:8001)
│   ├── main.py                          # GET /health, POST /predict (YOLO11s exp050 · imgsz 2240 · conf 0.25 + OpenCV)
│   ├── models/best.pt                   # ai/subject8/models/final/final_best.pt 복사본 (Git 제외)
│   ├── requirements.txt
│   └── test_server.py
└── ai/                                  # 교과 7·8 라벨링 · YOLO 학습/평가 · 발표자료
    ├── subject7/
    └── subject8/
```

---

## 6. 실제 구현 화면 (`SCR-01` ~ `SCR-08`)

![전체 화면 연결 스케치](docs/images/screen_flow_sketch.svg)

| 화면 ID | 화면명 | URL | 권한 |
| :---: | --- | --- | --- |
| `SCR-01` | 회원가입 | `/signup/` | 공개 |
| `SCR-02` | 로그인 | `/login/` | 공개 |
| `SCR-03` | 메인 검사 | `/inspection/` | 작업자 · 관리자 |
| `SCR-04` | 검사 이력 · 상세 | `/history/`, `/inspection/<event_id>/` | 작업자 · 관리자 |
| `SCR-05` | 교대 인수인계 보고서 | `/handover/` | 작업자 · 관리자 |
| `SCR-06` | 관리자 대시보드 | `/dashboard/` | 관리자 전용 |
| `SCR-07` | 관리 화면 | `/admin/` | 관리자 전용 |
| `SCR-08` | 판정 검토 | `/review/` | 관리자 전용 |

---

## 7. 프로젝트 실행 방법 (터미널 2개: FastAPI `:8001` + Django `:8000`)

### ① AI 추론 서버 실행 (`ai-server/` — 포트 `8001`)
```bash
cd ai-server
python -m venv .venv
# Windows PowerShell: .\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
# 모델 파일은 ai-server/models/best.pt (없으면 ai/subject8/models/final/final_best.pt 자동 참조)
uvicorn main:app --host 127.0.0.1 --port 8001
# 상태 확인: http://127.0.0.1:8001/health  |  Swagger: http://127.0.0.1:8001/docs
```

### ② Django 운영 웹·API 서버 실행 (`drf/` — 포트 `8000`)
```bash
cd drf
python -m venv .venv
# Windows PowerShell: .\.venv\Scripts\Activate.ps1
pip install -r requirements.txt

python manage.py migrate          # 운영 DB 11개 테이블 + v1.1 기준 데이터 시드
python manage.py seed_demo        # (선택) 시연용 데모 데이터 적재
python manage.py refresh_marts    # (선택) Bronze → Silver → Gold Data Mart 생성
python manage.py test             # 전체 테스트 실행 (60 tests)
python manage.py runserver        # http://127.0.0.1:8000/login/
```

- PostgreSQL 사용 시 `drf/.env.example`을 참고해 `.env`에 `POSTGRES_DB` 등을 설정합니다. 설정이 없으면 기본 SQLite3로 동작합니다.
- 검사 화면(`/inspection/`)에서 **배추 이미지를 선택한 뒤** `단건 검사 실행`을 누르면 Django 가 이미지를 `drf/media/inspect/`에 저장하고 FastAPI 로 보내 판정합니다. 이미지 없이는 검사하지 않습니다. `media/`는 Git 에 올리지 않습니다.
- FastAPI 가 꺼져 있거나 10초 안에 응답하지 않으면 검사는 `FAILED`로 기록되고, 관리자가 판정 검토 화면에서 같은 이미지로 재시도할 수 있습니다.

---

## 8. 설계 문서 링크 (`docs/`)

- [docs/README.md](docs/README.md) — 문서 전체 안내
- [01_기능정의서.md](docs/01_기능정의서.md) · [02_ERD.md](docs/02_ERD.md) · [03_테이블명세서.md](docs/03_테이블명세서.md)
- [04_API명세서.md](docs/04_API명세서.md) · [05_화면설계서.md](docs/05_화면설계서.md) · [06_실행검증및연결도.md](docs/06_실행검증및연결도.md) · [07_공통개발규약.md](docs/07_공통개발규약.md)
