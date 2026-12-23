import os
import sys
from datetime import timedelta
from pathlib import Path

from dotenv import load_dotenv

# Build paths inside the project like this: BASE_DIR / 'subdir'.
BASE_DIR = Path(__file__).resolve().parent.parent

# drf/.env 의 접속 정보를 환경변수로 읽는다 (.env 는 Git 제외, 예시는 .env.example).
# 이미 설정된 환경변수가 있으면 그 값이 우선한다.
load_dotenv(BASE_DIR / '.env')


# Quick-start development settings - unsuitable for production
# See https://docs.djangoproject.com/en/6.1/howto/deployment/checklist/

# 이 저장소는 공개(PUBLIC)라 아래 기본 키는 누구나 볼 수 있다 → 로컬 개발에서만 쓴다.
# 배포 · 공유 서버에서는 .env 에 DJANGO_SECRET_KEY · JWT_SIGNING_KEY 를 넣고 DJANGO_DEBUG=0 으로 실행한다.
_DEV_SECRET_KEY = 'django-insecure-#5%j#ro7&5!4c!b^qpv_-@864qyh^%2!ui1elbfxfh7olz$vcj'
SECRET_KEY = os.environ.get('DJANGO_SECRET_KEY') or _DEV_SECRET_KEY

DEBUG = os.environ.get('DJANGO_DEBUG', '0') == '1'   # 명시적으로 켠 경우에만 개발 모드

# 쉼표로 구분 (예: DJANGO_ALLOWED_HOSTS=10.0.0.5,kimchi.local). DEBUG 에서 비우면 localhost 만 허용
ALLOWED_HOSTS = [h.strip() for h in os.environ.get('DJANGO_ALLOWED_HOSTS', '').split(',') if h.strip()]
if not ALLOWED_HOSTS and DEBUG:
    ALLOWED_HOSTS = ['localhost', '127.0.0.1', '[::1]']

if not DEBUG:
    # 공개된 키로 운영하면 세션 · JWT 를 누구나 위조할 수 있으므로 아예 켜지지 않게 한다
    from django.core.exceptions import ImproperlyConfigured
    if SECRET_KEY == _DEV_SECRET_KEY or len(SECRET_KEY) < 50:
        raise ImproperlyConfigured('운영에서는 50자 이상의 DJANGO_SECRET_KEY가 필요합니다.')
    if len(os.environ.get('JWT_SIGNING_KEY', '')) < 50:
        raise ImproperlyConfigured('운영에서는 50자 이상의 JWT_SIGNING_KEY가 필요합니다.')


# Application definition

INSTALLED_APPS = [
    'rest_framework',                     # DRF
    'rest_framework_simplejwt.token_blacklist',   # JWT 로그아웃 시 Refresh 폐기 (라이브러리 테이블 2개, 우리 ERD 밖)
    'kimchi.apps.KimchiConfig',           # 김치 앱: 운영 DB 11개 테이블 · REST API · Data Mart · 대시보드 (v1.1)
    'django.contrib.admin',
    'django.contrib.auth',
    'django.contrib.contenttypes',
    'django.contrib.sessions',
    'django.contrib.messages',
    'django.contrib.staticfiles',
]

MIDDLEWARE = [
    'kimchi.metrics.HttpMetricsMiddleware',
    'django.middleware.security.SecurityMiddleware',
    'django.contrib.sessions.middleware.SessionMiddleware',
    'django.middleware.common.CommonMiddleware',
    'django.middleware.csrf.CsrfViewMiddleware',
    'django.contrib.auth.middleware.AuthenticationMiddleware',
    'django.contrib.messages.middleware.MessageMiddleware',
    'django.middleware.clickjacking.XFrameOptionsMiddleware',
]

ROOT_URLCONF = 'mysite.urls'

TEMPLATES = [
    {
        'BACKEND': 'django.template.backends.django.DjangoTemplates',
        'DIRS': [],
        'APP_DIRS': True,
        'OPTIONS': {
            'context_processors': [
                'django.template.context_processors.request',
                'django.contrib.auth.context_processors.auth',
                'django.contrib.messages.context_processors.messages',
            ],
        },
    },
]

