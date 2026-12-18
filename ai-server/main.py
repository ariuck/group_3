"""FastAPI 배추 이물검출 AI 서빙 서버 (순수 추론 · 이미지 품질 지표 전담).

실행:
    cd ai-server
    uvicorn main:app --host 127.0.0.1 --port 8001
"""
import logging
import os
import threading
import time
from contextlib import asynccontextmanager
from pathlib import Path

import cv2
import numpy as np
from fastapi import FastAPI, File, Header, HTTPException, UploadFile
from fastapi.responses import JSONResponse, Response
from prometheus_client import CONTENT_TYPE_LATEST, generate_latest
from metrics import STAGE
from image_validation import ImageDimensionsTooLarge, ImageValidationError, decode_uploaded_image
from ultralytics import YOLO

logging.basicConfig(level=logging.INFO, format="[%(asctime)s] %(levelname)s %(message)s")
logger = logging.getLogger("ai-server")

BASE_DIR = Path(__file__).resolve().parent
DEFAULT_WEIGHT = BASE_DIR / "models" / "best.pt"
FALLBACK_WEIGHT = BASE_DIR.parent / "ai" / "subject8" / "models" / "final" / "final_best.pt"

MODEL_KEY = os.environ.get("AI_MODEL_KEY", "yolo11s_cabbage")
MODEL_VERSION = os.environ.get("AI_MODEL_VERSION", "exp050")
CONF_THRESHOLD = float(os.environ.get("AI_CONF", "0.25"))
# 최종 모델(exp050) 학습·평가 조건과 같은 입력 크기 (ai/subject8/reports/final_model_selection.md)
IMGSZ = int(os.environ.get("AI_IMGSZ", "2240"))
# 12-5 실험 C · 12-6 알림 검증용 인위적 지연(초). 평소 0 (미적용)
SIMULATE_DELAY_SECONDS = max(0.0, min(30.0, float(os.environ.get("AI_SIMULATE_DELAY_SECONDS", "0"))))
MAX_UPLOAD_BYTES = 20 * 1024 * 1024  # HTTP 업로드 크기 제한
# 흐림 점수는 가로 1280 으로 줄인 흑백 이미지에서 계산한다.
# 원본(4848×2704)에서는 선명한 사진도 24~29 로 낮게 나와 Django 판정 기준(50)에 모두 걸리기 때문.
QUALITY_WIDTH = 1280


def quality_metrics(img):
    """이미지 품질 지표 (mean_brightness: 원본 흑백 평균, blur_score: 가로 1280 축소 후 Laplacian 분산)."""
    gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
    mean_brightness = round(float(gray.mean()), 2)
    h, w = gray.shape[:2]
    if w > QUALITY_WIDTH:
        gray = cv2.resize(gray, (QUALITY_WIDTH, round(h * QUALITY_WIDTH / w)), interpolation=cv2.INTER_AREA)
    blur_score = round(float(cv2.Laplacian(gray, cv2.CV_64F).var()), 2)
    return mean_brightness, blur_score

# 학습 기준 클래스 ID·이름 유지 (임의 변경 금지)
CLASS_NAMES = {
    0: "leaf_paper",
    1: "plastic_stone_metal",
    2: "branch",
    3: "insect",
    4: "rubber_glove_unused",
    5: "disease_browning",
    6: "green_onion_pepper",
}


class ModelState:
    def __init__(self):
        self.model = None
        self.weight_path = None
        self.ready = False
        self.error = ""
        self.lock = threading.Lock()

    def load(self):
        env_path = os.environ.get("AI_WEIGHT_PATH")
        candidates = [Path(env_path)] if env_path else [DEFAULT_WEIGHT, FALLBACK_WEIGHT]
        chosen = next((p for p in candidates if p and p.exists()), None)
        if chosen is None:
            self.ready = False
            self.error = f"모델 가중치 파일을 찾을 수 없습니다: {candidates}"
            logger.error(self.error)
            return
        try:
            logger.info("YOLO 모델 로딩 시작: %s", chosen)
            self.model = YOLO(str(chosen))
            # 예열: 첫 요청이 GPU 초기화 때문에 Django timeout(10초)을 넘지 않도록 미리 한 번 예측
            self.model.predict(np.zeros((IMGSZ, IMGSZ, 3), np.uint8), imgsz=IMGSZ, verbose=False)
            self.weight_path = str(chosen)
            self.ready = True
            self.error = ""
            logger.info("YOLO 모델 로딩 완료 (%s %s)", MODEL_KEY, MODEL_VERSION)
        except Exception as exc:
            self.ready = False
            self.error = str(exc)
            logger.exception("YOLO 모델 로딩 실패")


state = ModelState()


