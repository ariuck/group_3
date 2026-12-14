"""FastAPI AI 추론 서버 내부 HTTP 호출 클라이언트 (표준 라이브러리 urllib 사용)."""
import json
import logging
import time
import urllib.error
import urllib.request
import uuid

from django.conf import settings

from .pipeline_log import log_event

logger = logging.getLogger("kimchi.ai_client")


class AIServerError(Exception):
    def __init__(self, code: str, message: str):
        super().__init__(message)
        self.code = code
        self.message = message


VALID_CLASS_IDS = range(0, 7)   # 학습 클래스 0~6 (DetectionClass 와 동일)


def _is_number(value):
    return isinstance(value, (int, float)) and not isinstance(value, bool)


def validate_predict_response(data):
    """FastAPI /predict 응답이 04_API명세서 F-01 형식인지 확인한다. 틀리면 AI_BAD_RESPONSE.

    잘못된 값이 판정·DB 저장까지 내려가 500 오류나 RUNNING 상태로 멈추는 것을 막는다.
    반환: (detections, details, model_ref) — model_ref 는 {"model_key", "model_version"}: 실제로 추론한 모델.
    """
    def bad(reason):
        raise AIServerError("AI_BAD_RESPONSE", f"FastAPI 응답 형식 오류: {reason}")

    if not isinstance(data, dict):
        bad("JSON 객체가 아님")
    model_ref = {}
    for key in ("model_key", "model_version"):
        value = data.get(key)
        if not isinstance(value, str) or not value.strip():
            bad(f"{key}={value!r} (모델 정보 없음)")
        model_ref[key] = value.strip()
    detections = data.get("detections")
    details = data.get("details", {})
    if not isinstance(detections, list):
        bad("detections 가 목록이 아님")
    if not isinstance(details, dict):
        bad("details 가 객체가 아님")

    for i, d in enumerate(detections):
        if not isinstance(d, dict):
            bad(f"detections[{i}] 가 객체가 아님")
        cls_id, conf, bbox = d.get("class_id"), d.get("confidence"), d.get("bbox")
        if not isinstance(cls_id, int) or isinstance(cls_id, bool) or cls_id not in VALID_CLASS_IDS:
            bad(f"detections[{i}].class_id={cls_id!r} (0~6 정수 아님)")
        if not _is_number(conf) or not 0.0 <= conf <= 1.0:
            bad(f"detections[{i}].confidence={conf!r} (0~1 아님)")
        if (
            not isinstance(bbox, list)
            or len(bbox) != 4
            or not all(_is_number(v) and 0.0 <= v <= 1.0 for v in bbox)
            or bbox[0] > bbox[2]
            or bbox[1] > bbox[3]
        ):
            bad(f"detections[{i}].bbox={bbox!r} (0~1 비율 [x1, y1, x2, y2] 아님)")
    return detections, details, model_ref


def _encode_multipart(filename: str, content_type: str, file_bytes: bytes):
    boundary = f"----KimchiBoundary{uuid.uuid4().hex}"
    filename = filename.replace('"', "").replace("\r", "").replace("\n", "")
    body = (
        f"--{boundary}\r\n"
        f'Content-Disposition: form-data; name="file"; filename="{filename}"\r\n'
        f"Content-Type: {content_type}\r\n\r\n"
    ).encode("utf-8") + file_bytes + f"\r\n--{boundary}--\r\n".encode("utf-8")
    return boundary, body


def call_fastapi_predict(
    file_bytes: bytes,
    filename: str = "image.jpg",
    content_type: str = "image/jpeg",
    job_id: str = "",
):
    """FastAPI POST /predict 를 동기 호출하여 (detections, details, ai_http_ms, model_ref)를 반환한다."""
    base_url = getattr(settings, "AI_SERVER_URL", "http://127.0.0.1:8001").rstrip("/")
    timeout = float(getattr(settings, "AI_SERVER_TIMEOUT", 10.0))
    url = f"{base_url}/predict"

    boundary, body = _encode_multipart(filename, content_type, file_bytes)
    req = urllib.request.Request(
        url,
        data=body,
        method="POST",
        # FastAPI 로그에도 같은 job_id 가 찍히도록 헤더로 넘긴다 (추론 결과에는 영향 없음)
        headers={"Content-Type": f"multipart/form-data; boundary={boundary}", "X-Job-ID": str(job_id)},
    )

    log_event(logger, "fastapi.request", job_id=job_id, url=url, bytes=len(file_bytes))
    t0 = time.perf_counter()
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            raw = resp.read().decode("utf-8")
            data = json.loads(raw)
    except urllib.error.HTTPError as exc:
        detail = ""
        try:
            err_body = json.loads(exc.read().decode("utf-8"))
            detail = err_body.get("detail") or str(err_body)
        except Exception:
            detail = str(exc)
        if exc.code in (400, 413, 422):
            code = "AI_INVALID_IMAGE"
        elif exc.code == 503:
            code = "AI_MODEL_NOT_READY"
        else:
            code = "AI_SERVER_ERROR"
        logger.warning("FastAPI HTTP 오류: job_id=%s status=%d detail=%s", job_id, exc.code, detail)
        raise AIServerError(code, f"FastAPI HTTP {exc.code}: {detail}")
    except TimeoutError:
        logger.warning("FastAPI 타임아웃: job_id=%s timeout=%ss", job_id, timeout)
        raise AIServerError("AI_TIMEOUT", f"FastAPI 응답 시간 초과 ({timeout}s)")
    except urllib.error.URLError as exc:
        if isinstance(exc.reason, TimeoutError):
            logger.warning("FastAPI 타임아웃: job_id=%s timeout=%ss", job_id, timeout)
            raise AIServerError("AI_TIMEOUT", f"FastAPI 응답 시간 초과 ({timeout}s)")
        logger.warning("FastAPI 연결 실패: job_id=%s reason=%s", job_id, exc.reason)
        raise AIServerError("AI_SERVER_UNAVAILABLE", f"FastAPI 연결 실패: {exc.reason}")
    except ValueError as exc:   # JSON 이 아닌 응답 (JSONDecodeError · UnicodeDecodeError)
        logger.warning("FastAPI 응답 형식 오류: job_id=%s error=%s", job_id, exc)
        raise AIServerError("AI_BAD_RESPONSE", f"FastAPI 응답이 JSON 이 아닙니다: {exc}")
    except Exception as exc:
        logger.exception("FastAPI 호출 중 예외: job_id=%s", job_id)
        raise AIServerError("AI_SERVER_ERROR", f"FastAPI 호출 오류: {exc}")

    ai_http_ms = round((time.perf_counter() - t0) * 1000.0, 1)
    detections, details, model_ref = validate_predict_response(data)
    log_event(
        logger, "fastapi.response", job_id=job_id, http_status=200, detections=len(detections),
        ai_http_ms=ai_http_ms, inference_ms=details.get("inference_ms"),
        model=f"{model_ref['model_key']}:{model_ref['model_version']}",
    )
    return detections, details, ai_http_ms, model_ref
