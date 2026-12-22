"""load_test_monitoring.py 테스트 — 가짜 API 서버에 실제로 요청을 보내 확인한다.

실행: python3 -m unittest discover -s scripts -p "test_*.py"
"""
import contextlib
import io
import json
import tempfile
import threading
import time
import unittest
import uuid
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import load_test_monitoring as lt


class FakeApi(ThreadingHTTPServer):
    def __init__(self, finish=True, reject=False):
        super().__init__(("127.0.0.1", 0), Handler)
        self.finish, self.reject = finish, reject
        self.lock = threading.Lock()
        self.active = self.max_active = 0
        self.posts, self.jobs = [], {}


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
        s = self.server
        body = self.rfile.read(int(self.headers["Content-Length"]))
        if self.path == "/api/v1/auth/login/":
            return self._send(200, {"access": "tok"})
        with s.lock:
            s.active += 1
            s.max_active = max(s.max_active, s.active)
        time.sleep(0.05)
        failed = self.headers.get("X-Experiment-Force-Error") == "1"
        job_id = str(uuid.uuid4())
        with s.lock:
            s.active -= 1
            s.posts.append((self.headers.get("X-Experiment-Delay-Ms"), failed, body))
            s.jobs[job_id] = "FAILED" if failed else "SUCCESS"
        if s.reject:
            return self._send(400, {"code": "EXPERIMENT_DISABLED", "message": "x"})
        self._send(202, {"job_id": job_id, "status": "PENDING"})

    def do_GET(self):
        status = self.server.jobs[self.path.split("/")[-2]] if self.server.finish else "RUNNING"
        self._send(200, {"status": status, "error_message": "AI_SERVER_ERROR: x" if status == "FAILED" else ""})


class LoadTestScriptTest(unittest.TestCase):
    def run_script(self, *options, **server_options):
        server = FakeApi(**server_options)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            code = lt.main(["--base-url", f"http://127.0.0.1:{server.server_port}", "--username", "u",
                            "--password", "p", *options])
        return code, out.getvalue(), server

    def test_accept_only_by_default(self):
        code, out, server = self.run_script("--count", "3")
        self.assertEqual(code, 0)
        self.assertIn("접수(202): 3/3", out)
        self.assertNotIn("처리 결과", out)
        self.assertEqual({p[0] for p in server.posts}, {None})   # 옵션을 안 쓰면 실험 헤더도 없다
        self.assertEqual(server.max_active, 1)

    def test_concurrency_is_limited(self):
        _, _, server = self.run_script("--count", "12", "--concurrency", "4")
        self.assertGreater(server.max_active, 1)
        self.assertLessEqual(server.max_active, 4)

    def test_delay_error_and_wait(self):
        code, out, server = self.run_script("--count", "30", "--concurrency", "4", "--delay-ms", "2000",
                                            "--error-rate", "0.3", "--seed", "1", "--wait-seconds", "10")
        failed = sum(lt.pick_errors(30, 0.3, 1))
        self.assertTrue(0 < failed < 30)
        self.assertEqual({p[0] for p in server.posts}, {"2000"})
        self.assertEqual(sum(p[1] for p in server.posts), failed)
        self.assertIn(f"성공 {30 - failed} · 작업 실패 {failed} · 미완료 0", out)
        self.assertIn(f"AI_SERVER_ERROR {failed}건", out)
        self.assertEqual(code, 0)

    def test_unfinished_and_rejected_return_1(self):
        code, out, _ = self.run_script("--count", "2", "--wait-seconds", "1", finish=False)
        self.assertEqual(code, 1)
        self.assertIn("미완료 2", out)
        code, out, _ = self.run_script("--count", "2", "--delay-ms", "100", reject=True)
        self.assertEqual(code, 1)
        self.assertIn("HTTP 400 EXPERIMENT_DISABLED 2건", out)

    def test_image_folder_is_used_in_turn(self):
        with tempfile.TemporaryDirectory() as d:
            for name in ("a.jpg", "b.PNG", "memo.txt"):
                (Path(d) / name).write_bytes(f"<{name}>".encode())
            _, _, server = self.run_script("--count", "4", "--image", d)
        bodies = b"".join(p[2] for p in server.posts)
        self.assertEqual((bodies.count(b"<a.jpg>"), bodies.count(b"<b.PNG>"), bodies.count(b"memo")), (2, 2, 0))

    def test_bad_arguments(self):
        for bad in (["--count", "0"], ["--error-rate", "1.5"], ["--delay-ms", "6000"], ["--image", "/no/such"]):
            with self.assertRaises(SystemExit), contextlib.redirect_stderr(io.StringIO()):
                lt.parse_args(["--username", "u", "--password", "p", *bad])


if __name__ == "__main__":
    unittest.main()
