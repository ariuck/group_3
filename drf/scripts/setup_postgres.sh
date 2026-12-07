#!/usr/bin/env bash
# drf/.env 의 POSTGRES_DB · POSTGRES_USER · POSTGRES_PASSWORD 로 PostgreSQL 계정과 DB 를 만든다.
# 이미 있으면 다시 만들지 않는다 (비밀번호만 .env 값으로 맞춘다). 다른 DB·계정은 건드리지 않는다.
#   실행: bash scripts/setup_postgres.sh   (sudo 비밀번호를 물어본다)
set -euo pipefail
cd "$(dirname "$0")/.."

if [[ ! -f .env ]]; then echo ".env 가 없습니다. .env.example 을 복사해서 만드세요."; exit 1; fi
set -a; source .env; set +a
: "${POSTGRES_DB:?}" "${POSTGRES_USER:?}" "${POSTGRES_PASSWORD:?}"

# 비밀번호가 명령줄(ps)에 보이지 않도록 표준입력으로 넘긴다.
sudo -u postgres psql -v ON_ERROR_STOP=1 -q <<SQL
\set u '${POSTGRES_USER}'
\set pw '${POSTGRES_PASSWORD}'
\set db '${POSTGRES_DB}'
SELECT format('CREATE ROLE %I LOGIN', :'u') WHERE NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = :'u') \gexec
SELECT format('ALTER ROLE %I WITH LOGIN CREATEDB PASSWORD %L', :'u', :'pw') \gexec
SELECT format('CREATE DATABASE %I OWNER %I ENCODING ''UTF8'' TEMPLATE template0', :'db', :'u')
 WHERE NOT EXISTS (SELECT 1 FROM pg_database WHERE datname = :'db') \gexec
SQL

echo "완료: 계정 ${POSTGRES_USER} · DB ${POSTGRES_DB} (CREATEDB 권한은 Django 테스트 DB 생성용)"
PGPASSWORD="$POSTGRES_PASSWORD" psql -h "${POSTGRES_HOST:-127.0.0.1}" -p "${POSTGRES_PORT:-5432}" -U "$POSTGRES_USER" -d "$POSTGRES_DB" \
  -c "SELECT current_user, current_database(), version();"
