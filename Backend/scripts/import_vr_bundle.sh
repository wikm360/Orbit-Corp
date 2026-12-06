#!/usr/bin/env bash
# Import a bundle produced by scripts/export_vr_bundle.sh into THIS deployment
# (run on the server, inside Backend/, with postgres running).
#
# It replaces the whole volume_report dataset (every vr_* table) with the bundle's
# snapshot and adds the missing documents/folders rows + physical files the reports
# reference. NOTHING else is touched (chats, users, projects, other documents…).
#
# Steps (only with --apply):
#   1. backup/<ts>/  — full data-only dump of every vr_* table + the documents/
#      folders rows currently referenced by them (rollback input).
#   2. documents     — bundle's vr_documents_import.sql: temp tables +
#      ON CONFLICT (id) DO NOTHING, so existing server rows always win.
#   3. vr_*          — TRUNCATE all vr_* tables, reload the bundle's COPY dump in
#      one transaction (session_replication_role=replica, then FKs re-checked).
#   4. files         — bundle's files.tgz extracted to /tmp in the backend
#      container, copied into UPLOAD_DIR with cp -n (never overwrites).
#   5. verify        — row counts vs the bundle manifest + orphan-FK checks.
#
# Usage:
#   scripts/import_vr_bundle.sh <bundle_dir>            # dry run: checks + plan only
#   scripts/import_vr_bundle.sh <bundle_dir> --apply    # execute
#   scripts/import_vr_bundle.sh <bundle_dir> --apply --force
#       # --force: proceed even though vr_reports created on THIS server after the
#       # bundle cutoff exist (they would be DELETED by the replace — default aborts).
#   scripts/import_vr_bundle.sh <bundle_dir> --apply --skip-files
#       # DB only; extract files.tgz into UPLOAD_DIR by hand (rehearsals, no backend container)
#
# Prerequisites before --apply (the dry run tells you if they are unmet):
#   git pull && docker compose -f docker-compose.yml -f docker-compose.prod.yml up -d
#   docker compose -f docker-compose.yml -f docker-compose.prod.yml run --rm migrate
#       # alembic must be >= 0036, or the bundle's vr_* rows will not fit the schema.
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"

BUNDLE="${1:-}"
[ -n "$BUNDLE" ] && [ -d "$BUNDLE" ] || { grep '^#' "$0" | head -30; exit 1; }
shift || true
APPLY=0 FORCE=0 SKIP_FILES=0
while [ $# -gt 0 ]; do
  case "$1" in
    --apply) APPLY=1 ;;
    --force) FORCE=1 ;;
    --skip-files) SKIP_FILES=1 ;;   # DB only; extract files.tgz manually later
    *) echo "unknown flag: $1" >&2; exit 1 ;;
  esac
  shift
done

for f in vr_data.sql vr_documents_import.sql files.tgz manifest.tsv; do
  [ -f "$BUNDLE/$f" ] || { echo "ABORT: $BUNDLE/$f missing" >&2; exit 1; }
done

# "|| true" inside the substitutions: a missing var makes grep exit 1 and, with pipefail,
# would otherwise kill the script silently.
PU="$(grep -E '^POSTGRES_USER=' .env | head -1 | cut -d= -f2- | tr -d '"' || true)"
DB="$(grep -E '^POSTGRES_DB=' .env | head -1 | cut -d= -f2- | tr -d '"' || true)"
[ -n "$DB" ] || DB="$(sed -E 's#^.*/##; s#\?.*$##' <(grep -E '^DATABASE_URL=' .env | head -1 | cut -d= -f2- || true))"
DB="${VR_IMPORT_DB:-$DB}"   # override for rehearsals against a scratch DB
[ -n "$PU" ] && [ -n "$DB" ] || { echo "ABORT: POSTGRES_USER/POSTGRES_DB not resolvable from .env" >&2; exit 1; }

