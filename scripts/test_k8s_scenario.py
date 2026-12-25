"""k8s_scenario.py 의 K8 테스트 — 클러스터 없이 가짜 kubectl 로 PASS 와 FAIL 을 모두 확인한다."""
import contextlib
import io
import json
import threading
import time
import types
import unittest
from unittest import mock

import k8s_scenario as sc
import load_test_monitoring as load


class FakeCluster:
    """AI Pod 수 · HPA · 실험 옵션만 흉내 낸다. 검사 요청의 옵션은 실제 load_test_monitoring.py 로 해석한다."""

    def __init__(self, scales=True, heals=True, crashes=False, broken_send=False):
        self.scales, self.heals, self.crashes, self.broken_send = scales, heals, crashes, broken_send
        self.pods, self.made, self.restarts = [], 0, 0
        self.options, self.busy = False, False
        self.deleted, self.sent, self.pod_at_load = [], [], None
        self.recovered, self.lock, self.clock = threading.Event(), threading.RLock(), 0.0
        self.add()

    def add(self):
        self.made += 1
        self.pods.append(f"ai-{self.made}")

    def sleep(self, seconds):
        with self.lock:
            self.clock += seconds
        time.sleep(0.0005)

    def kubectl(self, *args, stdin=None, check=True):
        if args[0] == "exec":
            return self.load(args[args.index("--count"):])
        with self.lock:
            return self.answer(args)

    def answer(self, args):
        text = " ".join(args)
        if text.startswith("get pods") and "app=ai-server" in text:
            if "json" not in args:
                return "\n".join(self.pods)
            return json.dumps({"items": [{"metadata": {"name": p}, "status": {
                "conditions": [{"type": "Ready", "status": "True"}],
                "containerStatuses": [{"restartCount": self.restarts}]}} for p in self.pods]})
        if text.startswith("get pods"):
            return json.dumps({"items": [{"metadata": {"name": "other"}, "status": {
                "conditions": [{"type": "Ready", "status": "True"}]}}]}) if "json" in args else "other"
        if text.startswith("get hpa"):
            want = 2 if self.busy and self.scales else 1
            if want == 2 and len(self.pods) == 1 and not self.deleted:
                self.add()
            if want == 1:
                del self.pods[1:]
            return json.dumps({"status": {"desiredReplicas": want, "currentMetrics": [
                {"resource": {"current": {"averageUtilization": 150 if self.busy else 5}}}]}})
        if text.startswith("get --raw"):
            return json.dumps({"data": {"result": [{"value": [0, "90"]}]}})
        if text.startswith("set env"):
            self.options = args[-1].endswith("=1")
            self.pods = []
            self.add()                                      # 설정을 바꾸면 Pod 가 새로 뜬다
        if text.startswith("delete pod"):
            self.pods.remove(args[2])
            self.deleted.append(args[2])
            if self.heals:
                self.add()
                self.recovered.set()
        return ""

    def load(self, options):
        if self.broken_send:
            return ""
        a = load.parse_args(["--username", "u", "--password", "p", *options])
        self.sent.append(a)
        failed = sum(load.pick_errors(a.count, a.error_rate, a.seed))
        if (a.delay_ms or a.error_rate) and not self.options:
            return ""                                       # 서버가 실험 옵션을 거절한 상황
        if failed and self.crashes:
            self.restarts += 1
        if a.count == 500:
            self.pod_at_load = self.pods[0]
            self.busy = True
            self.recovered.wait(5)
            time.sleep(0.05)                                # 복구를 확인할 때까지 부하 유지
            self.busy = False
            del self.pods[1:]
        return f"처리 결과: 성공 {a.count - failed} · 작업 실패 {failed} · 미완료 0 · 전체 200.00초"


class K8Test(unittest.TestCase):
    def run_k8(self, **kwargs):
        self.cluster = c = FakeCluster(**kwargs)
        self.addCleanup(c.recovered.set)
        fake_time = types.SimpleNamespace(sleep=c.sleep, monotonic=lambda: c.clock)
        with mock.patch.object(sc, "kubectl", c.kubectl), mock.patch.object(sc, "time", fake_time), \
                contextlib.redirect_stdout(io.StringIO()):
            return sc.k8()

    def test_pass(self):
        ok, summary = self.run_k8()
        self.assertTrue(ok, summary)
        bad, big = self.cluster.sent
        self.assertEqual((bad.count, bad.concurrency, bad.delay_ms, bad.error_rate), (30, 4, 2000, 0.3))
        self.assertEqual((big.count, big.interval, big.delay_ms, big.error_rate), (500, 0.33, 0, 0))
        self.assertEqual(self.cluster.deleted, [self.cluster.pod_at_load])   # 부하를 받던 Pod 를 지웠다
        self.assertFalse(self.cluster.options)

    def test_fail_when_error_restarts_server(self):
        self.assertFalse(self.run_k8(crashes=True)[0])

    def test_fail_when_not_scaled(self):
        with self.assertRaisesRegex(RuntimeError, "2개로 늘림"):
            self.run_k8(scales=False)

    def test_fail_when_not_recovered(self):
        with self.assertRaisesRegex(RuntimeError, "다시 AI 2개"):
            self.run_k8(heals=False)

    def test_options_turned_off_after_error(self):
        with self.assertRaises(RuntimeError):
            self.run_k8(broken_send=True)
        self.assertFalse(self.cluster.options)
        self.assertGreater(self.cluster.made, 2)            # 켰다가 다시 껐다


if __name__ == "__main__":
    unittest.main()
