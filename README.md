# 조각김치(배추) 이물검출 AI 서빙 및 품질 분석 시스템

> **AI Campus · 3조 김치워리어**  
> 팀 피그마: [3조 김치워리어 (v1.1)](https://www.figma.com/design/l6y6xXDBbAqLZx05B7PQYF) · 모델 학습 결과 보존 태그: [`subject7-8-final`](https://github.com/ariuck/group_3/tree/subject7-8-final)

---

## 한눈에 보기

| 구분 | 결과 (실측) | 근거 |
| --- | --- | --- |
| **이물 검출** | 처음 보는 사진 81장에서 이물 5종 mAP50-95 82.4% → **87.3%** (최종 모델 `ens_v10_2`). 갈변까지 넣은 6종 공식 점수는 68.7% → **73.7%** | [docs/15](docs/15_이물검출성능정리.md) |
| **처리 속도** | 라인 3개(초당 3장)에서 평균 완료시간 31.8초 → **0.22초**, 처리 한계 초당 약 2.2장 → **약 17장** (AI 추론을 CPU 에서 GPU 로, 모델은 같은 `exp050`). GPU 가 없으면 초당 2장까지다 | [docs/10 2-5](docs/10_시스템모니터링및최적화보고서.md) |
| **장애 대응** | AI 서버가 2분 꺼졌을 때 실패한 검사 300건 중 125건 → **0건** (자동 재시도). 약 1분 만에 알림이 울리고 Grafana 가 Discord 로 보낸다 | [docs/10 2-5](docs/10_시스템모니터링및최적화보고서.md) |
| **코드 최적화** | 대시보드 요약 응답 14.56 → **3.26ms**, 판정 검토 쿼리 11 → **4개** | [docs/10 5장](docs/10_시스템모니터링및최적화보고서.md) |

**아직 안 되는 것:** 갈변은 거의 찾지 못한다(Test 5.6%). 정상 김치에서 잘못 울리는 비율은 재지 못했고, 실물 장비(Jetson · 컨베이어)는 연결 전이다. 최종 모델은 GPU 에서도 1장에 약 2초라 서비스 기본값은 아직 `exp050` 이다.

| Class 별 Test 점수 | 초당 3장일 때 Grafana 대시보드 |
| :---: | :---: |
| ![Class 별 Test 점수와 작은 나뭇가지 비율](docs/images/foreign_object_summary.png) | ![초당 3장 부하의 Grafana 대시보드](docs/images/12-5_S3_dashboard.png) |

---

## 1. 프로젝트 소개 및 개발 목적

제조 라인에서 촬영된 배추(조각김치) 이미지의 이물을 YOLO 객체검출 AI 모델로 탐지하고, Django + DRF 백엔드가 업무 판정 규칙(`OK` / `NG` / `UNKNOWN`)을 적용해 운영 DB에 저장하며, Lakehouse(`Bronze → Silver → Gold Data Mart`) 집계를 통해 **교대별(주간·야간·교대 외) 품질 대시보드·인수인계 보고서·판정 검토**를 제공하는 End-to-End AI 서빙 웹 시스템입니다.

---

## 2. 주요 기능

- **회원가입 · 로그인 · 권한 관리 (`F-001`, `F-002`)**: 가입 신청 시 승인 대기(`PENDING`) 저장, 관리자 승인 후 로그인 → JWT(Access · Refresh) 발급, 작업자/관리자 접근 제어
- **배추 이물 검사 및 NG 조치 (`F-003`)**: 담당 라인 시작·정지, 단건 검사 실행, BBox 시각화, NG 판정 건 `[제거]`/`[재투입]` 조치 기록
- **검사 이력 · 교대 인수인계 (`F-004`)**: 날짜·교대·라인·판정 필터 조회, 상세 BBox·판정 근거 확인, 교대별 인수인계 보고서·메모 작성 및 관리자 확인
- **관리자 통계 · 판정 검토 · 관리 (`F-005`)**: Data Mart 갱신, 품질 대시보드(불량률 · 확인할 일 · 교대 · 날짜 · 이물 · 장치 차트), 판정보류(`UNKNOWN`) 최종 확정 및 실패(`FAILED`) 작업 재시도, Django Admin 마스터 관리

---

## 3. 사용 기술 및 개발 환경

| 영역 | 기술 스택 |
| --- | --- |
| AI 모델 | Python, Ultralytics YOLO11 (`yolo11s_cabbage`), OpenCV |
| AI 서빙 | Python 3.14 컨테이너 · FastAPI 0.150 · Uvicorn 0.54 · Ultralytics 8.4.175 · PyTorch 2.14.1 · OpenCV 5.0 |
| 백엔드 / API | 로컬 개발: Python 3.14 · Django 6.1.3 · DRF 3.18.3 · Simple JWT 5.5.1 / Compose: Python 3.12 (JWT Bearer, Django Admin만 세션) |
| 비동기 처리 | Redis 7.4 (브로커, Docker `redis:7-alpine`), Celery 5.7 (Worker), redis-py 8.2 |
| 운영 DB | 로컬 WSL 검증: PostgreSQL 18.7 · Compose: `postgres:17-alpine` · 앱 DB `kimchi_db` · psycopg 3.3.2 (SQLite3는 로컬 테스트용) |
| 데이터 / 분석 | Pandas 3.1, PyArrow 22 (Parquet Lakehouse · Data Mart) |
| 프론트엔드 | Django Templates, HTML5, CSS3, Vanilla JS (`fetch`), Chart.js |

---

## 4. 시스템 아키텍처

```mermaid
flowchart LR
    UI["웹 화면 (SCR-01 ~ SCR-08)<br/>Django Templates · HTML · JS"] <-->|"REST API (/api/v1/)<br/>JWT Bearer"| DRF["Django + DRF (drf/kimchi)<br/>인증 · 판정 규칙 · ORM · Admin"]
    DRF <-->|"OLTP 저장·조회"| DB[("PostgreSQL<br/>kimchi_db")]
    DRF -->|"Job(PENDING) 저장 후<br/>job_id 등록"| MQ[("Redis<br/>작업 큐")]
    MQ --> WK["Celery Worker (drf/kimchi/tasks.py)<br/>services.execute_inspection()"]
    WK <-->|"상태 RUNNING → SUCCESS/FAILED<br/>결과 저장"| DB
    WK -->|"내부 HTTP POST /predict (:8001)<br/>X-Job-ID"| AI["FastAPI AI 서빙 (ai-server/main.py)<br/>YOLO best.pt · OpenCV 품질 지표"]
    DB -->|"Bronze → Silver → Gold"| LH["Lakehouse · Data Mart<br/>(Parquet / JSON)"]
    LH -->|"D-01 ~ D-08"| UI
```

---

## 5. 프로젝트 디렉토리 구조

```text
group_3/
├── README.md
├── compose.yaml                         # postgres · redis · ai-server · django · worker (5개 컨테이너)
├── compose.override.yaml                # prometheus · grafana 추가 (자동 병합, 총 7개)
├── compose.gpu.yaml                     # (선택) AI 서버를 NVIDIA GPU 로 실행
├── .env.example                         # Docker 환경변수 예시 (.env 는 Git 제외)
├── docs/                                # 설계 · 명세 · 검증 · 보고서 (안내: docs/README.md)
│   ├── 00_전체연결가이드.md ~ 15_이물검출성능정리.md
│   ├── api_collection/                  # Insomnia · Postman 컬렉션, AI 추론 증빙 (curl · 화면 캡처)
│   └── images/                          # ERD · 화면 흐름도 SVG, 화면 · 모니터링 캡처
├── drf/                                 # Django + DRF 웹·API·템플릿 프로젝트
│   ├── manage.py, requirements.txt, Dockerfile
│   ├── mysite/                          # settings.py, urls.py, celery.py
│   ├── scripts/                         # PostgreSQL 계정 · DB 준비 스크립트
│   └── kimchi/                          # 운영 DB 11테이블 · API 28개 · Lakehouse · 화면
│       ├── models.py, serializers.py, services.py, tasks.py, ai_client.py, lakehouse.py
│       ├── api_views.py, api_dashboard.py, api_urls.py, views.py, admin.py
│       ├── authentication.py, permissions.py, metrics.py, pipeline_metrics.py
│       ├── management/commands/         # seed_demo, refresh_marts, fail_stuck_jobs
│       ├── templates/kimchi/            # base, login, signup, inspection, history_detail, handover, review, dashboard
│       └── static/kimchi/               # css/common.css, js/api.js · auth.js · inspection.js · history.js · handover.js · review.js
├── ai-server/                           # FastAPI AI 추론 서버 (:8001)
│   ├── main.py                          # GET /health, POST /predict (YOLO11s exp050 · imgsz 2240 · conf 0.25, 선택: 최종 모델 ens_v10_2 + OpenCV)
│   ├── metrics.py, Dockerfile, requirements.txt, test_server.py
│   └── models/best.pt                   # ai/subject8/models/final/final_best.pt 복사본 (Git 제외)
├── k8s-monitoring/                      # Kubernetes 배포 설정 12개 (00-namespace ~ 11-hpa), GPU 선택 설정 gpu/, AI 이미지 Dockerfile.ai
├── monitoring/                          # prometheus.yml, Grafana 데이터소스 · 대시보드 · 알림 자동 설정
├── scripts/                             # 문서 링크 점검, API 컬렉션 생성, 부하 · DB 연결 측정, 정상 · 지연 · 오류 기능 확인(smoke_test.py), Kubernetes 실행(start_k8s.sh) · 운영 시나리오(k8s_scenario.py)
└── ai/                                  # 라벨링 · YOLO 학습/평가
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

## 7. 프로젝트 실행 방법 (Redis + 터미널 3개: FastAPI `:8001` · Django `:8000` · Celery Worker)

### ⓪ PostgreSQL 준비 (처음 한 번)
```bash
# PostgreSQL 설치·실행 확인 (검증 버전 18.7, Ubuntu/WSL)
pg_lsclusters                      # 18 main 5432 online 이면 준비됨
# 접속 정보: drf/.env.example 을 drf/.env 로 복사하고 비밀번호를 바꾼다 (.env 는 Git 제외)
cp drf/.env.example drf/.env
# 로컬 개발은 drf/.env의 DJANGO_DEBUG=1로 설정한다.
# POSTGRES_PASSWORD는 아래 명령으로 생성한 값으로 drf/.env에 입력한다.
python -c "import secrets; print(secrets.token_urlsafe(32))"  # POSTGRES_PASSWORD
# 생성한 값을 drf/.env에 저장한다.
# 전용 계정·DB 만들기 — .env 값으로 kimchi_user(LOGIN·CREATEDB) · kimchi_db 생성, 이미 있으면 건너뜀
# (postgres 슈퍼유저는 이 스크립트 안에서 계정을 만들 때만 쓰고, 앱은 kimchi_user 로 접속한다)
bash drf/scripts/setup_postgres.sh
```
- **apt 설치 · sudo 없이 Docker 로**: `docker run -d --name kimchi-postgres -p 127.0.0.1:5435:5432 -v kimchi-pgdata:/var/lib/postgresql/data -e POSTGRES_PASSWORD=<관리자 비밀번호> postgres:17-alpine` → `docker exec -i kimchi-postgres psql -U postgres` 로 `CREATE ROLE kimchi_user LOGIN CREATEDB PASSWORD '...'` · `CREATE DATABASE kimchi_db OWNER kimchi_user ENCODING 'UTF8' TEMPLATE template0` (`setup_postgres.sh` 와 같은 내용), `.env` 는 `POSTGRES_PORT=5435`. 다른 프로젝트 PostgreSQL 이 5432 · 5434 를 쓰는 PC 에서 겹치지 않게 5435 를 썼다 (docs/06 1-6 ⑨).
- `drf/.env` 변수: `POSTGRES_DB` · `POSTGRES_USER` · `POSTGRES_PASSWORD` · `POSTGRES_HOST`(기본 `127.0.0.1`) · `POSTGRES_PORT`(기본 `5432`). `POSTGRES_DB` 가 없으면 Django 는 테스트용 SQLite3 로 동작한다.
- `CREATEDB` 는 `manage.py test` 가 테스트 DB(`test_kimchi_db`)를 만들 때 필요하다.
- 연결 확인: `cd drf && python manage.py shell -c "from django.db import connection as c; print(c.vendor, c.settings_dict['NAME'])"` → `postgresql kimchi_db`

### ⓪-2 Redis 실행 (비동기 작업 큐)
```bash
# Docker 로 실행 (처음 한 번 생성, 이후 docker start kimchi-redis). 다른 Redis 가 6379 를 쓰면 포트를 바꾸고 .env REDIS_URL 도 같이 바꾼다
docker run -d --name kimchi-redis -p 127.0.0.1:6379:6379 redis:7-alpine
docker exec kimchi-redis redis-cli ping     # PONG
```
- `drf/.env` 에 `REDIS_URL=redis://127.0.0.1:6379/0` (`.env.example` 참고). apt 로 설치한 Redis 도 주소만 맞으면 같다.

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

**조합 검출기(`ens_v10_2`)로 실행 — GPU 필요, 최종 모델 (처음 보는 사진의 갈변은 많이 놓침: Test 갈변 mAP50-95 0.056)**
```bash
cd ai-server && AI_ENSEMBLE_CONFIG=../ai/subject8/configs/best_model_v10_2.yaml uvicorn main:app --host 127.0.0.1 --port 8001
```
- 사진 한 장 약 2초(RTX 3060), 동시 4장이면 마지막 사진이 약 8초(한 장씩 처리하므로 계산한 값)다 (Django 제한 10초 안). `/health` 의 `model_version` 이 `ens_v10_2` 이면 켜진 것이다.
- 결과에 모델 이름이 남으려면 DB 에 모델이 등록돼 있어야 한다. `migrate` 는 `exp050` · `ens_v8` 만 등록하므로 관리자 화면(`/admin/kimchi/aimodel/`)에서 `yolo11s_cabbage` · `ens_v10_2` 를 추가한다. 사용 버전으로 전환하면 "활성 모델과 다름" 경고가 사라진다.
- 기본값은 그대로 `exp050` 이다. Docker Compose 는 이미지에 `ai/subject8` 이 없어 `exp050` 만 쓴다.

### ② Django 운영 웹·API 서버 실행 (`drf/` — 포트 `8000`)
```bash
cd drf
python -m venv .venv
# Windows PowerShell: .\.venv\Scripts\Activate.ps1
pip install -r requirements.txt

python manage.py migrate          # PostgreSQL 에 운영 DB 11개 테이블 + v1.1 기준 데이터 시드
python manage.py createsuperuser  # 관리자 계정 (작업자는 /signup/ 가입 → 관리자 승인)
python manage.py seed_demo        # (선택) 시연용 데모 데이터 적재
python manage.py refresh_marts    # (선택) Bronze → Silver → Gold Data Mart 생성
python manage.py test kimchi      # 전체 Django 테스트 (Celery는 테스트에서 즉시 실행, Redis 불필요)
python manage.py runserver        # http://127.0.0.1:8000/login/
```

### ③ Celery Worker 실행 (`drf/`, 새 터미널)
```bash
cd drf
# 가상환경 활성화 후 (requirements.txt 에 celery · redis 포함)
celery -A mysite worker -l info -c 4   # 동시 처리 4개 — 동시 검사가 많을 때 2개보다 마지막 결과가 빨랐다 (docs/06 1-5 ⑧)
# 'kimchi-worker ready.' 가 보이면 준비됨. 검사 버튼 → Django 202 → 이 터미널에 event=task.start / task.done 로그
```
- **Worker 가 꺼져 있으면** 검사는 `PENDING`(화면: 검사 대기 중)으로 남았다가 Worker 를 켜면 처리된다. **Redis 가 꺼져 있으면** 검사 접수가 `503` 으로 거절되고 Job 은 `FAILED(QUEUE_ERROR)`.
- 같은 검사는 `job_id` 로 Django · Worker · FastAPI 세 터미널 로그를 이어 볼 수 있다 (`event=job.created` → `task.start` → `fastapi.request` → `predict.done` → `db.save.done` → `task.done`).
- `INSPECTION_ASYNC=0` 으로 Django 를 띄우면 동기 처리(요청 안에서 추론 후 `201`)로 동작한다 — 시간 비교용.

- 운영 DB 는 PostgreSQL 입니다 (⓪). `drf/.env` 가 없으면 SQLite3 로 동작하니, 실행 전 위 연결 확인 명령으로 `postgresql` 인지 확인합니다.
- **데이터 초기화 / 이전 기준**: 옮길 SQLite 기록이 없어 빈 PostgreSQL 에서 `migrate` 로 시작했습니다. `migrate` 는 테이블과 시드만 만들고 기존 데이터를 옮기지 않습니다. 실제 기록을 옮겨야 할 때는 테이블별 건수 · PK · FK · 권한을 전후 비교합니다.
- **백업**: DB 를 비우거나 옮기기 전에 `pg_dump -Fc -h 127.0.0.1 -U kimchi_user -d kimchi_db -f drf/backups/<이름>.dump` 로 백업합니다. `drf/backups/` 와 `*.dump` 는 Git 에 올리지 않고 각자 PC 에 보관합니다. 복원은 `pg_restore -h 127.0.0.1 -U kimchi_user -d kimchi_db --clean <파일>`.
- FastAPI 를 `ai/subject8/.venv` 로 띄울 때는 `python-multipart` 가 필요합니다 (`pip install -r ai-server/requirements.txt`).
- 검사 화면(`/inspection/`)에서 **배추 이미지를 선택한 뒤** `단건 검사 실행`을 누르면 Django 가 이미지를 `drf/media/inspect/`에 저장하고 작업을 접수(`202`)합니다. Celery Worker 가 FastAPI 로 보내 판정 · 저장하고, 화면은 작업 상태를 1초마다 조회해 결과를 표시합니다. 이미지 없이는 검사하지 않습니다. `media/`는 Git 에 올리지 않습니다.
- FastAPI가 꺼져 있거나 `AI_SERVER_TIMEOUT` 안에 응답하지 않으면 검사는 `FAILED`로 기록되고, 관리자가 판정 검토 화면에서 같은 이미지로 재시도할 수 있습니다. 로컬 기본값은 10초이며 Compose 예시 기본값은 30초입니다.

### ④ Docker Compose 기본 서비스 실행 (5개 컨테이너)
모니터링을 제외한 PostgreSQL · Redis · FastAPI · Django · Celery Worker만 실행합니다. 기본 파일만 지정해야 하므로 `-f compose.yaml`을 사용합니다.

```bash
cp .env.example .env                                   # 최초 1회 복사 (.env는 Git 제외)
# DB 관리자·앱 계정·Grafana 비밀번호는 각각 다른 임의 값으로 설정합니다.
python -c "import secrets; print(secrets.token_urlsafe(32))"  # POSTGRES_ADMIN_PASSWORD
python -c "import secrets; print(secrets.token_urlsafe(32))"  # POSTGRES_PASSWORD
python -c "import secrets; print(secrets.token_urlsafe(32))"  # GRAFANA_ADMIN_PASSWORD
# 운영 모드(DJANGO_DEBUG=0)는 아래 두 키도 각각 50자 이상의 별도 값으로 설정합니다.
python -c "import secrets; print(secrets.token_urlsafe(50))"  # DJANGO_SECRET_KEY
python -c "import secrets; print(secrets.token_urlsafe(50))"  # JWT_SIGNING_KEY
# 생성한 값을 .env에 입력하고 DJANGO_ALLOWED_HOSTS 등 실행 환경에 맞게 설정합니다.
# 모든 하위 도메인이 HTTPS 전용일 때만 DJANGO_SECURE_HSTS_INCLUDE_SUBDOMAINS=1을 검토합니다.
# HSTS preload는 preload 정책과 도메인 준비를 검증한 경우에만 DJANGO_SECURE_HSTS_PRELOAD=1로 선택합니다.
docker compose -f compose.yaml up --build -d              # 기본 5개 서비스만 기동
docker compose -f compose.yaml ps                         # postgres · redis (healthy), django · worker · ai-server 확인
docker compose -f compose.yaml exec django python manage.py migrate    # 최초 1회: PostgreSQL 마이그레이션 및 기준 데이터 시드
docker compose -f compose.yaml exec django python manage.py createsuperuser  # 최초 1회: 관리자 계정 생성
```
- **접속 주소**: Django `http://127.0.0.1:8000/login/` · FastAPI 상태 `http://127.0.0.1:8001/health`
- **GPU 추론 (NVIDIA GPU 가 있을 때, 약 10배 빠름)**: `.env` 에 `COMPOSE_FILE=compose.yaml:compose.override.yaml:compose.gpu.yaml` 을 넣으면 `docker compose up -d` 만으로 AI 서버가 GPU 로 켜집니다 (Windows 터미널에서 실행하면 `:` 대신 `;`). 확인: `docker compose exec ai-server python -c "import torch; print(torch.cuda.is_available())"` 가 `True`. `-f` 로 파일을 직접 지정하면 이 설정은 무시됩니다.
- **데이터 보존**: DB(`postgres_data`), 업로드 이미지(`media_data`, `django`·`worker` 공용), Lakehouse(`lakehouse_data`)는 영속 볼륨에 저장됩니다. `docker compose down`은 데이터를 유지하며, 볼륨까지 삭제하려면 `docker compose down -v`를 사용합니다.
- **업무용 DB 계정**: PostgreSQL 최초 기동 시 `drf/scripts/docker_init_postgres.sh`가 비-슈퍼유저 계정(`POSTGRES_USER`)을 자동 생성합니다.

### ⑤ 모니터링 실행 (Prometheus · Grafana)
측정 결과 요약은 [monitoring/README.md](monitoring/README.md)에 있습니다.

`docker compose up`은 `compose.override.yaml`을 자동 병합하므로 기본 5개 서비스에 Prometheus와 Grafana가 추가된 총 7개 컨테이너로 실행됩니다.

```bash
docker compose up --build -d                                # 7개 컨테이너 일괄 기동
python3 scripts/load_test_monitoring.py --username <관리자> --password <비밀번호> --count 5 --interval 0.5
```
- **기능 확인 (정상 · 지연 · 강제 오류 1건씩)**: `.env` 에 `AI_ALLOW_EXPERIMENT_OPTIONS=1` 을 넣고 `docker compose up -d` 한 뒤 `python3 scripts/smoke_test.py --username <관리자> --password <비밀번호>` → `3/3 PASS`. 끝나면 `0` 으로 되돌리고 다시 `docker compose up -d` 합니다.
- **실행 모드 구분**: 모니터링 없이 실행할 때는 `docker compose -f compose.yaml ...`, 모니터링 포함 시에는 `docker compose ...`를 사용합니다.
- **Prometheus 수집 상태**: `http://127.0.0.1:9090/targets` (`prometheus`, `django`, `pipeline`, `ai-server`, `worker` 5개 전부 `UP`)
- **Grafana 대시보드**: `http://127.0.0.1:3000/d/kimchi-ai-pipeline` (Prometheus 데이터소스 · `AI Pipeline Monitoring` 자동 프로비저닝, 기본 계정 `admin` / `.env`의 `GRAFANA_ADMIN_PASSWORD`)
- **지연 실험(실험 C) · 알림 검증**: `.env` 에 `AI_SIMULATE_DELAY_SECONDS=2` 설정 시 `lab_stage_duration_seconds{stage="ai_delay"}`가 기록됩니다.
- **부하 실험 A~D**: `.env` 에 `AI_ALLOW_EXPERIMENT_OPTIONS=1` 을 넣고 `docker compose up -d` 로 다시 띄운 뒤 아래 옵션으로 실행합니다. 실험이 끝나면 `0` 으로 되돌립니다 (`0` 이면 지연 · 오류 옵션이 있는 요청을 `400` 으로 거절).

  | 실험 | 옵션 (`--username` · `--password` 외) |
  |---|---|
  | A 정상 | `--count 1 --wait-seconds 180` |
  | B 연속 | `--count 30 --concurrency 4 --wait-seconds 180` |
  | C 지연 | `--count 30 --concurrency 4 --wait-seconds 180 --delay-ms 2000` |
  | D 오류 | `--count 30 --concurrency 4 --wait-seconds 180 --error-rate 0.3` |

  실제 사진으로 보내려면 `--image <사진 파일 또는 폴더>` 를 붙입니다. 없으면 무늬 이미지를 보냅니다.
- **Discord 알림**: `.env` 에 `DISCORD_WEBHOOK_URL` 을 넣고 기동하면 `ai_delay` 1분 평균 `> 1s` 규칙이 자동 등록되어 Discord 로 Firing · Resolved 가 전송됩니다 (결과 · 캡처: [docs/10 2-1](docs/10_시스템모니터링및최적화보고서.md))

### ⑥ Kubernetes 실행 (Minikube, 선택)
Compose 와 같은 7개 서비스를 PC 안의 Kubernetes 에서 실행합니다. `minikube` · `kubectl` 과 ④ · ⑤ 에서 만든 `.env` · 이미지(`docker compose build`)가 필요하고, 클러스터에 CPU 14코어 · 메모리 8GiB 를 씁니다 (PC 가 작으면 `scripts/start_k8s.sh` 의 `--cpus` 와 `05-ai.yaml` 의 CPU 값을 함께 줄입니다).

```bash
docker compose stop            # 같은 CPU 를 나눠 쓰지 않도록 Compose 를 먼저 정지 (데이터 유지)
./scripts/start_k8s.sh         # 클러스터 시작 → 순서대로 배포 → 포트 연결 (매일 같은 명령)
kubectl --context=kimchi-k8s -n kimchi exec -it deploy/django -- python manage.py createsuperuser   # 최초 1회
python3 scripts/k8s_scenario.py all   # 운영 시나리오 K1~K8: 자동 복구 · 확장 · 요청 분배 · 수집 · HPA · 라인 3개 · 복합 장애 (약 25분, 하나만 하려면 1~8)
./scripts/start_k8s.sh stop    # 정지 (데이터 유지)
```
- **GPU 로 실행 (NVIDIA GPU 가 있을 때)**: 위 명령 대신 `./scripts/start_k8s.sh gpu`, 정지는 `./scripts/start_k8s.sh gpu stop` 입니다. 라인 3개(초당 3건)를 밀리지 않고 처리합니다. 별도 클러스터 `kimchi-k8s-gpu` 라 관리자 계정을 한 번 더 만들어야 하고(`--context=kimchi-k8s-gpu`), 시나리오는 `python3 scripts/k8s_scenario.py 7 --gpu` 처럼 실행합니다 (1 · 5 · 7). 포트가 같아 CPU 클러스터와 동시에 켤 수 없습니다.
- **접속 주소**: Django `http://127.0.0.1:18000/login/` · FastAPI `:18001/health` · Prometheus `:19090/targets` · Grafana `:13000`
- DB 는 Compose 와 따로라 검사 이력이 비어 있는 상태로 시작합니다. 비밀번호 · 키는 YAML 에 없고 `.env` 에서 읽어 Secret 으로 넣습니다.
- **Pod 상태를 화면으로 보기**: `minikube -p kimchi-k8s dashboard --url` 이 출력하는 주소를 엽니다. 처음에는 설치 때문에 시간이 걸리고, 보는 동안 터미널을 켜 둡니다 (끝낼 때 `Ctrl+C`).
- **배포 뒤 기능 확인**: `scripts/smoke_test.py` 가 정상 · 지연 · 강제 오류 검사를 1건씩 보내 결과와 저장을 확인합니다. 실행 순서는 [docs/12 6-9](docs/12_서비스배포및운영보고서.md) 에 있습니다.
- 구성 · 자동 복구 · 확장 실험 · 운영 시나리오 결과: [docs/12 6장](docs/12_서비스배포및운영보고서.md)

### ⑦ API 확인 (Insomnia · Postman)
Insomnia 또는 Postman 에서 [`docs/api_collection/kimchi_api.postman_collection.json`](docs/api_collection/kimchi_api.postman_collection.json) 을 Import 하고 `username` · `password` 만 넣으면 됩니다.
- **`00 시연 흐름`**: 로그인 → 검사 접수(`202`) → 작업 상태(`SUCCESS`) → 판정 결과 → 검사 사진을 위에서부터 Send 로 확인합니다. 로그인 토큰 · `job_id` · `event_id` 는 자동으로 다음 요청에 들어갑니다.
- **`E Edge AI 서버`**: Jetson 이 받을 요청 그대로 FastAPI `POST /predict` 에 사진을 보내 검출 JSON 을 확인합니다.
- **`S 보안 확인`**: 토큰 없음 `401` · 잘못된 메서드 `405` · API 밖 화면의 CSRF `403` 은 보안이 정상 동작한 결과입니다.
- 사용법 · 결과 해석: [docs/api_collection/README.md](docs/api_collection/README.md) · AI 추론 화면 증빙: [docs/06 1-7](docs/06_실행검증및연결도.md#1-7-ai-추론-데이터-전달-증빙--insomnia-화면-2026-12-15)

---

> **Compose 실행 범위:** 현재 Django 컨테이너는 `runserver --insecure`를 사용하므로 로컬 통합·시연용입니다. 포트도 `127.0.0.1`에만 바인딩됩니다. 이 구성을 인터넷 공개 운영 서버로 사용하지 말고, 실제 배포 전에는 운영용 WSGI 서버, HTTPS 리버스 프록시, 정적 파일 제공 및 비밀값 관리를 별도로 구성해야 합니다.

## 8. 설계 문서 링크 (`docs/`)

- [docs/README.md](docs/README.md) — 문서 전체 안내
- [01_기능정의서.md](docs/01_기능정의서.md) · [02_ERD.md](docs/02_ERD.md) · [03_테이블명세서.md](docs/03_테이블명세서.md)
- [04_API명세서.md](docs/04_API명세서.md) · [05_화면설계서.md](docs/05_화면설계서.md) · [06_실행검증및연결도.md](docs/06_실행검증및연결도.md) · [07_공통개발규약.md](docs/07_공통개발규약.md)
- [00_전체연결가이드.md](docs/00_전체연결가이드.md) (ID 연결표 · 기능별 코드 흐름) · [08_AI모델개발계획및설계서.md](docs/08_AI모델개발계획및설계서.md) · [09_AI실험및성능개선보고서.md](docs/09_AI실험및성능개선보고서.md)
- [10_시스템모니터링및최적화보고서.md](docs/10_시스템모니터링및최적화보고서.md) · [11_EdgeAI및장비연동보고서.md](docs/11_EdgeAI및장비연동보고서.md) · [12_서비스배포및운영보고서.md](docs/12_서비스배포및운영보고서.md)
- [15_이물검출성능정리.md](docs/15_이물검출성능정리.md) — 이물 5종 검출 성능 · 모델 선택 근거 · 한계
