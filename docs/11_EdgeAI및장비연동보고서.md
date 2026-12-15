# 11. Edge AI 및 장비 연동 보고서

> **프로젝트명:** 배추 이물검출 AI 서빙 및 품질 분석 시스템 (3조 김치워리어)  
> **현재 상태:** 소프트웨어 아키텍처 · 통신 인터페이스 설계 완료 / 실물 하드웨어(Jetson · Raspberry Pi · 컨베이어 벨트) 연동 측정은 **`⏳ 예정`**  
> **작성 원칙 ([07_공통개발규약.md](07_공통개발규약.md)):** 실제 실행·측정하지 않은 항목은 완료로 표기하지 않고 `⏳ 예정`으로 구분합니다.

---

## 1. 장비 구성 및 연결도 (목표 아키텍처)

컨베이어 벨트와 다중 카메라 입력을 기준으로 **Jetson Orin Nano Super(Edge AI 추론)** · **Raspberry Pi(컨베이어/센서/LED 제어)** · **로컬 PC/서버(Django · PostgreSQL · Redis · Celery · Prometheus · Grafana)**를 분리 연결하는 구조입니다.

```mermaid
flowchart LR
    CAM["산업용/다중 카메라"] -->|"이미지 캡처"| DJ["Django · DRF<br/>(접수 · 판정 · DB)"]
    DJ -->|"Redis · Celery"| WK["Celery Worker"]
    WK -->|"HTTP POST /predict"| JET["Jetson Orin Nano Super<br/>(FastAPI + YOLO11s)"]
    JET -->|"detections + quality JSON"| WK
    WK -->|"OK / NG / UNKNOWN 저장"| DB[(PostgreSQL)]
    DJ -->|"판정 제어 신호"| RPI["Raspberry Pi<br/>(GPIO · LED · 릴레이)"]
    RPI -->|"선별/정지 제어"| CONV["컨베이어 벨트"]
```

| 장비 / 노드 | 역할 | 통신 방식 | 현재 상태 |
| :--- | :--- | :--- | :---: |
| **로컬 PC (Docker Compose)** | Django · Celery Worker · PostgreSQL · Redis · Prometheus · Grafana | HTTP REST / Redis / TCP | ✅ 실기동 검증 완료 |
| **Jetson Orin Nano Super** | 동일 `ai-server`(FastAPI + YOLO11s) 추론 서버 Edge 배포 | HTTP (`POST /predict`, `GET /health`, `GET /metrics`) | ⏳ 실물 배포 예정 |
| **Raspberry Pi** | 컨베이어 센서 입력 및 OK/NG/UNKNOWN 판정 결과 기반 LED · 릴레이 제어 | HTTP/MQTT → GPIO | ⏳ 실물 연동 예정 |
| **카메라 · 컨베이어 벨트** | 배추 이송 및 연속 촬영 | USB/CSI/RTSP | ⏳ 시뮬레이터 대체 중 |

---

## 2. Jetson AI 추론 계획 및 점검 항목

- **코드 호환성:** 현재 `ai-server/main.py`는 환경변수(`AI_WEIGHT_PATH`, `AI_IMGSZ`, `AI_CONF`)와 표준 HTTP 인터페이스(`/predict`, `/health`, `/metrics`)로 분리되어 있어, Django 쪽은 **`AI_SERVER_URL=http://<jetson-ip>:8001` 변경만으로** Jetson 추론 서버로 즉시 전환 가능합니다.
- **Jetson 이 받을 요청 · 돌려줄 JSON 검증 (✅ PC Docker, 2026-12-15):** 같은 `ai-server` 이미지에 `F-01 POST /predict` 를 Insomnia 로 보내 `200` · `detections` 7개 JSON 을 받았고, 같은 사진을 Django(`I-01` → Celery → AI 서버)로 보내 저장된 검출 7개가 값까지 같음을 확인했다 — [`06` 1-7](06_실행검증및연결도.md#1-7-ai-추론-데이터-전달-증빙--insomnia-화면-2026-12-15), 컬렉션 `E` 폴더의 `ai_url` 을 Jetson IP 로 바꾸면 실물에서 같은 확인을 반복한다.

  ![F-01 predict JSON (PC Docker)](api_collection/images/02_f01_predict_json.png)

- **실물 연동 시 측정 예정 항목 (`⏳ 예정`):**
  - JetPack 버전 · CUDA/TensorRT 변환(`best.pt` → `ONNX` / `.engine` FP16) 적용 여부
  - 해상도별(`1280` vs `2240`) Jetson 추론 시간(ms) 및 FPS, GPU/메모리 사용량 비교

---

## 3. Raspberry Pi 장비 제어 계획 (`⏳ 예정`)

| AI 판정 결과 | 기대 장비 동작 (GPIO) | 예외 / 안전 처리 |
| :---: | :--- | :--- |
| `OK` | 녹색 LED 점등, 컨베이어 정상 통과 | — |
| `NG` | 적색 LED 점등 + 경고음/분류기 동작, 작업자 `[제거]`/`[재투입]` 기록 대기 | 통신 실패 시 안전 정지 |
| `UNKNOWN` | 황색 LED 점등, 관리자 판정 검토(`SCR-08`) 큐 적재 | 조명·초점 불량 알림 |
| `FAILED` | 오류 표시, 작업 재시도(`R-03`) 대기 | `OK`/`NG` 오판정 금지 |

---

## 4. 컨베이어 벨트 통합 검증 시나리오 (`⏳ 예정`)

| 시나리오 | 검증 흐름 | 상태 |
| :--- | :--- | :---: |
| 정상 통과 (`OK`) | 카메라 촬영 → Django `I-01` → Jetson 추론 → `OK` → 통과 | ⏳ 예정 |
| 이물 검출 (`NG`) | 이물 투입 → `NG` 판정 → 경고/분류 동작 → `I-06` 조치 기록 | ⏳ 예정 |
| 통신 장애 (`FAILED`) | Jetson 연결 끊김/타임아웃 → `AI_SERVER_UNAVAILABLE`/`AI_TIMEOUT` → `FAILED` 기록 | ✅ 소프트웨어 검증 완료 / ⏳ 실물 예정 |

---

## 5. 장비별 성능 및 한계 (실물 연동 후 작성)
- `⏳ 예정`: 실물 Jetson · Raspberry Pi · 컨베이어 연결 후 처리속도(FPS), 발열/자원 사용량, 통신 지연 및 개선 방향을 기록합니다.
