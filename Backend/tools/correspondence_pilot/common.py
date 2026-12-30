"""Phase 0 pilot of the correspondence module (see .agents/correspondence-plan.md). Throw-away code, not imported by the app.

All inputs and outputs are confidential company data and stay under eval/correspondence_pilot/ (gitignored).
"""

import json
import re
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "eval" / "correspondence_pilot"
ARCHIVE = ROOT.parent / "Assets" / "UploadBK[11].zip"
CONTAINER = "farzin-explore-mssql"


def sql_json(query: str) -> list[dict]:
    """Runs a SELECT ... FOR JSON PATH against the temporary Farzin database."""
    password = (OUT / "sa.pw").read_text().strip()
    cmd = ["docker", "exec", "-i", CONTAINER, "/opt/mssql-tools18/bin/sqlcmd", "-C", "-S", "localhost", "-U", "sa",
           "-P", password, "-d", "eOrg", "-y", "0", "-Q", f"set nocount on; {query} for json path"]
    text = subprocess.run(cmd, capture_output=True, check=True, text=True).stdout.replace("\n", "")
    if text.startswith("Msg "):
        raise RuntimeError(text[:500])
    return json.loads(text) if text else []


def load(name: str):
    return json.loads((OUT / name).read_text(encoding="utf-8"))


def save(name: str, value) -> None:
    (OUT / name).write_text(json.dumps(value, ensure_ascii=False, indent=1), encoding="utf-8")


_DIGITS = str.maketrans("۰۱۲۳۴۵۶۷۸۹٠١٢٣٤٥٦٧٨٩", "01234567890123456789")


def clean(text: str | None) -> str:
    return (text or "").replace("ي", "ی").replace("ك", "ک").translate(_DIGITS).strip()


def html_to_text(html: str | None) -> str:
    from html import unescape

    html = re.sub(r"(?is)<(style|script)[^>]*>.*?</\1>", " ", html or "")
    html = re.sub(r"(?i)</(div|p|tr|li|h\d|table)>|<br[^>]*>", "\n", html)
    text = unescape(re.sub(r"<[^>]+>", " ", html)).replace("\xa0", " ")
    return "\n".join(line for line in (re.sub(r"[ \t]+", " ", l).strip() for l in text.splitlines()) if line)