WSGI_APPLICATION = 'mysite.wsgi.application'


# Database
# https://docs.djangoproject.com/en/6.1/ref/settings/#databases

DATABASES = {
    'default': {
        'ENGINE': 'django.db.backends.sqlite3',
        'NAME': BASE_DIR / 'db.sqlite3',
    }
}

# 운영 DB = PostgreSQL. drf/.env 에 POSTGRES_DB 가 있으면 PostgreSQL 을 쓰고,
# 없으면 위 sqlite3 로 동작한다 (PostgreSQL 이 없는 PC 에서 테스트만 돌릴 때).
# 앱은 postgres 슈퍼유저로 접속하지 않으므로 계정 · 비밀번호는 기본값 없이 .env 에서 반드시 읽는다.
if os.environ.get('POSTGRES_DB'):
    DATABASES['default'] = {
        'ENGINE': 'django.db.backends.postgresql',
        'NAME': os.environ['POSTGRES_DB'],
        'USER': os.environ['POSTGRES_USER'],
        'PASSWORD': os.environ['POSTGRES_PASSWORD'],
        'HOST': os.environ.get('POSTGRES_HOST', '127.0.0.1'),
        'PORT': os.environ.get('POSTGRES_PORT', '5432'),
        # 요청마다 PostgreSQL TCP/인증 연결을 새로 맺는 비용(~5ms)을 줄이기 위해 60초간 연결 재사용
        'CONN_MAX_AGE': int(os.environ.get('POSTGRES_CONN_MAX_AGE', '60')),
        'CONN_HEALTH_CHECKS': True,
    }

# STEP 08: 사용자 모델 (DB 설계 v1.1 accounts_user 테이블). 첫 migrate 전에 지정해야 한다.
AUTH_USER_MODEL = 'kimchi.User'

# SCR-02 로그인 화면으로 리다이렉트
LOGIN_URL = '/login/'

# STEP 09 Lakehouse · Data Mart 파일 폴더 (Bronze · Silver · Gold). Git 제외
LAKEHOUSE_DIR = BASE_DIR / 'lakehouse'

# FastAPI AI 추론 서버 (내부 HTTP 동기 호출)
AI_SERVER_URL = os.environ.get('AI_SERVER_URL', 'http://127.0.0.1:8001')
AI_SERVER_TIMEOUT = float(os.environ.get('AI_SERVER_TIMEOUT', '10.0'))
# 요청 본문으로 검출 결과를 직접 넣는 시뮬레이터 입력 허용 여부 (테스트 전용, 운영 기본값 False)
AI_ALLOW_MANUAL_DETECTIONS = os.environ.get('AI_ALLOW_MANUAL_DETECTIONS', '0') == '1'
# 모니터링 실험용 요청별 지연 · 강제 오류 허용 여부 (운영 기본값 False, kimchi/experiment.py)
AI_ALLOW_EXPERIMENT_OPTIONS = os.environ.get('AI_ALLOW_EXPERIMENT_OPTIONS', '0') == '1'

# manage.py test 실행 여부 (테스트에서는 Celery 작업을 큐 없이 바로 실행하고, 로그를 줄인다)
TESTING = len(sys.argv) > 1 and sys.argv[1] == 'test'

# 비동기 검사 (Redis + Celery)
# True: 검사 요청을 DB 에 PENDING 으로 저장 → Redis 큐 등록 → 202 응답, Celery Worker 가 추론 · 저장.
# False: 동기 처리 (요청 안에서 추론 · 저장 후 201). 동기/비동기 시간 비교용으로만 남겨 둔다.
INSPECTION_ASYNC = os.environ.get('INSPECTION_ASYNC', '1') == '1'