COMPOSE=(docker compose ${VR_IMPORT_COMPOSE_ARGS:--f docker-compose.yml -f docker-compose.prod.yml})
pg()  { "${COMPOSE[@]}" exec -T postgres psql -U "$PU" -d "$DB" -v ON_ERROR_STOP=1 "$@"; }
# stdin-transparent, so heredocs work; add "< /dev/null" when calling inside while-read loops
pgq() { "${COMPOSE[@]}" exec -T postgres psql -U "$PU" -d "$DB" -Atq "$@"; }

CUTOFF="$(awk -F'\t' '$1=="cutoff"{print $2}' "$BUNDLE/manifest.tsv")"
[ -n "$CUTOFF" ] || { echo "ABORT: manifest has no cutoff" >&2; exit 1; }

echo "==> verifying bundle checksums"
grep -E '  (vr_data\.sql|vr_documents_import\.sql|files\.tgz)$' "$BUNDLE/manifest.tsv" > "$BUNDLE/.checksums.tmp"
if ! ( cd "$BUNDLE" && sha256sum -c --quiet .checksums.tmp ); then
  rm -f "$BUNDLE/.checksums.tmp"
  echo "ABORT: bundle checksum mismatch — re-export or re-transfer the bundle." >&2
  exit 1
fi
rm -f "$BUNDLE/.checksums.tmp"
echo "OK"

echo "==> preflight (db=$DB, bundle cutoff=$CUTOFF)"
VR_TABLES="$(pgq -c "SELECT string_agg(quote_ident(tablename), ', ') FROM pg_tables WHERE schemaname='public' AND tablename LIKE 'vr%'")"
[ -n "$VR_TABLES" ] || { echo "ABORT: no vr_* tables here — run migrations first" >&2; exit 1; }
ALEMBIC="$(pgq -c "SELECT version_num FROM alembic_version" || true)"
echo "alembic: ${ALEMBIC:-<none>}"
minor() { local v="${1%%_*}"; case "$v" in ''|*[!0-9]*) echo 0 ;; *) echo "$((10#$v))" ;; esac; }
if [ "$(minor "${ALEMBIC:-0}")" -lt 36 ]; then
  echo "ABORT: alembic ${ALEMBIC:-none} is older than 0036. Deploy the latest code and run the migrate service first." >&2
  exit 1
fi
# The bundle's rows fit the schema it was exported from; an older target cannot load them
# (e.g. a column added by a later migration is missing here).
BUNDLE_ALEMBIC="$(awk -F'\t' '$1=="alembic"{print $2}' "$BUNDLE/manifest.tsv")"
if [ -n "$BUNDLE_ALEMBIC" ] && [ "$(minor "$BUNDLE_ALEMBIC")" -gt "$(minor "${ALEMBIC:-0}")" ]; then
  echo "ABORT: bundle was exported from alembic $BUNDLE_ALEMBIC but this server is at ${ALEMBIC:-none}." >&2
  echo "       Deploy the code that carries the bundle's migrations and run the migrate service first." >&2
  exit 1
fi

# Reports created here after the cutoff are only a real loss if the bundle does not
# contain them (re-runs after a partial apply see the already-imported reports).
DRIFT_SQL="SELECT count(*) FROM vr_reports WHERE created_at > '$CUTOFF'"
DRIFT_LIST_SQL="SELECT '  server report: ' || title || ' (' || status || ', ' || created_at::date || ')' FROM vr_reports WHERE created_at > '$CUTOFF'"
if [ -s "$BUNDLE/report_ids.txt" ]; then
  IDS_SQL="$(sed "s/.*/'&'/" "$BUNDLE/report_ids.txt" | paste -sd, -)"
  DRIFT_SQL="$DRIFT_SQL AND id NOT IN ($IDS_SQL)"
  DRIFT_LIST_SQL="$DRIFT_LIST_SQL AND id NOT IN ($IDS_SQL)"
fi
DRIFT="$(pgq -c "$DRIFT_SQL")"
if [ "${DRIFT:-0}" != "0" ]; then
  pgq -c "$DRIFT_LIST_SQL"
  if [ "$FORCE" != "1" ]; then
    echo "ABORT: $DRIFT report(s) were created on THIS server after the bundle cutoff and would be destroyed by the replace." >&2
    echo "       If that is intended, re-run with --force (a backup is taken either way)." >&2
    exit 1
  fi
  echo "WARNING: --force given, server-created reports above will be deleted."
