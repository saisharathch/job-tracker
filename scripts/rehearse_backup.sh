#!/usr/bin/env bash
# Synthetic data only. Never connects to the production database.
set -euo pipefail
: "${PG_CONTAINER:?Missing test PostgreSQL container}"
tmp="$(mktemp -d)"
trap 'rm -rf "$tmp"' EXIT
export BACKUP_ENCRYPTION_KEY="$(openssl rand -hex 32)"
source "$(dirname "${BASH_SOURCE[0]}")/backup_archive.sh"
pg() { docker exec -i "$PG_CONTAINER" "$@"; }
pg psql -U postgres -d postgres -v ON_ERROR_STOP=1 <<'SQL'
DO $$ BEGIN
 IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname='anon') THEN CREATE ROLE anon; END IF;
 IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname='authenticated') THEN CREATE ROLE authenticated; END IF;
END $$;
CREATE DATABASE backup_fixture;
CREATE DATABASE restore_fixture;
SQL
pg psql -U postgres -d backup_fixture -v ON_ERROR_STOP=1 < database/schema.sql
pg psql -U postgres -d backup_fixture -v ON_ERROR_STOP=1 <<'SQL'
INSERT INTO tracker_private.jobs(company,job_key,payload) VALUES ('fixture','test','{"title":"Engineer"}');
INSERT INTO tracker_private.sessions(token_hash,email,expires_at) VALUES ('fixture','fixture@example.invalid',now());
SQL
backup_encrypt "$tmp/fixture.gpg" pg pg_dump -U postgres -d backup_fixture --schema=tracker_private --exclude-table-data=tracker_private.sessions --format=custom --no-owner --no-privileges
backup_decrypt_to "$tmp/fixture.gpg" pg pg_restore -U postgres -d restore_fixture --exit-on-error --no-owner --no-privileges
result="$(pg psql -U postgres -d restore_fixture -At -v ON_ERROR_STOP=1 -c "select (select count(*) from tracker_private.jobs where payload->>'title'='Engineer') || ':' || (select count(*) from tracker_private.sessions) || ':' || (select relrowsecurity from pg_class where oid='tracker_private.jobs'::regclass)")"
test "$result" = "1:0:true"
echo "Synthetic encrypted backup restored successfully; row, session exclusion and RLS verified."

