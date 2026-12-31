"""Idempotent, soft-fail: bring the LIVE Rahkaran `ai` layer up to date with the view increments shipped in this release.

Why: `refresh.py` applies the whole semantic layer only when a NEW backup is restored. A release that adds/changes views (e.g. 41_finance_pnl.sql)
would otherwise reach the live database only at the next backup. This job runs on every `docker compose up` (service `rahkaran-knowledge-sync`):
it hashes the increment files, compares with the marker `master.dbo.orbit_layer_state`, and only when they differ runs
`apply.py <increments> descr` (CREATE OR ALTER VIEW + descriptions; the database is switched READ_WRITE for seconds and back, like refresh does).

Exit code: 0 = up to date / applied / nothing to apply (server or database not there yet), 1 = failed. With --soft-fail (what compose uses) a failure is
only logged and the exit code is 0, so the stack still starts (the backend waits for this job to FINISH, not to succeed: its chat prompt/hints name the new views,
so they must exist first — the backend itself ingests the hints at startup).
Env: RAHKARAN_SA_PASSWORD or RAHKARAN_SA_PASSWORD_FILE; host/port/db from RAHKARAN_HOST|RAHKARAN_DB_HOST, RAHKARAN_PORT|RAHKARAN_DB_PORT, RAHKARAN_DB|RAHKARAN_DB_NAME.
"""
import hashlib
import os
import subprocess
import sys
import time
from datetime import datetime

import pymssql

HERE = os.path.dirname(os.path.abspath(__file__))
# View-only files that can be re-applied at any time (never the materializing ones: 35_*, entities). Add a prefix when a release ships a new increment.
INCREMENT_PREFIXES = ("41", "61")
WAIT_SECONDS = int(os.environ.get("RAHKARAN_LAYER_WAIT_SECONDS", "90"))

HOST = os.environ.get("RAHKARAN_HOST") or os.environ.get("RAHKARAN_DB_HOST") or "mssql"
PORT = int(os.environ.get("RAHKARAN_PORT") or os.environ.get("RAHKARAN_DB_PORT") or 1433)
DB = os.environ.get("RAHKARAN_DB") or os.environ.get("RAHKARAN_DB_NAME") or "MehvarGostar"


def log(message: str) -> None:
    print(f"[ensure-layer {datetime.now():%H:%M:%S}] {message}", flush=True)


def sa_password() -> str:
    path = os.environ.get("RAHKARAN_SA_PASSWORD_FILE")
    if path:
        with open(path, encoding="utf-8") as secret:
            return secret.read().rstrip("\r\n")
    return os.environ.get("RAHKARAN_SA_PASSWORD", "")


def increment_files() -> list[str]:
    names = sorted(n for n in os.listdir(HERE) if n[:2] in INCREMENT_PREFIXES and n.endswith(".sql"))
    return [os.path.join(HERE, n) for n in names] + [os.path.join(HERE, "descriptions.py")]


def signature() -> str:
    digest = hashlib.sha256()
    for path in increment_files():
        digest.update(os.path.basename(path).encode())
        with open(path, "rb") as handle:
            digest.update(handle.read())
    return digest.hexdigest()


def connect(password: str, database: str = "master"):
    return pymssql.connect(HOST, user="sa", password=password, database=database, port=PORT, charset="UTF-8", login_timeout=15, autocommit=True)


def wait_for_server(password: str):
    deadline = time.time() + WAIT_SECONDS
    last = ""
    while time.time() < deadline:
        try:
            return connect(password)
        except Exception as exc:  # noqa: BLE001 — server still starting / wrong host
            last = str(exc)[:120]
            if "Login failed" in last:  # wrong SA password never fixes itself: fail loudly (and keep the hints back)
                raise
            time.sleep(5)
    log(f"SQL Server not reachable after {WAIT_SECONDS}s ({last}) — skipping; run again later")
    return None


def main() -> int:
    password = sa_password()
    if not password:
        log("no RAHKARAN_SA_PASSWORD(_FILE) in this container — cannot update the layer (apply once manually: python sql/rahkaran/apply.py 41 descr). The chat may reference views that are missing until this is fixed.")
        return 1
    try:
        master = wait_for_server(password)
    except Exception as exc:  # noqa: BLE001 — authentication failure
        log(f"SQL Server rejected the SA login ({str(exc)[:80]}) — check RAHKARAN_SA_PASSWORD(_FILE). The chat may reference views that are missing until this is fixed.")
        return 1
    if master is None:
        return 0
    cur = master.cursor()
    cur.execute("SELECT state_desc FROM sys.databases WHERE name = %s", (DB,))
    row = cur.fetchone()
    if not row or row[0] != "ONLINE":
        log(f"database {DB} is not there yet — the first backup restore (refresh) builds the whole layer incl. these views")
        return 0
    live = connect(password, DB)
    lcur = live.cursor()
    lcur.execute("SELECT CASE WHEN OBJECT_ID('ai.ledger_lines') IS NULL THEN 0 ELSE 1 END")
    if not lcur.fetchone()[0]:
        log("the base `ai` layer is not applied yet — the next refresh applies everything; nothing to do")
        return 0
    live.close()

    wanted = signature()
    cur.execute("IF OBJECT_ID('dbo.orbit_layer_state') IS NULL CREATE TABLE dbo.orbit_layer_state (id int PRIMARY KEY, signature nvarchar(100), applied_at datetime2)")
    cur.execute("SELECT signature FROM dbo.orbit_layer_state WHERE id = 1")
    marker = cur.fetchone()
    if marker and marker[0] == wanted:
        log("layer increments are already applied — nothing to do")
        return 0

    log(f"applying increments {', '.join(os.path.basename(p) for p in increment_files())} to {DB} …")
    env = {**os.environ, "RAHKARAN_HOST": HOST, "RAHKARAN_PORT": str(PORT), "RAHKARAN_DB": DB, "RAHKARAN_SA_PASSWORD": password, "RAHKARAN_SKIP_TF4138": "1"}
    result = subprocess.run([sys.executable, os.path.join(HERE, "apply.py"), *INCREMENT_PREFIXES, "descr"], env=env, text=True, capture_output=True)
    for line in (result.stdout or "").splitlines()[-8:]:
        log(f"apply: {line}")
    if result.returncode != 0:
        for line in (result.stderr or "").splitlines()[-6:]:
            log(f"apply stderr: {line}")
        log("FAILED — the database was left as it was (apply.py restores READ_ONLY). The chat may reference views that are missing until this is fixed.")
        return 1
    cur.execute("DELETE FROM dbo.orbit_layer_state WHERE id = 1")
    cur.execute("INSERT INTO dbo.orbit_layer_state (id, signature, applied_at) VALUES (1, %s, SYSUTCDATETIME())", (wanted,))
    log("applied and recorded")
    return 0


if __name__ == "__main__":
    soft = "--soft-fail" in sys.argv
    try:
        code = main()
    except Exception as exc:  # noqa: BLE001 — never crash the deploy; the message is the report
        log(f"unexpected error: {type(exc).__name__}: {str(exc)[:200]}")
        code = 1
    if code and soft:
        log("soft-fail: exiting 0 so the stack starts; fix the cause and re-run `docker compose up -d` (idempotent)")
        code = 0
    sys.exit(code)