fi

plan() {
  echo "plan:"
  echo "  1. backup vr_* + referenced documents/folders -> backup/vr_import_<ts>/"
  echo "  2. psql < $BUNDLE/vr_documents_import.sql    (additive, ON CONFLICT DO NOTHING)"
  echo "  3. TRUNCATE $VR_TABLES"
  echo "     + reload $BUNDLE/vr_data.sql (one transaction)"
  echo "  4. extract $BUNDLE/files.tgz into the backend UPLOAD_DIR (cp -n, no overwrite)"
  echo "  5. verify counts against $BUNDLE/manifest.tsv"
}
plan
if [ "$APPLY" != "1" ]; then
  echo
  echo "DRY RUN — nothing changed. Re-run with --apply to execute."
  exit 0
fi

echo "==> 1/5 backup"
TS="$(date +%Y%m%d_%H%M%S)"
BK="backup/vr_import_$TS"
mkdir -p "$BK"
TABLE_ARGS=()
while IFS= read -r t; do TABLE_ARGS+=(-t "$t"); done < <(pgq -c "SELECT tablename FROM pg_tables WHERE schemaname='public' AND tablename LIKE 'vr%' ORDER BY 1")
"${COMPOSE[@]}" exec -T postgres pg_dump -U "$PU" -d "$DB" --data-only --no-owner --no-privileges "${TABLE_ARGS[@]}" > "$BK/vr_tables.sql"
pg <<SQL > "$BK/referenced_documents.sql"
COPY (
  SELECT * FROM documents
  WHERE id IN (SELECT document_id FROM vr_report_files WHERE document_id IS NOT NULL)
) TO STDOUT;
SQL
pg <<SQL > "$BK/referenced_folders.sql"
COPY (
  WITH RECURSIVE need AS (
    SELECT folder_id AS id FROM documents WHERE folder_id IS NOT NULL
      AND id IN (SELECT document_id FROM vr_report_files WHERE document_id IS NOT NULL)
    UNION
    SELECT f.parent_id FROM document_folders f JOIN need n ON f.id = n.id WHERE f.parent_id IS NOT NULL
  )
  SELECT * FROM document_folders WHERE id IN (SELECT id FROM need)
) TO STDOUT;
SQL
cat > "$BK/README.txt" <<EOF
Rollback input for the vr import of $TS (bundle: $(cd "$BUNDLE" && pwd)).
vr_tables.sql restores every vr_* table; the two .sql COPY files restore the
documents/folders rows referenced by the vr_report_files that existed BEFORE the
import (load folders first, via temp tables + INSERT ... SELECT, same technique
as vr_documents_import.sql). Files under UPLOAD_DIR were only ever ADDED (cp -n).
EOF
echo "backup at $BK"

echo "==> 2/5 documents + folders (additive)"
pg -q < "$BUNDLE/vr_documents_import.sql"

echo "==> 3/5 replace vr_* data"
{
  echo "BEGIN;"
  echo "SET LOCAL session_replication_role = replica;"   # vr_reports.supersedes_id is a circular FK
  echo "TRUNCATE TABLE $VR_TABLES;"
  cat "$BUNDLE/vr_data.sql"
  echo "COMMIT;"
} | "${COMPOSE[@]}" exec -T postgres psql -U "$PU" -d "$DB" -v ON_ERROR_STOP=1 -q
pgq -c "SELECT setval(pg_get_serial_sequence('vr_activity','id'), GREATEST((SELECT COALESCE(max(id),1) FROM vr_activity), 1))" > /dev/null

BUNDLE_ABS="$(cd "$BUNDLE" && pwd)"
if [ "$SKIP_FILES" = "1" ]; then
  echo "==> 4/5 files: SKIPPED (--skip-files). Extract $BUNDLE/files.tgz into the backend UPLOAD_DIR manually:"
  echo "    members are relative to the app root (data/uploads/...); use cp -n so nothing is overwritten."
