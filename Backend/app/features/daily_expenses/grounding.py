"""Known-names context for the cleaning model (layer 1).

Petty-cash holders are a SMALL closed set (~23) and most «در وجه» names are one of them, and the registered project names
are a small set too — so instead of letting the model guess a mangled name («ضء د نی کردستانی»), it is shown the real
names and asked to pick one when the spoken text clearly sounds like it. The model's pick is only ever a proposal: the
service validates it against the real account titles and flags it (`list_match`) for the user's confirmation.
"""

from dataclasses import dataclass, field

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.features.daily_payments.models import DpProjectCode


@dataclass
class HolderName:
    code: str
    title: str  # the real dl account title
    display: str | None  # how accountants write the name in descriptions («کریمی-شهابی»); None = no recent example


@dataclass
class Grounding:
    holders: list[HolderName] = field(default_factory=list)
    projects: list[str] = field(default_factory=list)

    def display_by_code(self) -> dict[str, str]:
        return {h.code: h.display for h in self.holders if h.display}  # only REAL house style; never the long account title

    def prompt_block(self) -> str:
        if not self.holders and not self.projects:
            return ""
        lines = ["فهرست شناخته‌شده (برای اصلاح غلط‌های تشخیص گفتار):"]
        if self.holders:
            lines.append(
                "تنخواه‌دارها — «در وجه» معمولاً یکی از این‌هاست. اگر نام گفته‌شده از نظر تلفظ/املا واضحاً شبیه یکی از آن‌هاست "
                "(حتی با حرف‌های جاافتاده یا کلمه‌های تکه‌تکه)، payee را همان «نام در شرح» بگذار و payee_title را "
                "عیناً «عنوان حساب» همان ردیف؛ اگر مطمئن نیستی payee را همان‌طور که شنیدی بنویس و payee_title=null:"
            )
            lines += [f"- نام در شرح: {h.display or h.title} | عنوان حساب: {h.title}" for h in self.holders]
        if self.projects:
            lines.append("پروژه‌های ثبت‌شده (اگر پروژه‌ی گفته‌شده شبیه یکی است همان را در project بنویس): " + " ، ".join(self.projects))
        return "\n".join(lines)


async def build_grounding(session: AsyncSession, reader, max_projects: int = 80) -> Grounding:
    """Holders come from Rahkaran (`ai.petty_cash_balances` + their real description style); projects from the shared mapping."""
    candidates = {c.dl_code: c.dl_title for c in await reader.candidates()}
    codes = sorted(c for c in await reader.tanhoh_codes() if c in candidates)
    display = await reader.tanhoh_display_names(codes) if codes else {}
    holders = [HolderName(code, candidates[code], display.get(code)) for code in codes]
    rows = (await session.execute(select(DpProjectCode).where(DpProjectCode.enabled.is_(True)).order_by(DpProjectCode.project_name_norm))).scalars().all()
    projects = list(dict.fromkeys(r.project_name_norm for r in rows))[:max_projects]
    return Grounding(holders, projects)
