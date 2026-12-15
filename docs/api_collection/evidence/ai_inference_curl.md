# AI 추론 데이터 흐름 — 터미널(curl) 실행 기록

- 실행: 2026-12-15 14:31:40 KST · Docker Compose 실서버 (`postgres` · `redis` · `ai-server` · `django` · `worker`)
- 입력 사진: 학습에 쓰지 않은 Test 분할 배추 사진 1장 (`250424_152633071901.jpg`, 3068768 bytes)
- 토큰은 `$TOKEN` 으로, 계정 이름은 `<검증용 관리자>` 로 가렸다. 응답 본문은 실제 출력 그대로 (JSON 정렬만).

### ① AI 서버 상태 — F-02 `GET :8001/health`

```bash
curl -s http://127.0.0.1:8001/health
```

```text
{
  "status": "ok",
  "model_ready": true,
  "model_key": "yolo11s_cabbage",
  "model_version": "exp050",
  "weight_path": "/app/models/best.pt",
  "imgsz": 2240,
  "conf": 0.25,
  "classes": {
    "0": "leaf_paper",
    "1": "plastic_stone_metal",
    "2": "branch",
    "3": "insect",
    "4": "rubber_glove_unused",
    "5": "disease_browning",
    "6": "green_onion_pepper"
  }
}
```

### ② AI 서버에 사진 직접 전송 — F-01 `POST :8001/predict` (Jetson 이 받을 요청과 같음)

```bash
curl -s -F "file=@250424_152633071901.jpg" -H "X-Job-ID: curl-evidence" http://127.0.0.1:8001/predict
```

```text
{
  "model_key": "yolo11s_cabbage",
  "model_version": "exp050",
  "detections": [
    {
      "class_id": 0,
      "class_name": "leaf_paper",
      "confidence": 0.9751,
      "bbox": [
        0.7453,
        0.2496,
        0.7919,
        0.3496
      ]
    },
    {
      "class_id": 1,
      "class_name": "plastic_stone_metal",
      "confidence": 0.9286,
      "bbox": [
        0.2456,
        0.643,
        0.2788,
        0.7154
      ]
    },
    {
      "class_id": 1,
      "class_name": "plastic_stone_metal",
      "confidence": 0.9207,
      "bbox": [
        0.7272,
        0.7164,
        0.7753,
        0.7907
      ]
    },
    {
      "class_id": 1,
      "class_name": "plastic_stone_metal",
      "confidence": 0.9164,
      "bbox": [
        0.613,
        0.5332,
        0.6731,
        0.6254
      ]
    },
    {
      "class_id": 2,
      "class_name": "branch",
      "confidence": 0.8796,
      "bbox": [
        0.578,
        0.8053,
        0.6103,
        0.9225
      ]
    },
    {
      "class_id": 1,
      "class_name": "plastic_stone_metal",
      "confidence": 0.5521,
      "bbox": [
        0.3535,
        0.7081,
        0.3776,
        0.7514
      ]
    },
    {
      "class_id": 0,
      "class_name": "leaf_paper",
      "confidence": 0.5255,
      "bbox": [
        0.4274,
        0.7221,
        0.5006,
        0.8113
      ]
    }
  ],
  "details": {
    "image_width": 4848,
    "image_height": 2704,
    "inference_ms": 1546.58,
    "mean_brightness": 177.43,
    "blur_score": 126.59
  }
}
```

→ HTTP `200`, 1.784804s (PC Docker CPU 추론)

### ③ 로그인 — A-02 `POST /api/v1/auth/login/`

```bash
curl -s -X POST http://127.0.0.1:8000/api/v1/auth/login/ -H 'Content-Type: application/json' -d '{"username": "…", "password": "…"}'
```

```text
{
  "access": "<JWT 생략>",
  "refresh": "<JWT 생략>",
  "user": {
    "is_staff": true,
    "approval_status": "APPROVED"
  }
}
```

→ HTTP `200`

### ④ 검사 접수 — I-01 `POST /api/v1/inspections/` (사진 + 장치)

```bash
curl -s -X POST http://127.0.0.1:8000/api/v1/inspections/ -H "Authorization: Bearer $TOKEN" -F device_id=LINE1-CAM01 -F input_ref=250424_152633071901.jpg -F "file=@250424_152633071901.jpg"
```