else
  # The prod backend container has read_only: true, so `docker compose cp` into it
  # always fails. Write straight into the uploads volume through a throwaway
  # container that uses the backend's own image (and user, when one is set).
  echo "==> 4/5 files into the uploads volume"
  CID="$("${COMPOSE[@]}" ps -q backend)"
  [ -n "$CID" ] || { echo "ABORT: backend service is not running" >&2; exit 1; }
  IMG="$(docker inspect "$CID" --format '{{.Config.Image}}')"
  BUSER="$(docker inspect "$CID" --format '{{.Config.User}}')"
  SRC="$(docker inspect "$CID" --format '{{range .Mounts}}{{if eq .Destination "/app/data/uploads"}}{{.Name}}{{end}}{{end}}')"
  [ -n "$SRC" ] || { echo "ABORT: backend container has no mount at /app/data/uploads" >&2; exit 1; }
  echo "volume: $SRC  image: $IMG  user: ${BUSER:-<default>}"
  USER_ARGS=()
  [ -n "$BUSER" ] && USER_ARGS=(--user "$BUSER")
  docker run --rm ${USER_ARGS[@]+"${USER_ARGS[@]}"} \
    -v "$SRC":/vol -v "$BUNDLE_ABS/files.tgz":/files.tgz:ro "$IMG" sh -c '
    set -e
    mkdir -p /tmp/vf
    tar xzf /files.tgz -C /tmp/vf
    TOTAL=$(find /tmp/vf -type f | wc -l)
    NEW=$(find /tmp/vf -type f | sed "s|^/tmp/vf/||" | while IFS= read -r rel; do
      p="${rel#data/uploads/}"; [ -e "/vol/$p" ] || echo x
    done | wc -l)
    cp -rn /tmp/vf/data/uploads/. /vol/
    echo "files in bundle: $TOTAL, new: $NEW (existing files were not overwritten)"
    rm -rf /tmp/vf
  '
fi

echo "==> 5/5 verify"
FAIL=0
while IFS=$'\t' read -r k v; do
  case "$k" in
    vr_*)
      got="$(pgq -c "SELECT count(*) FROM $k" < /dev/null)"
      if [ "$got" != "$v" ]; then echo "MISMATCH $k: expected=$v got=$got"; FAIL=1; fi ;;
    chunks_export)
      # Chunks of the imported (post-cutoff) report documents only: matches the
      # bundle whether or not it carried embeddings, and ignores both the server's
      # own chunks of the older report documents and non-vr documents.
      got="$(pgq -c "SELECT count(*) FROM document_chunks c JOIN documents d ON d.id=c.document_id WHERE d.created_at > '$CUTOFF' AND d.id IN (SELECT document_id FROM vr_report_files WHERE document_id IS NOT NULL)" < /dev/null)"
      if [ "$got" != "$v" ]; then echo "MISMATCH chunks_export: expected=$v got=$got"; FAIL=1; fi ;;
  esac
done < "$BUNDLE/manifest.tsv"
ORPHANS="$(pgq <<'SQL'
SELECT
  (SELECT count(*) FROM vr_report_files f LEFT JOIN documents d ON d.id=f.document_id WHERE f.document_id IS NOT NULL AND d.id IS NULL) +
  (SELECT count(*) FROM vr_reports r LEFT JOIN projects p ON p.id=r.project_id WHERE p.id IS NULL) +
  (SELECT count(*) FROM vr_lines l LEFT JOIN vr_sites s ON s.id=l.site_id WHERE s.id IS NULL) +
  (SELECT count(*) FROM documents d LEFT JOIN document_folders f ON f.id=d.folder_id
     WHERE d.folder_id IS NOT NULL AND f.id IS NULL);
SQL
)"
[ "$ORPHANS" = "0" ] || { echo "FK check FAILED ($ORPHANS orphans)"; FAIL=1; }
if [ "$FAIL" != "0" ]; then
  echo "VERIFICATION FAILED — restore from $BK before investigating." >&2
  exit 1
fi
echo "all counts match the manifest, FKs clean."
echo
echo "done. the vr-worker keeps running as-is; no restart needed."