# Celery: 브로커 = Redis. 작업 상태 · 결과는 PostgreSQL(InspectionJob)에 저장하므로 결과 백엔드는 쓰지 않는다.
# AI 서버에 연결하지 못한 검사를 다시 시도하기까지 기다리는 시간(초). 모두 실패하면 FAILED (합계 195초 — AI 서버가 3분쯤 꺼져도 검사를 잃지 않는다)
AI_RETRY_DELAYS = (5, 10, 20, 40, 60, 60)
CELERY_BROKER_URL = os.environ.get('REDIS_URL', 'redis://127.0.0.1:6379/0')
CELERY_TASK_IGNORE_RESULT = True
CELERY_TASK_SERIALIZER = 'json'
CELERY_ACCEPT_CONTENT = ['json']
CELERY_TIMEZONE = 'Asia/Seoul'
CELERY_BROKER_CONNECTION_TIMEOUT = 3          # Redis 가 꺼져 있을 때 접수 응답이 오래 멈추지 않게
CELERY_BROKER_CONNECTION_RETRY_ON_STARTUP = True
CELERY_WORKER_PREFETCH_MULTIPLIER = 1         # 추론은 오래 걸리므로 Worker 가 작업을 미리 많이 가져가지 않게
CELERY_TASK_ALWAYS_EAGER = TESTING            # 테스트: Redis · Worker 없이 apply_async 가 바로 실행됨
CELERY_TASK_EAGER_PROPAGATES = TESTING

# 파이프라인 로그: 콘솔(각 서버 터미널)에 한 줄씩 key=value 로 남긴다. 파일로 저장하지 않는다.
LOG_LEVEL = os.environ.get('LOG_LEVEL', 'CRITICAL' if TESTING else 'INFO')   # 테스트는 실패 시나리오 로그를 숨김 (assertLogs 로 확인)
LOGGING = {
    'version': 1,
    'disable_existing_loggers': False,
    'formatters': {
        'pipeline': {'format': '[{asctime}] {levelname} {name} {message}', 'style': '{'},
    },
    'handlers': {
        'console': {'class': 'logging.StreamHandler', 'formatter': 'pipeline'},
    },
    'loggers': {
        'kimchi': {'handlers': ['console'], 'level': LOG_LEVEL, 'propagate': False},
    },
}


# Password validation
# https://docs.djangoproject.com/en/6.1/ref/settings/#auth-password-validators

AUTH_PASSWORD_VALIDATORS = [
    {
        'NAME': 'django.contrib.auth.password_validation.UserAttributeSimilarityValidator',
    },
    {
        'NAME': 'django.contrib.auth.password_validation.MinimumLengthValidator',
    },
    {
        'NAME': 'django.contrib.auth.password_validation.CommonPasswordValidator',
    },
    {
        'NAME': 'django.contrib.auth.password_validation.NumericPasswordValidator',
    },
]


# Internationalization
# https://docs.djangoproject.com/en/6.1/topics/i18n/

LANGUAGE_CODE = 'en-us'

TIME_ZONE = 'Asia/Seoul'   # 교대(DAY/NIGHT/OFF_SHIFT)는 KST 기준. DB 저장은 UTC (USE_TZ)

USE_I18N = True

USE_TZ = True


# Static files (CSS, JavaScript, Images)
# https://docs.djangoproject.com/en/6.1/howto/static-files/

STATIC_URL = 'static/'


# Email
# https://docs.djangoproject.com/en/6.1/topics/email/#topic-email-configuration

DEFAULT_FROM_EMAIL = os.environ.get('DEFAULT_FROM_EMAIL', 'noreply@localhost')

MAILERS = {
    'default': {
        'BACKEND': os.environ.get(
            'DJANGO_EMAIL_BACKEND',
            'django.core.mail.backends.console.EmailBackend' if DEBUG
            else 'django.core.mail.backends.smtp.EmailBackend',
        ),
        'OPTIONS': {
            'host': os.environ.get('EMAIL_HOST') or 'localhost',
            'port': int(os.environ.get('EMAIL_PORT', '587')),
            'username': os.environ.get('EMAIL_HOST_USER') or None,
            'password': os.environ.get('EMAIL_HOST_PASSWORD') or None,
            'use_tls': os.environ.get('EMAIL_USE_TLS', '1' if not DEBUG else '0') == '1',
        },
    },
}

