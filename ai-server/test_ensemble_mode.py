"""조합 검출기 모드(AI_ENSEMBLE_CONFIG) 테스트 — 실제 Weight 없이 가짜 검출기로 응답 형식을 확인한다."""
import unittest
from pathlib import Path
from unittest.mock import patch

import cv2
import numpy as np
from fastapi.testclient import TestClient

import main


class FakeDetector:
    def predict(self, img):
        return [
            {"class_id": 0, "class_name": "leaf_paper", "confidence": 0.4, "box": [0.0, 0.0, 320.0, 160.0]},
            {"class_id": 5, "class_name": "disease_browning", "confidence": 0.6, "box": [160.0, 80.0, 320.0, 320.0]},
        ]


class EnsembleModeTests(unittest.TestCase):
    def setUp(self):
        p = patch.object(main, "state", main.ModelState())
        p.start()
        self.addCleanup(p.stop)
        self.client = TestClient(main.app)   # with 를 쓰지 않으면 lifespan(모델 로딩)이 돌지 않는다

    def test_response_keeps_the_api_format(self):
        s = main.state
        s.model, s.ensemble, s.ready, s.version = FakeDetector(), True, True, "ens_test"
        png = cv2.imencode(".png", np.full((320, 640, 3), 140, np.uint8))[1].tobytes()
        r = self.client.post("/predict", files={"file": ("a.png", png, "image/png")})
        self.assertEqual(r.status_code, 200, r.text)
        body = r.json()
        self.assertEqual((body["model_key"], body["model_version"]), (main.MODEL_KEY, "ens_test"))
        self.assertEqual([d["class_id"] for d in body["detections"]], [5, 0])   # 신뢰도 높은 순
        self.assertEqual(body["detections"][0], {"class_id": 5, "class_name": "disease_browning", "confidence": 0.6,
                                                 "bbox": [0.25, 0.25, 0.5, 1.0]})
        self.assertEqual(self.client.get("/health").json()["model_version"], "ens_test")

    def test_missing_config_is_503_not_the_single_model(self):
        with patch.object(main, "ENSEMBLE_CONFIG", str(Path("/없는/폴더/configs/x.yaml"))), self.assertLogs("ai-server", "ERROR"):
            main.state.load()
        self.assertFalse(main.state.ready)
        self.assertEqual(self.client.get("/health").status_code, 503)


if __name__ == "__main__":
    unittest.main()
