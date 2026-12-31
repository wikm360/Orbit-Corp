"""Registry of delegable capabilities: ONE mechanism for "a super admin may switch X on for a user".

A capability is a named permission stored as a `user_capabilities` row (core table, migration 0062/0063). Adding one is a
single entry here plus a guard where it protects something (`context.has_capability(KEY)` / a `require_*` dependency);
the admin API, the `/me` payload (`capabilities`) and the admin UI's switch list are all driven by this registry.
Kept free of feature imports on purpose.

Transitional note: the six legacy `users.*_access` boolean columns are still dual-written by `admin.service.set_capability`
(`legacy_column`) and still honoured by `User.has_capability`, so a rollback of the code finds consistent data. Drop the
columns (and `legacy_column`) in a later migration once nothing reads them.
"""

from dataclasses import dataclass

PROJECTS_READ_ALL = "projects.read_all"
PROJECTS_READ = "projects.read"  # scoped: read-only access to ONE project or ALL projects of ONE team
ACCOUNTING = "accounting"
BUDGET_MANAGEMENT = "budget_management"
TECHNICAL_OFFICE = "technical_office"
TO_CONTRACTS_READ = "technical_office.contracts.read"
TO_CONTRACTS_WRITE = "technical_office.contracts.write"
TO_STATEMENTS_READ = "technical_office.statements.read"
TO_STATEMENTS_WRITE = "technical_office.statements.write"
TO_INCOMES_READ = "technical_office.incomes.read"
TO_INCOMES_WRITE = "technical_office.incomes.write"
DAILY_PAYMENTS = "daily_payments"
USER_MANAGEMENT = "user_management"
WORKSPACE = "workspace"
DATA_LAB_ANALYST = "data_lab.analyst"
DATA_LAB_VIEW = "data_lab.view"
COMMERCE_READ = "commerce.read"
COMMERCE_WRITE = "commerce.write"
VOLUME_REPORTS = "volume_reports"


@dataclass(frozen=True)
class Capability:
    key: str
    label: str
    description: str
    note: str = ""
    group: str = "features"  # UI section: "features" | "projects"
    # Roles that have it implicitly (the grant is then meaningless and refused).
    implied_roles: tuple[str, ...] = ("super_admin",)
    # Other capabilities that must be held for this one to be granted (revoking a prerequisite revokes dependents).
    requires: tuple[str, ...] = ()
    # Non-empty = the capability is granted per resource (`user_capabilities.scope_type/scope_id`, e.g. "project", "team")
    # through the grants API, never as a plain switch.
    scoped_types: tuple[str, ...] = ()
    # Legacy `users.<column>` (+ `_granted_by/_granted_at`) mirrored on every grant/revoke during the transition.
    legacy_column: str | None = None


