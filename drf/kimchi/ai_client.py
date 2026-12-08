"""7회차 FastAPI AI 추론 서버 내부 HTTP 호출 클라이언트 (표준 라이브러리 urllib 사용)."""
import json
import logging
import time
import urllib.error
import urllib.request
import uuid

from django.conf import settings

logger = logging.getLogger("kimchi.ai_client")


class AIServerError(Exception):
    def __init__(self, code: str, message: str):
        super().__init__(message)
        self.code = code
        self.message = message


def _encode_multipart(filename: str, content_type: str, file_bytes: bytes):
    boundary = f"----KimchiBoundary{uuid.uuid4().hex}"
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
    """FastAPI POST /predict 를 동기 호출하여 (detections, details, ai_http_ms)를 반환한다."""
    base_url = getattr(settings, "AI_SERVER_URL", "http://127.0.0.1:8001").rstrip("/")
    timeout = float(getattr(settings, "AI_SERVER_TIMEOUT", 10.0))
    url = f"{base_url}/predict"

    boundary, body = _encode_multipart(filename, content_type, file_bytes)
    req = urllib.request.Request(
        url,
        data=body,
        method="POST",
        headers={"Content-Type": f"multipart/form-data; boundary={boundary}"},
    )

    logger.info("FastAPI 추론 요청: job_id=%s url=%s file=%s bytes=%d", job_id, url, filename, len(file_bytes))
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
        code = "AI_INVALID_IMAGE" if exc.code in (400, 422) else "AI_SERVER_ERROR"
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
    except Exception as exc:
        logger.exception("FastAPI 호출 중 예외: job_id=%s", job_id)
        raise AIServerError("AI_SERVER_ERROR", f"FastAPI 호출 오류: {exc}")

    ai_http_ms = round((time.perf_counter() - t0) * 1000.0, 1)
    detections = data.get("detections") or []
    details = data.get("details") or {}
    logger.info(
        "FastAPI 추론 응답: job_id=%s detections=%d ai_http_ms=%.1f",
        job_id,
        len(detections),
        ai_http_ms,
    )
    return detections, details, ai_http_ms
