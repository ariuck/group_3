"""CONN_MAX_AGE 전후 비교 — 같은 프로세스 · 같은 스레드에서 WSGI 요청을 순서대로 처리 (gunicorn sync worker · Celery worker 와 같은 조건).

request_finished 시그널(close_old_connections)이 실제로 발생하도록 Django 테스트 Client 가 아니라 WSGI 핸들러를 직접 호출한다.
사용 (저장소 루트, Compose 의 postgres 가 떠 있을 때):
  docker compose exec -T django env | grep -E "^(POSTGRES_|DJANGO_|JWT_)" | grep -v CONN_MAX_AGE > /tmp/bench.env
  for v in 0 60; do docker run --rm --network group_3_default --env-file /tmp/bench.env -e POSTGRES_CONN_MAX_AGE=$v \
    -v "$PWD/drf:/app:ro" -v "$PWD/scripts/bench_conn_max_age.py:/bench.py:ro" -w /app kimchi-backend:1.0 python /bench.py; done
  rm /tmp/bench.env   # DB 비밀번호가 들어 있으므로 바로 지운다
결과 기록: docs/08 5장.
"""
import io
import os
import statistics
import sys
import time

sys.path.insert(0, "/app")
os.environ.setdefault("DJANGO_SETTINGS_MODULE", "mysite.settings")

import django  # noqa: E402

django.setup()

from django.conf import settings  # noqa: E402
from django.contrib.auth import get_user_model  # noqa: E402
from django.core.wsgi import get_wsgi_application  # noqa: E402
from django.db.backends.signals import connection_created  # noqa: E402
from rest_framework_simplejwt.tokens import RefreshToken  # noqa: E402

opened = {"n": 0}
connection_created.connect(lambda **kw: opened.__setitem__("n", opened["n"] + 1))

app = get_wsgi_application()
admin = get_user_model().objects.filter(is_staff=True, is_active=True, approval_status="APPROVED").order_by("id").first()
token = str(RefreshToken.for_user(admin).access_token)
from django.db import connection  # noqa: E402

connection.close()


def call(path):
    environ = {
        "REQUEST_METHOD": "GET", "PATH_INFO": path, "QUERY_STRING": "", "SERVER_NAME": "localhost",
        "SERVER_PORT": "8000", "HTTP_HOST": "localhost", "HTTP_AUTHORIZATION": f"Bearer {token}",
        "wsgi.input": io.BytesIO(b""), "wsgi.url_scheme": "http", "wsgi.errors": sys.stderr,
        "wsgi.version": (1, 0), "wsgi.multithread": False, "wsgi.multiprocess": True, "wsgi.run_once": False,
    }
    status = {}
    t0 = time.perf_counter()
    resp = app(environ, lambda s, h, e=None: status.setdefault("s", s))
    b"".join(resp)
    resp.close()  # → request_finished → close_old_connections (CONN_MAX_AGE 적용 지점)
    return (time.perf_counter() - t0) * 1000, status["s"]


N, WARM = 300, 30
paths = ["/api/v1/auth/me/", "/api/v1/lines/", "/api/v1/events/"]
print("CONN_MAX_AGE =", settings.DATABASES["default"].get("CONN_MAX_AGE"), "| DB =", settings.DATABASES["default"]["ENGINE"].rsplit(".", 1)[-1])
for p in paths:
    for _ in range(WARM):
        call(p)
    opened["n"] = 0
    ts = []
    for _ in range(N):
        ms, st = call(p)
        assert st.startswith("200"), st
        ts.append(ms)
    ts.sort()
    print(f"{p:22s} median {statistics.median(ts):6.2f} ms | mean {statistics.mean(ts):6.2f} | p95 {ts[int(N * 0.95)]:6.2f} | 새 DB 연결 {opened['n']}회 / {N}요청")
