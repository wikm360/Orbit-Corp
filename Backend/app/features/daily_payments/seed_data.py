"""Initial project → level-5 code mapping, transcribed from `eval/milad2/codes.txt` (owner-provided seed).

All current projects have a mapping (R5); a project missing here stays empty with a warning, never a blocker.
NOTE: 661289 from the owner file does not exist in Rahkaran dl_accounts; the real account for the
«سایت گردشگری-باغی جگین» project is 661287 (verified: «احداث راه های ارتباطی و سایر زیر ساخت های سایت
گردشگری طبیعی - باغی جگین»). Unmapped projects are auto-searched against these 66xxxx accounts at run time.
"""

from app.core.text_normalization import norm_key

SEED_PROJECT_CODES: list[tuple[str, str]] = [
    ("چنگوله", "661279"),
    ("آسفالت معابر سیرجان", "661284"),
    ("سیرجان-قطروئیه", "661265"),
    ("زرند-سیریز", "661285"),
    ("دفترمرکزی", "661070"),
    ("سایت گردشگری-باغی جگین", "661287"),
]

SEED_PROJECT_CODES_NORM: dict[str, str] = {
    norm_key(name): code for name, code in SEED_PROJECT_CODES
}
