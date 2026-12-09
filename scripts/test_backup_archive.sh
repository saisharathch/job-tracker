#!/usr/bin/env bash
# Offline synthetic-data tests; no database connection or production secrets.
set -euo pipefail
source "$(dirname "${BASH_SOURCE[0]}")/backup_archive.sh"
tmp="$(mktemp -d)"
trap 'gpgconf --kill all >/dev/null 2>&1 || true; rm -rf "$tmp"' EXIT
export GNUPGHOME="$tmp/gpg"
mkdir -m 700 "$GNUPGHOME"
export BACKUP_ENCRYPTION_KEY="$(openssl rand -hex 32)"
printf 'synthetic fixture only\n' > "$tmp/fixture"
backup_encrypt "$tmp/fixture.gpg" cat "$tmp/fixture"
backup_decrypt_to "$tmp/fixture.gpg" cmp - "$tmp/fixture"
# An interrupted dump must not replace a valid previous backup.
failed_dump() { printf 'incomplete'; return 7; }
if backup_encrypt "$tmp/fixture.gpg" failed_dump; then exit 1; fi
backup_decrypt_to "$tmp/fixture.gpg" cmp - "$tmp/fixture"
if backup_encrypt "$tmp/never.gpg" failed_dump; then exit 1; fi
test ! -e "$tmp/never.gpg"
# A failed reader or truncated ciphertext must never be treated as success.
if backup_decrypt_to "$tmp/fixture.gpg" false; then exit 1; fi
head -c 50 "$tmp/fixture.gpg" > "$tmp/truncated.gpg"
if backup_decrypt_to "$tmp/truncated.gpg" cat >/dev/null; then exit 1; fi
BACKUP_ENCRYPTION_KEY=""
if backup_encrypt "$tmp/missing.gpg" cat "$tmp/fixture"; then exit 1; fi
test ! -e "$tmp/missing.gpg"
echo "Backup archive safeguards passed."
