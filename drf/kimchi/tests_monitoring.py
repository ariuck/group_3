"""12-5 Prometheus 모니터링 계측 엔드포인트(/metrics · /pipeline-metrics) 및 미들웨어 테스트."""
from unittest.mock import MagicMock, patch

from django.test import TestCase


class MonitoringMetricsTest(TestCase):
    def test_django_metrics_endpoint_exposes_http_counter(self):
        res = self.client.get("/metrics")
        self.assertEqual(res.status_code, 200)
        self.assertIn("text/plain", res["Content-Type"])
        self.assertIn("lab_http_requests_total", res.content.decode("utf-8"))

    def test_metrics_precreates_accepted_and_rejected_counters(self):
        # 접수(202) · 접수 거절(503) 카운터는 요청 전에도 노출돼야 첫 503 도 검사 실패율 알림의 rate() 에 잡힌다
        body = self.client.get("/metrics").content.decode("utf-8")
        for status_code in ("202", "503"):
            self.assertIn(
                f'lab_http_requests_total{{method="POST",route="/api/v1/inspections/",status="{status_code}"}}', body
            )

    def test_pipeline_metrics_returns_redis_queue_depth(self):
        fake_redis = MagicMock()
        fake_redis.__enter__.return_value = fake_redis
        fake_redis.llen.return_value = 7
        with patch("kimchi.pipeline_metrics.Redis.from_url", return_value=fake_redis):
            res = self.client.get("/pipeline-metrics")
        self.assertEqual(res.status_code, 200)
        body = res.content.decode("utf-8")
        self.assertIn("lab_redis_queue_depth 7.0", body)

    def test_pipeline_metrics_returns_503_when_redis_unavailable(self):
        with patch("kimchi.pipeline_metrics.Redis.from_url", side_effect=ConnectionError("down")):
            res = self.client.get("/pipeline-metrics")
        self.assertEqual(res.status_code, 503)

    def test_http_metrics_middleware_tracks_inspection_post_status(self):
        # 비인증 POST /api/v1/inspections/ -> 401 도 상태별 카운터에 기록된다
        res = self.client.post("/api/v1/inspections/")
        self.assertEqual(res.status_code, 401)
        metrics_body = self.client.get("/metrics").content.decode("utf-8")
        self.assertIn('status="401"', metrics_body)
