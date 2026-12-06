#!/usr/bin/env bash
# Export the volume_report dataset from the local dump DB into a portable bundle
# that `scripts/import_vr_bundle.sh` can apply on the server — without touching any
# other production data (chats, documents of other features, users, projects…).
#
# What goes into the bundle (see .agents/ops/vr-data-promotion.md):
#   vr_data.sql              COPY dump (data-only) of every existing vr_* table,
#                            dependency-ordered, incl. the vr_activity_id_seq setval.
#   vr_documents_import.sql  self-contained transaction: the document_folders +
#                            documents rows every vr_report_files row points to,
#                            loaded through temp tables with ON CONFLICT (id) DO
#                            NOTHING (rows that already exist on the server win).
#   files.tgz                the physical workbooks/PDFs (file_path, relative to
#                            the Backend root). The importer extracts with cp -n,
#                            so existing server files are never overwritten.
#   preflight.sql            read-only checks to run on the server first.
#   manifest.tsv             expected row counts + sha256 of every bundle file.
#
# Safety gates (the script aborts instead of producing a bundle that would fail
# on the server): no vr_* row and no exported document may reference a project/
# user created after the cutoff date, and every file_path must exist under this
# repo root.
#
# Usage:
#   scripts/export_vr_bundle.sh [DB_NAME] [--with-chunks]
#       # DB_NAME defaults to orbit_dump_2026_11_21
#       # --with-chunks: also carry the document_chunks (embeddings) of the report
#       #   documents, so the files are searchable in project RAG on the server
#       #   WITHOUT re-ingestion. Only meaningful if the server uses the same
#       #   embedding model (its dimension must match, or the insert fails loudly).
#   CUTOFF=2026-11-21 OUT=... scripts/export_vr_bundle.sh
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"

DB=""
WITH_CHUNKS=0
for arg in "$@"; do
  case "$arg" in
    --with-chunks) WITH_CHUNKS=1 ;;
    -*) echo "unknown flag: $arg" >&2; exit 1 ;;
    *) DB="$arg" ;;
  esac
done
DB="${DB:-orbit_dump_2026_11_21}"
CUTOFF="${CUTOFF:-2026-11-21}"
OUT="${OUT:-vr_promotion_bundle_$(date +%Y%m%d_%H%M%S)}"

PU="$(grep -E '^POSTGRES_USER=' .env | head -1 | cut -d= -f2- | tr -d '"')"
[ -n "$PU" ] || { echo "POSTGRES_USER not found in .env" >&2; exit 1; }

pg()  { docker compose exec -T postgres psql -U "$PU" -d "$DB" -v ON_ERROR_STOP=1 "$@"; }
pgq() { pg -At "$@"; }

echo "==> bundle: $OUT  (db=$DB, cutoff=$CUTOFF)"
mkdir -p "$OUT"

echo "==> safety gates"
GATE="$(pgq <<SQL
WITH vr_user_refs AS (
  SELECT created_by AS uid FROM vr_reports UNION
  SELECT published_by FROM vr_reports UNION
  SELECT created_by FROM vr_decisions UNION
  SELECT confirmed_by FROM vr_decisions UNION
  SELECT revoked_by FROM vr_decisions UNION
  SELECT decided_by FROM vr_classifications UNION
  SELECT answered_by FROM vr_questions UNION
  SELECT updated_by FROM vr_conversions UNION
  SELECT updated_by FROM vr_item_rules UNION
  SELECT created_by FROM vr_snapshots
)
SELECT
  (SELECT count(*) FROM vr_reports r JOIN projects p ON p.id = r.project_id WHERE p.created_at > '$CUTOFF') +
  (SELECT count(*) FROM vr_user_refs u JOIN users us ON us.id = u.uid WHERE us.created_at > '$CUTOFF') +
  (SELECT count(*) FROM documents d
     WHERE d.id IN (SELECT document_id FROM vr_report_files WHERE document_id IS NOT NULL)
       AND d.uploaded_by IS NOT NULL
       AND d.uploaded_by IN (SELECT id FROM users WHERE created_at > '$CUTOFF'));
SQL
)"
if [ "$GATE" != "0" ]; then
  echo "ABORT: $GATE row(s) reference a project/user created after $CUTOFF — such rows cannot be imported onto the server." >&2
  exit 1
fi