@asynccontextmanager
async def lifespan(_app: FastAPI):
    state.load()
    yield


app = FastAPI(
    title="김치워리어 AI 추론 서버",
    version="1.0.0",
    lifespan=lifespan,
)


@app.get("/metrics")
def metrics():
    return Response(content=generate_latest(), media_type=CONTENT_TYPE_LATEST)


@app.get("/health")
def health():
    if not state.ready or state.model is None:
        return JSONResponse(
            status_code=503,
            content={
                "status": "unavailable",
                "model_ready": False,
                "error": state.error or "모델이 아직 준비되지 않았습니다.",
            },
        )
    return {
        "status": "ok",
        "model_ready": True,
        "model_key": MODEL_KEY,
        "model_version": MODEL_VERSION,
        "weight_path": state.weight_path,
        "imgsz": IMGSZ,
        "conf": CONF_THRESHOLD,
        "classes": {str(k): v for k, v in CLASS_NAMES.items()},
    }


@app.post("/predict")
def predict(file: UploadFile = File(...), x_job_id: str | None = Header(default=None)):
    # async def 가 아닌 일반 def: FastAPI 가 스레드풀에서 실행한다.
    # 이미지 디코딩·YOLO 추론은 수 초 동안 CPU/GPU 를 붙잡는 동기 작업이라, async def 안에서 돌리면
    # 이벤트 루프가 멈춰 그동안 /health 등 다른 요청이 전혀 처리되지 않는다. 추론 동시 실행은 state.lock 이 막는다.
    # Django 가 보낸 X-Job-ID 헤더를 로그에만 남긴다 (같은 검사를 Django · Worker 로그와 잇기 위함).
    job_id = (x_job_id or "-")[:64]
    t_recv = time.perf_counter()
    logger.info("event=predict.received job_id=%s", job_id)
    if not state.ready or state.model is None:
        raise HTTPException(status_code=503, detail="AI 모델이 준비되지 않았습니다.")

    raw = file.file.read(MAX_UPLOAD_BYTES + 1)
    if not raw:
        raise HTTPException(status_code=400, detail="빈 파일입니다.")
    if len(raw) > MAX_UPLOAD_BYTES:
        raise HTTPException(status_code=413, detail="이미지 파일이 20MB를 초과합니다.")

    try:
        img = decode_uploaded_image(raw)
    except ImageDimensionsTooLarge as exc:
        raise HTTPException(status_code=413, detail=str(exc)) from exc
    except ImageValidationError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    height, width = img.shape[:2]
    mean_brightness, blur_score = quality_metrics(img)

    if SIMULATE_DELAY_SECONDS > 0:
        d0 = time.perf_counter()
        time.sleep(SIMULATE_DELAY_SECONDS)
        STAGE.labels("ai_delay").observe(time.perf_counter() - d0)

    t0 = time.perf_counter()
    try:
        with state.lock:
            results = state.model.predict(
                source=img,
                imgsz=IMGSZ,
                conf=CONF_THRESHOLD,
                verbose=False,
            )
    except Exception as exc:
        logger.exception("YOLO 추론 오류")
        raise HTTPException(status_code=500, detail=f"추론 실행 중 오류 발생: {exc}")

    inference_s = time.perf_counter() - t0
    STAGE.labels("ai_pipeline").observe(inference_s)
    inference_ms = round(inference_s * 1000.0, 2)

    detections = []
    if results:
        boxes = results[0].boxes
        if boxes is not None and len(boxes) > 0:
            for box in boxes:
                cls_id = int(box.cls.item())
                conf = round(float(box.conf.item()), 4)
                x1, y1, x2, y2 = box.xyxyn[0].tolist()
                detections.append(
                    {
                        "class_id": cls_id,
                        "class_name": CLASS_NAMES.get(cls_id, str(cls_id)),
                        "confidence": conf,
                        "bbox": [
                            round(max(0.0, min(1.0, float(x1))), 4),
                            round(max(0.0, min(1.0, float(y1))), 4),
                            round(max(0.0, min(1.0, float(x2))), 4),
                            round(max(0.0, min(1.0, float(y2))), 4),
                        ],
                    }
                )

    logger.info(
        "event=predict.done job_id=%s size=%dx%d detections=%d inference_ms=%.1f predict_ms=%.1f",
        job_id,
        width,
        height,
        len(detections),
        inference_ms,
        (time.perf_counter() - t_recv) * 1000.0,
    )

    return {
        "model_key": MODEL_KEY,
        "model_version": MODEL_VERSION,
        "detections": detections,
        "details": {
            "image_width": width,
            "image_height": height,
            "inference_ms": inference_ms,
            "mean_brightness": mean_brightness,
            "blur_score": blur_score,
        },
    }
