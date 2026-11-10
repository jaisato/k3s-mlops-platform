#!/bin/sh
set -eu
psql -v ON_ERROR_STOP=1 --username "$POSTGRES_USER" <<EOSQL
CREATE USER glitchtip WITH PASSWORD '${GLITCHTIP_DB_PASSWORD}';
CREATE DATABASE glitchtip OWNER glitchtip;
EOSQL