echo "==> 1/5 vr_* tables (COPY dump)"
TABLES="$(pgq -c "SELECT tablename FROM pg_tables WHERE schemaname='public' AND tablename LIKE 'vr%' ORDER BY tablename")"
[ -n "$TABLES" ] || { echo "ABORT: no vr_* tables in $DB" >&2; exit 1; }
DUMP_ARGS=()
while IFS= read -r t; do DUMP_ARGS+=(-t "$t"); done <<< "$TABLES"
docker compose exec -T postgres pg_dump -U "$PU" -d "$DB" \
  --data-only --no-owner --no-privileges "${DUMP_ARGS[@]}" > "$OUT/vr_data.sql"

echo "==> 2/5 folders + documents rows (ON CONFLICT DO NOTHING)"
{ pgq <<'SQL'
WITH RECURSIVE need AS (
  SELECT folder_id AS id FROM documents
  WHERE folder_id IS NOT NULL
    AND id IN (SELECT document_id FROM vr_report_files WHERE document_id IS NOT NULL)
  UNION
  SELECT f.parent_id FROM document_folders f JOIN need n ON f.id = n.id WHERE f.parent_id IS NOT NULL
)
SELECT id FROM need;
SQL
} > "$OUT/tmp_folder_ids.txt"
{ pgq -c "SELECT document_id FROM vr_report_files WHERE document_id IS NOT NULL" \
     | sort -u; } > "$OUT/document_ids.txt"
pgq -c "SELECT id FROM vr_reports ORDER BY created_at" > "$OUT/report_ids.txt"

pg <<'SQL' > "$OUT/tmp_folders.copy"
COPY (
  WITH RECURSIVE need AS (
    SELECT folder_id AS id FROM documents
    WHERE folder_id IS NOT NULL
      AND id IN (SELECT document_id FROM vr_report_files WHERE document_id IS NOT NULL)
    UNION
    SELECT f.parent_id FROM document_folders f JOIN need n ON f.id = n.id WHERE f.parent_id IS NOT NULL
  )
  SELECT * FROM document_folders WHERE id IN (SELECT id FROM need)
) TO STDOUT;
SQL
pg <<'SQL' > "$OUT/tmp_documents.copy"
COPY (
  SELECT * FROM documents
  WHERE id IN (SELECT document_id FROM vr_report_files WHERE document_id IS NOT NULL)
) TO STDOUT;
SQL

CHUNKS_SECTION=""
if [ "$WITH_CHUNKS" = "1" ]; then
  # search_tsv is GENERATED ALWAYS: it must never appear in COPY or INSERT.
  pg <<'SQL' > "$OUT/tmp_chunks.copy"
COPY (
  SELECT id, document_id, content, chunk_index, embedding, chunk_metadata, search_text
  FROM document_chunks
  WHERE document_id IN (SELECT document_id FROM vr_report_files WHERE document_id IS NOT NULL)
) TO STDOUT;
SQL
  N_CHUNKS="$(wc -l < "$OUT/tmp_chunks.copy")"
  CHUNKS_MODEL="$(pgq -c "SELECT coalesce(max(embedding_model), '<null>') FROM documents WHERE id IN (SELECT document_id FROM vr_report_files WHERE document_id IS NOT NULL)")"
else
  N_CHUNKS=0
  CHUNKS_MODEL="-"
  rm -f "$OUT/tmp_chunks.copy"
fi

N_FOLDERS="$(wc -l < "$OUT/tmp_folders.copy")"
{
  echo "BEGIN;"
  echo "CREATE TEMP TABLE tmp_vr_folders_import (LIKE document_folders INCLUDING DEFAULTS) ON COMMIT DROP;"
  echo "CREATE TEMP TABLE tmp_vr_documents_import (LIKE documents INCLUDING DEFAULTS) ON COMMIT DROP;"
  echo "\\copy tmp_vr_folders_import FROM STDIN"
  cat "$OUT/tmp_folders.copy"
  # psql's COPY TO STDOUT does not print the "\." terminator, but a mid-script
  # "\copy FROM STDIN" swallows the following lines without it.
  echo "\\."
  echo "INSERT INTO document_folders SELECT * FROM tmp_vr_folders_import ON CONFLICT (id) DO NOTHING;"
  echo "\\copy tmp_vr_documents_import FROM STDIN"
  cat "$OUT/tmp_documents.copy"
  echo "\\."
  echo "INSERT INTO documents SELECT * FROM tmp_vr_documents_import ON CONFLICT (id) DO NOTHING;"
  echo "COMMIT;"
} > "$OUT/vr_documents_import.sql"

