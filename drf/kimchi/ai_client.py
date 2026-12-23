"""FastAPI AI 추론 서버 내부 HTTP 호출 클라이언트 (표준 라이브러리 urllib 사용)."""
import http.client
import json
import logging
import time
import urllib.error
import urllib.request
import uuid

from django.conf import settings

from .experiment import experiment_headers
from .pipeline_log import log_event, ms_since

logger = logging.getLogger("kimchi.ai_client")


def _log_fastapi_error(job_id, code, t0, level=logging.WARNING, exc_info=False, **fields):
    """FastAPI 호출 실패를 event=fastapi.error 한 줄로 남긴다.

    code 는 Job 에 저장되는 error_code 와 같은 값이라, 로그와 DB(검사 이력)를 같은 이름으로 찾을 수 있다.
    서버가 돌려준 detail 은 한 줄 · 200자로 줄여 key=value 형식이 깨지지 않게 한다.
    """
    for key, value in fields.items():
        if isinstance(value, str):
            fields[key] = " ".join(value.split())[:200]
    log_event(logger, "fastapi.error", level, exc_info=exc_info, job_id=job_id, code=code,
              ai_http_ms=ms_since(t0), **fields)


class AIServerError(Exception):
    """retryable: 서버가 꺼졌거나 준비 중이라 잠시 뒤 다시 보내면 될 오류 (Worker 의 자동 재시도 대상).

    시간 초과는 넣지 않는다. 서버가 밀려서 나는 오류라 다시 보내면 더 밀린다.
    """

    def __init__(self, code: str, message: str, retryable: bool = False):
        super().__init__(message)
        self.code = code
        self.message = message
        self.retryable = retryable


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
    experiment: dict | None = None,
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
        headers={
            "Content-Type": f"multipart/form-data; boundary={boundary}",
            "X-Job-ID": str(job_id),
            **experiment_headers(experiment),
        },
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
        _log_fastapi_error(job_id, code, t0, http_status=exc.code, detail=detail)
        raise AIServerError(code, f"FastAPI HTTP {exc.code}: {detail}", retryable=exc.code == 503)
    except TimeoutError:
        _log_fastapi_error(job_id, "AI_TIMEOUT", t0, timeout_s=timeout)
        raise AIServerError("AI_TIMEOUT", f"FastAPI 응답 시간 초과 ({timeout}s)")
    except urllib.error.URLError as exc:
        if isinstance(exc.reason, TimeoutError):
            _log_fastapi_error(job_id, "AI_TIMEOUT", t0, timeout_s=timeout)
            raise AIServerError("AI_TIMEOUT", f"FastAPI 응답 시간 초과 ({timeout}s)")
        _log_fastapi_error(job_id, "AI_SERVER_UNAVAILABLE", t0, reason=str(exc.reason))
        raise AIServerError("AI_SERVER_UNAVAILABLE", f"FastAPI 연결 실패: {exc.reason}", retryable=True)
    except (ConnectionError, http.client.IncompleteRead) as exc:   # 추론 도중 서버가 꺼져 응답이 끊김
        _log_fastapi_error(job_id, "AI_SERVER_UNAVAILABLE", t0, reason=str(exc))
        raise AIServerError("AI_SERVER_UNAVAILABLE", f"FastAPI 연결 끊김: {exc}", retryable=True)
    except ValueError as exc:   # JSON 이 아닌 응답 (JSONDecodeError · UnicodeDecodeError)
        _log_fastapi_error(job_id, "AI_BAD_RESPONSE", t0, detail=str(exc))
        raise AIServerError("AI_BAD_RESPONSE", f"FastAPI 응답이 JSON 이 아닙니다: {exc}")
    except Exception as exc:
        _log_fastapi_error(job_id, "AI_SERVER_ERROR", t0, logging.ERROR, exc_info=True, detail=f"{type(exc).__name__}: {exc}")
        raise AIServerError("AI_SERVER_ERROR", f"FastAPI 호출 오류: {exc}")

    ai_http_ms = round((time.perf_counter() - t0) * 1000.0, 1)
    detections, details, model_ref = validate_predict_response(data)
    log_event(
        logger, "fastapi.response", job_id=job_id, http_status=200, detections=len(detections),
        ai_http_ms=ai_http_ms, inference_ms=details.get("inference_ms"),
        model=f"{model_ref['model_key']}:{model_ref['model_version']}",
    )
    return detections, details, ai_http_ms, model_ref
