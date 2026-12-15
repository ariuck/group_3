#!/bin/sh
# PostgreSQL 공식 컨테이너 최초 기동 시 업무용 비-슈퍼유저 계정(APP_DB_USER)을 생성한다.
# (settings.py 원칙: Django/Worker 는 postgres 슈퍼유저가 아닌 업무용 계정으로 접속)
set -e

if [ -z "$APP_DB_USER" ] || [ -z "$APP_DB_PASSWORD" ]; then
  echo "[init_postgres] APP_DB_USER / APP_DB_PASSWORD 가 비어 있어 건너뜁니다."
  exit 0
fi

psql -v ON_ERROR_STOP=1 --username "$POSTGRES_USER" --dbname "$POSTGRES_DB" <<-EOSQL
  DO \$\$
  BEGIN
    IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = '${APP_DB_USER}') THEN
      EXECUTE format('CREATE ROLE %I LOGIN PASSWORD %L CREATEDB', '${APP_DB_USER}', '${APP_DB_PASSWORD}');
    END IF;
  END
  \$\$;
  ALTER DATABASE "${POSTGRES_DB}" OWNER TO "${APP_DB_USER}";
  GRANT ALL PRIVILEGES ON DATABASE "${POSTGRES_DB}" TO "${APP_DB_USER}";
  GRANT ALL ON SCHEMA public TO "${APP_DB_USER}";
EOSQL