# Chunks go in their OWN transaction after the documents COMMIT: if the server's
# embedding dimensions ever mismatch, the documents must survive the failure.
if [ "$WITH_CHUNKS" = "1" ]; then
  {
    echo "BEGIN;"
    echo "CREATE TEMP TABLE tmp_vr_chunks_import (LIKE document_chunks) ON COMMIT DROP;"
    echo "\\copy tmp_vr_chunks_import (id, document_id, content, chunk_index, embedding, chunk_metadata, search_text) FROM STDIN"
    cat "$OUT/tmp_chunks.copy"
    echo "\\."
    echo "INSERT INTO document_chunks (id, document_id, content, chunk_index, embedding, chunk_metadata, search_text)"
    echo "  SELECT id, document_id, content, chunk_index, embedding, chunk_metadata, search_text"
    echo "  FROM tmp_vr_chunks_import ON CONFLICT (id) DO NOTHING;"
    echo "COMMIT;"
  } >> "$OUT/vr_documents_import.sql"
fi
rm -f "$OUT/tmp_folder_ids.txt" "$OUT/tmp_folders.copy" "$OUT/tmp_documents.copy" "$OUT/tmp_chunks.copy"

echo "==> 3/5 physical files"
FILES_LIST="$OUT/tmp_files.txt"
: > "$FILES_LIST"
while IFS= read -r p; do
  rel="${p#./}"
  case "$rel" in
    /*|*..*) echo "ABORT: suspicious file_path '$p'" >&2; exit 1 ;;
  esac
  [ -f "$rel" ] || { echo "ABORT: file_path '$p' missing on disk" >&2; exit 1; }
  echo "$rel" >> "$FILES_LIST"
done < <(pgq -c "SELECT DISTINCT file_path FROM documents WHERE id IN (SELECT document_id FROM vr_report_files WHERE document_id IS NOT NULL) ORDER BY 1")
N_FILES="$(wc -l < "$FILES_LIST")"
tar -czf "$OUT/files.tgz" -C "$ROOT" -T "$FILES_LIST"
rm -f "$FILES_LIST"

echo "==> 4/5 preflight.sql"
cat > "$OUT/preflight.sql" <<'SQL'
\echo '== alembic version (must be >= 0036; deploy latest code + alembic upgrade head first) =='
SELECT version_num FROM alembic_version;
\echo '== reports created on the SERVER after the cutoff (must be 0 unless --force) =='
SELECT count(*) AS server_reports_after_cutoff FROM vr_reports WHERE created_at > :'cutoff';
\echo '== current vr_* counts (before import) =='
SELECT 'vr_reports' t, count(*) FROM vr_reports
UNION ALL SELECT 'vr_report_files', count(*) FROM vr_report_files
UNION ALL SELECT 'vr_lines', count(*) FROM vr_lines
UNION ALL SELECT 'vr_results', count(*) FROM vr_results
UNION ALL SELECT 'vr_decisions', count(*) FROM vr_decisions;
SQL

echo "==> 5/5 manifest"
{
  echo -e "cutoff\t$CUTOFF"
  echo -e "alembic\t$(pgq -c 'SELECT version_num FROM alembic_version')"
  # "< /dev/null" keeps docker compose exec from eating the loop's stdin (the remaining table names)
  while IFS= read -r t; do echo -e "$t\t$(pgq -c "SELECT count(*) FROM $t" < /dev/null)"; done <<< "$TABLES"
  echo -e "document_folders_export\t$N_FOLDERS"
  echo -e "documents_export\t$(wc -l < "$OUT/document_ids.txt")"
  echo -e "chunks_export\t$N_CHUNKS"
  echo -e "chunks_embedding_model\t$CHUNKS_MODEL"
  echo -e "files\t$N_FILES"
  (cd "$OUT" && sha256sum vr_data.sql vr_documents_import.sql files.tgz)
} > "$OUT/manifest.tsv"

echo "==> done"
ls -lh "$OUT"
echo
echo "next: run the server-side preflight, then scripts/import_vr_bundle.sh (dry run first, --apply to execute)"