```text
{
  "job_id": "3b4e8d55-9f0a-4f55-94c2-38e94f6685e8",
  "request_id": "a2b98b4d-09c2-4de1-b71e-0fbc2bdc5439",
  "status": "PENDING",
  "status_url": "/api/v1/jobs/3b4e8d55-9f0a-4f55-94c2-38e94f6685e8/"
}
```

→ HTTP `202` (비동기 접수 — Worker 가 AI 서버로 사진을 보냄)

### ⑤ 작업 상태 — I-05 `GET /api/v1/jobs/{job_id}/` (SUCCESS 까지 1초 간격)

```bash
curl -s http://127.0.0.1:8000/api/v1/jobs/3b4e8d55-9f0a-4f55-94c2-38e94f6685e8/ -H "Authorization: Bearer $TOKEN"
```

```text
{
  "id": "3b4e8d55-9f0a-4f55-94c2-38e94f6685e8",
  "device_id": "LINE1-CAM01",
  "line_name": "LINE1",
  "user": "<검증용 관리자>",
  "task": "cabbage_inspection",
  "status": "SUCCESS",
  "input_ref": "inspect/LINE1-CAM01_20261215-143143_65d244.jpg",
  "request_id": "a2b98b4d-09c2-4de1-b71e-0fbc2bdc5439",
  "durations_ms": {
    "total": 1998.0,
    "ai_http": 1938.3,
    "db_save": 49.6,
    "queue_wait": 77.3
  },
  "error_message": null,
  "retry_of": null,
  "event_id": "LINE1-CAM01-20261215-143145-69c9a2",
  "created_at": "2026-12-15T14:31:43.135633+09:00"
}
```

→ 조회 3회 만에 `SUCCESS`

### ⑥ 판정 결과 — I-02 `GET /api/v1/events/{event_id}/` (AI JSON → Django 판정 · 저장)

```bash
curl -s http://127.0.0.1:8000/api/v1/events/LINE1-CAM01-20261215-143145-69c9a2/ -H "Authorization: Bearer $TOKEN"
```

```text
{
  "id": 134,
  "event_id": "LINE1-CAM01-20261215-143145-69c9a2",
  "job_id": "3b4e8d55-9f0a-4f55-94c2-38e94f6685e8",
  "device_id": "LINE1-CAM01",
  "line_name": "LINE1",
  "input_ref": "inspect/LINE1-CAM01_20261215-143143_65d244.jpg",
  "ai_model": "yolo11s_cabbage:exp050",
  "decision_rule_version": "v1.0",
  "predicted_label": "leaf_paper",
  "confidence": 0.9751,
  "decision": "NG",
  "final_decision": null,
  "effective_decision": "NG",
  "reviewed_by": null,
  "reviewed_at": null,
  "review_reason": null,
  "action_type": null,
  "action_by": null,
  "action_at": null,
  "reasons": [
    "나뭇잎·종이류 0.98",
    "플라스틱류·돌·금속류 0.93",
    "플라스틱류·돌·금속류 0.92",
    "플라스틱류·돌·금속류 0.92",
    "나뭇가지류 0.88",
    "플라스틱류·돌·금속류 0.55",
    "나뭇잎·종이류 0.53"
  ],
  "details": {
    "blur_score": 126.59,
    "image_width": 4848,
    "image_height": 2704,
    "inference_ms": 1468.43,
    "mean_brightness": 177.43
  },
  "captured_at": "2026-12-15T14:31:45.183181+09:00",
  "recorded_at": "2026-12-15T14:31:45.183181+09:00",
  "detections": [
    {
      "class_id": 0,
      "class_name": "leaf_paper",
      "class_label_ko": "나뭇잎·종이류",
      "confidence": 0.9751,
      "bbox": [
        0.7453,
        0.2496,
        0.7919,
        0.3496
      ]
    },
    {
      "class_id": 1,
      "class_name": "plastic_stone_metal",
      "class_label_ko": "플라스틱류·돌·금속류",
      "confidence": 0.9286,
      "bbox": [
        0.2456,
        0.643,
        0.2788,
        0.7154
      ]
    },
    {
      "class_id": 1,
      "class_name": "plastic_stone_metal",
      "class_label_ko": "플라스틱류·돌·금속류",
      "confidence": 0.9207,
      "bbox": [
        0.7272,
        0.7164,
        0.7753,
        0.7907
      ]
    },
    {
      "class_id": 1,
      "class_name": "plastic_stone_metal",
      "class_label_ko": "플라스틱류·돌·금속류",
      "confidence": 0.9164,
      "bbox": [
        0.613,
        0.5332,
        0.6731,
        0.6254
      ]
    },
    {
      "class_id": 2,
      "class_name": "branch",
      "class_label_ko": "나뭇가지류",
      "confidence": 0.8796,
      "bbox": [
        0.578,
        0.8053,
        0.6103,
        0.9225
      ]
    },
    {
      "class_id": 1,
      "class_name": "plastic_stone_metal",
      "class_label_ko": "플라스틱류·돌·금속류",
      "confidence": 0.5521,
      "bbox": [
        0.3535,
        0.7081,
        0.3776,
        0.7514
      ]
    },
    {
      "class_id": 0,
      "class_name": "leaf_paper",
      "class_label_ko": "나뭇잎·종이류",
      "confidence": 0.5255,
      "bbox": [
        0.4274,
        0.7221,
        0.5006,
        0.8113
      ]
    }
  ]
}
```

