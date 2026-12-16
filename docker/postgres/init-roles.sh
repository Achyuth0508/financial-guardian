#!/bin/sh
# Runs once, on first start of an empty Postgres volume.
# Creates the least-privilege application role and the test database.
# Table-level grants are applied by Alembic migrations.
set -e

psql -v ON_ERROR_STOP=1 --username "$POSTGRES_USER" --dbname "$POSTGRES_DB" <<-EOSQL
  CREATE ROLE ${APP_DB_USER} LOGIN PASSWORD '${APP_DB_PASSWORD}';
  GRANT CONNECT ON DATABASE ${POSTGRES_DB} TO ${APP_DB_USER};
  GRANT USAGE ON SCHEMA public TO ${APP_DB_USER};
  CREATE DATABASE ${POSTGRES_DB}_test OWNER ${POSTGRES_USER};
  GRANT CONNECT ON DATABASE ${POSTGRES_DB}_test TO ${APP_DB_USER};
EOSQL