# TLS 종료 프록시 뒤에서 운영한다. 프록시는 X-Forwarded-Proto를 신뢰 가능한 값으로 설정해야 한다.
SECURE_PROXY_SSL_HEADER = ('HTTP_X_FORWARDED_PROTO', 'https')
SECURE_SSL_REDIRECT = os.environ.get('DJANGO_SECURE_SSL_REDIRECT', '1' if not DEBUG else '0') == '1'
SESSION_COOKIE_SECURE = os.environ.get('DJANGO_SESSION_COOKIE_SECURE', '1' if not DEBUG else '0') == '1'
CSRF_COOKIE_SECURE = os.environ.get('DJANGO_CSRF_COOKIE_SECURE', '1' if not DEBUG else '0') == '1'
SECURE_HSTS_SECONDS = int(os.environ.get('DJANGO_SECURE_HSTS_SECONDS', '31536000' if not DEBUG else '0'))
SECURE_HSTS_INCLUDE_SUBDOMAINS = os.environ.get('DJANGO_SECURE_HSTS_INCLUDE_SUBDOMAINS', '0') == '1'
SECURE_HSTS_PRELOAD = os.environ.get('DJANGO_SECURE_HSTS_PRELOAD', '0') == '1'
SECURE_CONTENT_TYPE_NOSNIFF = True
X_FRAME_OPTIONS = 'DENY'

MEDIA_URL = '/media/'
MEDIA_ROOT = BASE_DIR / 'media'

SESSION_COOKIE_HTTPONLY = True
SESSION_COOKIE_SAMESITE = 'Lax'
CSRF_COOKIE_SAMESITE = 'Lax'

# 인증: JWT
# - /api/v1/ 은 JWT 만 받는다. 화면 JS(api.js)가 Authorization: Bearer <access> 헤더를 붙인다.
#   헤더는 브라우저가 자동으로 보내지 않으므로 API 에는 CSRF 토큰이 필요 없다.
# - 화면(템플릿) 접근도 api.js 가 같은 토큰으로 /api/v1/auth/me/ 를 불러 확인한다 (kimchi/views.py).
# - /admin/ (Django 관리자 사이트)만 Django 기본 세션 로그인 + CSRF 를 쓴다.
REST_FRAMEWORK = {
    'DEFAULT_AUTHENTICATION_CLASSES': [
        'kimchi.authentication.ApprovedJWTAuthentication',   # Simple JWT + 승인(APPROVED) 확인
    ],
    'DEFAULT_PERMISSION_CLASSES': [
        'rest_framework.permissions.IsAuthenticated',
    ],
    'DEFAULT_PAGINATION_CLASS': 'kimchi.pagination.StandardPagination',
    'PAGE_SIZE': 20,
    # 로그인(A-02) 시도 횟수 제한 — 같은 IP 에서 1분에 10번 (비밀번호 무작위 대입 방지). 테스트에서는 끈다
    'DEFAULT_THROTTLE_RATES': {
        'login': None if TESTING else os.environ.get('LOGIN_RATE', '10/min'),
    },
}

# Simple JWT — Access 는 짧게(도난 시 피해 시간 제한), Refresh 는 한 교대(12시간) 동안 재로그인 없이 쓰게
# 서명 키: SECRET_KEY 가 저장소에 그대로 있어 그 값으로 서명하면 누구나 토큰을 만들 수 있다.
#          → drf/.env 의 JWT_SIGNING_KEY 를 쓰고, 없을 때만(로컬 개발) SECRET_KEY 로 대신한다.
SIMPLE_JWT = {
    'ACCESS_TOKEN_LIFETIME': timedelta(minutes=30),
    'REFRESH_TOKEN_LIFETIME': timedelta(hours=12),
    'SIGNING_KEY': os.environ.get('JWT_SIGNING_KEY') or SECRET_KEY,
    'AUTH_HEADER_TYPES': ('Bearer',),
    # 재발급(A-03)도 승인 · 활성 계정만 (로그인 후 반려 · 비활성화되면 재발급 불가)
    'USER_AUTHENTICATION_RULE': 'kimchi.authentication.can_use_token',
}