→ HTTP `200`

### ⑦ 저장된 검사 사진 — I-07 `GET /api/v1/events/{event_id}/image/`

```bash
curl -s -o /dev/null -w '%{http_code} %{content_type} %{size_download}' http://127.0.0.1:8000/api/v1/events/LINE1-CAM01-20261215-143145-69c9a2/image/ -H "Authorization: Bearer $TOKEN"
```

```text
200 image/jpeg 3068768 bytes
```

### 요약

| 단계 | 결과 |
| --- | --- |
| AI 서버 직접 (②) | `200`, 검출 7개 |
| Django 경유 (④ → ⑥) | `202` → `SUCCESS` → 저장된 검출 7개 |
| 같은 사진 → 같은 검출 수 | ✅ 일치 |

- ② AI 서버가 돌려준 검출 7개와 ⑥ Django 가 저장한 검출 7개는 `class_id` · `confidence` · `bbox` 가 **값까지 같다** — AI JSON 이 바뀌지 않고 DB 까지 그대로 넘어갔다.
- ⑥ 의 `decision: "NG"` 는 **오류가 아니라 판정 결과**다 (이 사진에는 나뭇잎·종이 · 플라스틱 · 나뭇가지가 섞여 있음). 통신 오류는 `FAILED` (Job) 와 `AI_SERVER_UNAVAILABLE` · `AI_TIMEOUT` · `AI_BAD_RESPONSE` 코드로 따로 기록되며 NG/OK 로 저장되지 않는다 (`docs/06` 1-2).
- 다시 실행: 컬렉션 `00 시연 흐름` · `E Edge AI 서버` 폴더, 또는 이 문서의 curl 명령 (토큰은 A-02 응답의 `access`).

## Insomnia 화면 (같은 흐름, 2026-12-15 14:37~14:41)

같은 사진을 Insomnia 컬렉션으로 실행한 화면은 [`docs/06` 1-7](../../06_실행검증및연결도.md#1-7-ai-추론-데이터-전달-증빙--insomnia-화면-2026-12-15) 에 모았다.

- F-02 `GET :8001/health` → `200 OK`, `model_ready: true` · `exp050`, Tests 2/2 — [`01_f02_health.png`](../images/01_f02_health.png)
- F-01 `POST :8001/predict` (배추 사진) → `200 OK` 1.75s, `detections` 7개 JSON, Tests 3/3 — [`02_f01_predict_json.png`](../images/02_f01_predict_json.png)
- I-01 `POST /api/v1/inspections/` → `202 Accepted`, `job_id` 발급 · `PENDING` — [`05_i01_accept_202.png`](../images/05_i01_accept_202.png)
- I-05 `GET /api/v1/jobs/{job_id}/` → `200`, `SUCCESS` · `ai_http` 1595ms · `event_id` — [`06_i05_job_success.png`](../images/06_i05_job_success.png)
- I-02 `GET /api/v1/events/{event_id}/` → `200`, `decision: NG` · 검출 7개 (F-01 과 같은 값) — [`07_i02_event_detections.png`](../images/07_i02_event_detections.png)
- I-07 `GET /api/v1/events/{event_id}/image/` → `200 OK` 2.9MB, 저장된 사진 미리보기 — [`08_i07_image.png`](../images/08_i07_image.png)

