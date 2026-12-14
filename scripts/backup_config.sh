#!/usr/bin/env bash
# Read-only readiness check. Never print secret values or contact the database.
set -euo pipefail
missing=0
if [[ -z "${DATABASE_URL:-}" ]]; then
  echo "::error::DATABASE_URL is not configured in Actions secrets."
  missing=1
fi
if [[ -z "${BACKUP_ENCRYPTION_KEY:-}" ]]; then
  echo "::error::BACKUP_ENCRYPTION_KEY is not configured in Actions secrets."
  missing=1
elif [[ ! "$BACKUP_ENCRYPTION_KEY" =~ ^[0-9a-fA-F]{64}$ ]]; then
  echo "::error::BACKUP_ENCRYPTION_KEY must be 64 hexadecimal characters."
  missing=1
fi
if [[ "$missing" == 1 ]]; then
  message="Backup NOT created. Configure the missing or invalid secret; securely retain the recovery key outside GitHub."
else
  message="Backup configuration format check passed. No database connection or backup attempted by this check."
fi
printf '%s\n' "$message"
if [[ -n "${GITHUB_STEP_SUMMARY:-}" ]]; then
  printf '%s\n' "$message" >> "$GITHUB_STEP_SUMMARY"
fi
exit "$missing"
