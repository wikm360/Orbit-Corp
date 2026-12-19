#!/usr/bin/env bash
# Prepare a production host for `docker compose -f docker-compose.yml -f docker-compose.prod.yml up -d --build`.
# Run from anywhere, after `git pull`. Safe to re-run; run it again whenever .env secrets change.
#
#   git pull --ff-only && scripts/prod_prepare.sh && docker compose -f docker-compose.yml -f docker-compose.prod.yml up -d --build
#
# What it does (see .agents/ops/infra-and-deploy.md):
#   1. warns if tracked files were edited by hand on this host (put host-specific values in .env instead);
#   2. rewrites data/secrets/* from .env (rahkaran-smb-sync is read_only, so compose only accepts `file:` secrets for it;
#      the files are bind-mounted as-is and the container runs as uid 10001, so they must be world-readable inside the
#      0700 directory — an empty or 0600 file makes the sync fail with "Cannot read ... secret file");
#   3. lets uid 10001 write in data/rahkaran-backups/{FULL,DIFF} (sync downloads and prunes .bak files there).
set -euo pipefail
cd "$(dirname "${BASH_SOURCE[0]}")/.."
[ -f .env ] || { echo "ABORT: .env not found in $(pwd)" >&2; exit 1; }

if ! git diff --quiet HEAD -- . ../Frontend 2>/dev/null; then
  echo "WARNING: tracked files have local edits (git pull will conflict with them). Move host-specific values into .env:" >&2
  git status --short -- . ../Frontend >&2
fi

env_value() {  # last KEY=value from .env, minus CR and one pair of surrounding quotes (same as compose)
  local v
  v="$(grep -E "^$1=" .env | tail -n1 | cut -d= -f2- | tr -d '\r' || true)"
  case "$v" in \"*\") v="${v%\"}"; v="${v#\"}";; \'*\') v="${v%\'}"; v="${v#\'}";; esac
  printf '%s' "$v"
}

SECRETS_DIR="$(env_value RAHKARAN_SYNC_SECRETS_DIR)"; SECRETS_DIR="${SECRETS_DIR:-./data/secrets}"
install -d -m 700 "$SECRETS_DIR"
write_secret() {  # <ENV_KEY> <file> <required: 1|0>
  local value; value="$(env_value "$1")"
  if [ -z "$value" ]; then
    [ "$3" = 1 ] && { echo "ABORT: $1 is empty in .env" >&2; exit 1; }
    echo "skip: $1 is empty in .env (file $2 left empty)" >&2
  fi
  printf '%s' "$value" > "$SECRETS_DIR/$2"
  chmod 644 "$SECRETS_DIR/$2"
  echo "ok: $SECRETS_DIR/$2 ($(wc -c < "$SECRETS_DIR/$2") bytes)"
}
SMB_REQUIRED=0; [ "$(env_value RAHKARAN_SMB_SYNC_ENABLED)" = "true" ] && SMB_REQUIRED=1
write_secret RAHKARAN_SA_PASSWORD   mssql_sa_password       1
write_secret RAHKARAN_SMB_USERNAME  rahkaran_smb_username   "$SMB_REQUIRED"
write_secret RAHKARAN_SMB_PASSWORD  rahkaran_smb_password   "$SMB_REQUIRED"

BACKUP_DIR="$(env_value RAHKARAN_BACKUP_DIR)"; BACKUP_DIR="${BACKUP_DIR:-./data/rahkaran-backups}"
mkdir -p "$BACKUP_DIR/FULL" "$BACKUP_DIR/DIFF"
if command -v setfacl >/dev/null 2>&1; then
  setfacl -m u:10001:rwx "$BACKUP_DIR" "$BACKUP_DIR/FULL" "$BACKUP_DIR/DIFF"
  setfacl -d -m u:10001:rwx "$BACKUP_DIR" "$BACKUP_DIR/FULL" "$BACKUP_DIR/DIFF"
  echo "ok: uid 10001 can write in $BACKUP_DIR/{FULL,DIFF}"
else
  echo "WARNING: setfacl not found; run as root: chown -R 10001:10001 $BACKUP_DIR (mssql only needs read access)" >&2
fi
