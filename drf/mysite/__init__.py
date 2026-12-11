# 10회차: Django 가 시작될 때 Celery 앱도 함께 불러와, 뷰에서 등록한 작업이 이 앱(브로커 설정)을 쓰게 한다.
from .celery import app as celery_app

__all__ = ("celery_app",)
