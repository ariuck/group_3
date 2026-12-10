"""10회차 Celery 앱 — Django 설정(CELERY_*)을 읽고, 설치된 앱의 tasks.py 를 자동으로 찾는다.

Worker 실행 (drf/ 에서):  celery -A mysite worker -l info -c 2
"""

import os

from celery import Celery

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "mysite.settings")

app = Celery("mysite")
app.config_from_object("django.conf:settings", namespace="CELERY")
app.autodiscover_tasks()   # kimchi/tasks.py
