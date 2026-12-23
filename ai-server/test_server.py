"""STEP 02~03 FastAPI ai-server 단독 검증 스크립트 (/health, /predict 정상·오류)."""
import cv2
import numpy as np
from fastapi.testclient import TestClient
from unittest.mock import patch

from main import app, state
from image_validation import ImageDimensionsTooLarge


def make_test_png_bytes() -> bytes:
    img = np.full((640, 640, 3), 140, dtype=np.uint8)
    cv2.rectangle(img, (100, 100), (300, 300), (60, 180, 90), -1)
    ok, buf = cv2.imencode(".png", img)
    assert ok
    return buf.tobytes()


def run_tests():
    with TestClient(app) as client:
        # 1. STEP 02: /health 모델 로딩 확인
        r_health = client.get("/health")
        assert r_health.status_code == 200, f"health failed: {r_health.text}"
        h = r_health.json()
        assert h["status"] == "ok" and h["model_ready"] is True
        print(f"[PASS] GET /health -> model_ready={h['model_ready']} ({h['model_key']} {h['model_version']})")

        # 2. STEP 03: /predict 정상 이미지 추론 확인
        png_bytes = make_test_png_bytes()
        r_pred = client.post("/predict", files={"file": ("test_cabbage.png", png_bytes, "image/png")})
        assert r_pred.status_code == 200, f"predict failed: {r_pred.text}"
        p = r_pred.json()
        assert "detections" in p and "details" in p
        assert p["details"]["image_width"] == 640 and p["details"]["image_height"] == 640
        assert p["details"]["inference_ms"] >= 0
        print(
            f"[PASS] POST /predict (valid) -> detections={len(p['detections'])}, "
            f"inference_ms={p['details']['inference_ms']}, brightness={p['details']['mean_brightness']}"
        )

        # 3. STEP 03: /predict 손상된 파일 -> 400 오류 확인
        r_bad = client.post("/predict", files={"file": ("broken.txt", b"not-an-image", "text/plain")})
        assert r_bad.status_code == 400, f"expected 400, got {r_bad.status_code}"
        print(f"[PASS] POST /predict (invalid) -> HTTP {r_bad.status_code} ({r_bad.json()['detail']})")

        # 4. 파일 크기 제한은 이미지 디코딩 전에 413으로 거절
        with patch("main.MAX_UPLOAD_BYTES", 16):
            r_large = client.post("/predict", files={"file": ("large.bin", b"x" * 17, "application/octet-stream")})
        assert r_large.status_code == 413, f"expected 413 for oversize upload, got {r_large.status_code}"
        print("[PASS] POST /predict (oversize) -> HTTP 413")

        # 5. 해상도 초과 예외는 API 계층에서 413으로 매핑
        with patch("main.decode_uploaded_image", side_effect=ImageDimensionsTooLarge("too many pixels")):
            r_dimensions = client.post("/predict", files={"file": ("large.png", png_bytes, "image/png")})
        assert r_dimensions.status_code == 413, f"expected 413 for excessive dimensions, got {r_dimensions.status_code}"
        print("[PASS] POST /predict (excessive dimensions) -> HTTP 413")

        # 실험 옵션: 꺼져 있으면 403, 켜면 지연은 ai_delay 에 기록되고 강제 오류는 추론 없이 500
        exp = {"X-Experiment-Delay-Ms": "50", "X-Experiment-Force-Error": "1"}
        png_file = {"file": ("test_cabbage.png", png_bytes, "image/png")}
        assert client.post("/predict", files=png_file, headers=exp).status_code == 403
        with patch("main.ALLOW_EXPERIMENT_OPTIONS", True), patch("main.time.sleep") as mock_sleep, \
                patch.object(state, "detect", side_effect=AssertionError("추론하면 안 됨")):
            assert client.post("/predict", files=png_file, headers=exp).status_code == 500
            mock_sleep.assert_called_once_with(0.05)
            too_long = client.post("/predict", files=png_file, headers={"X-Experiment-Delay-Ms": "5001"})
            assert too_long.status_code == 422
        print("[PASS] POST /predict (experiment options) -> 403 / 500 / 422")

        # 6. 12-5: /metrics (M05 ai_pipeline) 노출 확인
        r_met = client.get("/metrics")
        assert r_met.status_code == 200, f"metrics failed: {r_met.text}"
        assert "lab_stage_duration_seconds_count" in r_met.text
        assert 'stage="ai_pipeline"' in r_met.text
        print("[PASS] GET /metrics -> lab_stage_duration_seconds(ai_pipeline) exposed")


if __name__ == "__main__":
    run_tests()
