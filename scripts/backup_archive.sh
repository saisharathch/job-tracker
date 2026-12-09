#!/usr/bin/env bash
# Shared production/rehearsal streaming archive helpers. No plaintext on disk.
# A caller supplies a trusted dump or restore argv and a privately held key.

backup_key_valid() {
  [[ "${BACKUP_ENCRYPTION_KEY:-}" =~ ^[0-9a-fA-F]{64}$ ]]
}

backup_encrypt() (
  set -o pipefail
  umask 077
  local output="$1" part
  shift
  if ! backup_key_valid; then
    echo "Backup encryption key missing or invalid." >&2
    return 1
  fi
  part="$(mktemp "${output}.part.XXXXXX")" || return 1
  trap 'rm -f -- "$part"' EXIT
  if "$@" 2>/dev/null | gpg --batch --yes --pinentry-mode loopback --passphrase-fd 3 \
      --symmetric --cipher-algo AES256 --s2k-mode 3 --s2k-digest-algo SHA512 \
      --output "$part" 3<<<"$BACKUP_ENCRYPTION_KEY" 2>/dev/null; then
    if [[ -s "$part" ]]; then
      mv -f -- "$part" "$output" || return 1
      return 0
    fi
    echo "Encrypted archive is empty; backup not published." >&2
    return 1
  else
    # Capture pipeline status before executing any other command.
    local statuses=("${PIPESTATUS[@]}")
    if [[ "${statuses[0]}" != 0 ]]; then
      echo "Database dump failed; check database access, connectivity and client compatibility." >&2
    else
      echo "Archive encryption failed; check GPG and runner storage." >&2
    fi
    return 1
  fi
)

backup_decrypt_to() (
  set -o pipefail
  local archive="$1"
  shift
  if ! backup_key_valid || [[ ! -s "$archive" ]]; then
    echo "Backup key or archive missing/invalid." >&2
    return 1
  fi
  if gpg --batch --pinentry-mode loopback --passphrase-fd 3 --decrypt "$archive" \
        3<<<"$BACKUP_ENCRYPTION_KEY" 2>/dev/null | "$@" 2>/dev/null; then
    return 0
  else
    local statuses=("${PIPESTATUS[@]}")
    if [[ "${statuses[0]}" != 0 ]]; then
      echo "Archive decryption or integrity check failed." >&2
    else
      echo "Archive reader failed; check dump format and PostgreSQL client compatibility." >&2
    fi
    return 1
  fi
)
