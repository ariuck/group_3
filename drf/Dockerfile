# 김치워리어 Backend 이미지 — Django 웹 서버 + Celery Worker 공용 (Python 3.12)
FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

WORKDIR /app

# 의존성 먼저 복사해 레이어 캐시 활용
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# Backend 소스 복사 (.dockerignore 로 .venv · .env · db.sqlite3 등 제외)
COPY . .

# 업로드 이미지 · Lakehouse 저장 폴더 준비
RUN mkdir -p /app/media /app/lakehouse

EXPOSE 8000

CMD ["python", "manage.py", "runserver", "--insecure", "0.0.0.0:8000"]