_CAPABILITY_LIST = (
    Capability(ACCOUNTING, "دسترسی مالی", "پرس‌وجوی حسابداری راهکاران در چت و داشبورد بودجه", "شامل «پرداختی‌های روزانه» نمی‌شود.", legacy_column="accounting_access"),
    Capability(BUDGET_MANAGEMENT, "مدیریت بودجه", "بارگذاری، بررسی و تأیید نسخه‌های بودجهٔ داشبورد", "دارنده باید دسترسی مالی هم داشته باشد.", requires=(ACCOUNTING,), legacy_column="budget_management_access"),
    Capability(TECHNICAL_OFFICE, "دفتر فنی", "قراردادها، صورت‌وضعیت‌ها و ثبت درآمد", legacy_column="technical_office_access"),
    Capability(TO_CONTRACTS_READ, "قراردادها: فقط خواندن", "مشاهده و خروجی گرفتن از قراردادها"),
    Capability(TO_CONTRACTS_WRITE, "قراردادها: خواندن و نوشتن", "ساخت، ویرایش، حذف و ورود گروهی قراردادها", requires=(TO_CONTRACTS_READ,)),
    Capability(TO_STATEMENTS_READ, "صورت‌وضعیت‌ها: فقط خواندن", "مشاهده و خروجی گرفتن از صورت‌وضعیت‌ها"),
    Capability(TO_STATEMENTS_WRITE, "صورت‌وضعیت‌ها: خواندن و نوشتن", "ساخت، ویرایش، حذف و ورود گروهی صورت‌وضعیت‌ها", requires=(TO_STATEMENTS_READ,)),
    Capability(TO_INCOMES_READ, "درآمدها: فقط خواندن", "مشاهده و خروجی گرفتن از ثبت درآمدها و نامه‌ها"),
    Capability(TO_INCOMES_WRITE, "درآمدها: خواندن و نوشتن", "ثبت، ویرایش، حذف، ورود و نهایی‌سازی درآمدها", requires=(TO_INCOMES_READ,)),
    Capability(DAILY_PAYMENTS, "پرداختی‌های روزانه", "تبدیل فایل اکسل به سند حسابداری", "مستقل از دسترسی مالی؛ هزینهٔ AI به‌نام سازنده ثبت می‌شود.", legacy_column="daily_payments_access"),
    Capability(WORKSPACE, "مدیریت فضای کاری", "ساخت تیم و پروژه و مدیریت اعضا (بدون دسترسی به محتوای پروژه‌ها)", "مدیران همیشه دارند.", implied_roles=("super_admin", "admin"), legacy_column="workspace_access"),
    Capability(USER_MANAGEMENT, "مدیریت کاربران", "ساخت و ویرایش کاربران عادی، ریست رمز و حذف", "مناسب تیم IT؛ بدون دسترسی به بقیهٔ پنل مدیریت.", legacy_column="user_management_access"),
    Capability(DATA_LAB_ANALYST, "تحلیلگر آزمایشگاه داده", "بارگذاری، بازخوانی و اصلاح داده‌های آزمایشگاه آنالیز داده", "همه‌ی شرکت‌ها و پروژه‌ها را می‌بیند."),
    Capability(DATA_LAB_VIEW, "مشاهده‌ی آزمایشگاه داده", "دیدن داده‌های همه‌ی شرکت‌ها و پروژه‌ها در آزمایشگاه (فقط خواندنی)", "برای مدیرعامل و مدیر فنی."),
    Capability(COMMERCE_READ, "بازرگانی: مشاهده", "دیدن خریدها، فروش‌ها، موجودی انبار و خروجی گرفتن"),
    Capability(COMMERCE_WRITE, "بازرگانی: ثبت و ویرایش", "ثبت، ویرایش و ابطال خرید و فروش و تعریف کالا و طرف‌حساب", requires=(COMMERCE_READ,)),
    Capability(VOLUME_REPORTS, "گزارشات", "گزارش حجم عملیات و داشبورد پایش، و پرسیدن ارقام آن‌ها در چت", "فقط گزارش پروژه‌هایی که کاربر عضو آن‌هاست."),
    Capability(
        PROJECTS_READ_ALL,
        "مشاهدهٔ همهٔ پروژه‌ها (فقط خواندنی)",
        "دیدن اسناد همهٔ پروژه‌های عمومی و انتخاب آن‌ها در چت هوش مصنوعی، بدون امکان نوشتن",
        "پروژه‌های «خصوصی» و حافظه و چت گروهی پروژه‌ها شامل نمی‌شوند.",
        group="projects",
        implied_roles=("super_admin", "admin"),
    ),
    Capability(
        PROJECTS_READ,
        "مشاهدهٔ پروژه یا تیم مشخص (فقط خواندنی)",
        "دیدن اسناد یک پروژه یا همهٔ پروژه‌های یک تیم، حتی اگر خصوصی باشند و کاربر عضو آن‌ها نباشد",
        "فقط خواندنی؛ بدون نوشتن، حافظه و چت گروهی.",
        group="projects",
        implied_roles=("super_admin", "admin"),
        scoped_types=("project", "team"),
    ),
)

CAPABILITIES: dict[str, Capability] = {cap.key: cap for cap in _CAPABILITY_LIST}


def get_capability(key: str) -> Capability | None:
    return CAPABILITIES.get(key)


def dependents_of(key: str) -> list[Capability]:
    """Capabilities that require `key` (revoked together with it)."""
    return [cap for cap in CAPABILITIES.values() if key in cap.requires]
