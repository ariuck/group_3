"""smoke_test.py 테스트 — 가짜 API 서버로 PASS 와 FAIL 을 모두 확인한다."""
import contextlib
import io
import json
import threading
import unittest
import uuid
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import smoke_test


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def _send(self, code, body):
        data = json.dumps(body).encode()
        self.send_response(code)
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def do_POST(self):
        self.rfile.read(int(self.headers["Content-Length"]))
        if self.path == "/api/v1/auth/login/":
            return self._send(200, {"access": "tok"})
        mode = self.server.mode
        delay = int(self.headers.get("X-Experiment-Delay-Ms") or 0)
        failed = self.headers.get("X-Experiment-Force-Error") == "1"
        if mode == "disabled" and (delay or failed):
            return self._send(400, {"code": "EXPERIMENT_DISABLED"})
        job_id = str(uuid.uuid4())
        error = "AI_SERVER_UNAVAILABLE: x" if mode == "ai_down" else "AI_SERVER_ERROR: x"
        if mode == "ai_down":
            failed = True
        self.server.jobs[job_id] = {
            "id": job_id, "status": "FAILED" if failed else "SUCCESS", "error_message": error if failed else "",
            "event_id": None if failed or mode == "not_saved" else f"EV-{job_id}",
            "durations_ms": {"ai_http": 500 + (0 if mode == "delay_ignored" else delay)},
        }
        self._send(202, {"job_id": job_id})

    def do_GET(self):
        if self.path == "/health":
            return self._send(200, {"model_ready": self.server.mode != "not_ready"})
        key = self.path.rstrip("/").split("/")[-1]
        if "/events/" in self.path:
            return self._send(200, {"job_id": key.removeprefix("EV-"), "decision": "OK"})
        self._send(200, self.server.jobs[key])


class SmokeTest(unittest.TestCase):
    def run_script(self, mode="ok"):
        server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        server.mode, server.jobs = mode, {}
        threading.Thread(target=server.serve_forever, daemon=True).start()
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        url = f"http://127.0.0.1:{server.server_port}"
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            code = smoke_test.main(["--base-url", url, "--ai-url", url, "--username", "u", "--password", "p"])
        return code, out.getvalue()

    def test_all_pass(self):
        code, out = self.run_script()
        self.assertEqual(code, 0, out)
        self.assertIn("3/3 PASS", out)

    def test_problems_are_reported(self):
        for mode, passed, message in (
            ("disabled", 1, "AI_ALLOW_EXPERIMENT_OPTIONS=1"),
            ("ai_down", 0, "실패 원인이 강제 오류가 아님"),
            ("not_saved", 1, "판정 결과가 저장되지 않음"),
            ("delay_ignored", 2, "지연 2000ms 가 적용되지 않음"),
        ):
            with self.subTest(mode):
                code, out = self.run_script(mode)
                self.assertEqual(code, 1, out)
                self.assertIn(f"{passed}/3 PASS", out)
                self.assertIn(message, out)

    def test_model_not_ready_stops_early(self):
        code, out = self.run_script("not_ready")
        self.assertEqual(code, 1)
        self.assertNotIn("정상 추론", out)


if __name__ == "__main__":
    unittest.main()
