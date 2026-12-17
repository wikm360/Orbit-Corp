"use client";

import { Switch } from "antd";
import { LogOut, RefreshCw } from "lucide-react";
import { useRouter } from "next/navigation";
import { useCallback, useEffect, useState } from "react";

import { adminApi } from "@/features/admin/api/adminApi";
import { authApi } from "@/features/auth/api/authApi";
import { useAuthStore } from "@/features/auth/hooks/useAuthStore";
import { Badge } from "@/shared/components/ui/Badge";
import { Button } from "@/shared/components/ui/Button";
import { formatQuotaReset, friendlyErrorMessage } from "@/shared/lib/errorMessages";
import { EFFECT_NAMES, setEffects, useEffects, type EffectName } from "@/shared/lib/uiEffects";
import type { MyUsage, QuotaWindow, User, UserQuota } from "@/shared/types";
import { cn } from "@/shared/lib/utils";

import "../profile.css";

const ROLE_LABEL = { super_admin: "مدیر ارشد سازمان", admin: "مدیر سازمان", user: "عضو سازمان" } as const;
const WINDOW_LABEL = { five_hour: "۵ ساعت اخیر", weekly: "۷ روز اخیر", monthly: "ماه شمسی جاری" } as const;
const WINDOW_HINT = { five_hour: "پنجرهٔ شناور", weekly: "پنجرهٔ شناور", monthly: "از اول ماه شمسی" } as const;
const PURPOSE_LABEL: Record<string, string> = {
  chat: "چت و دستیار",
  sql: "پرس‌وجوی مالی",
  rerank: "رتبه‌بندی جست‌وجو",
  vr_agent: "گزارش حجم",
  ocr: "خواندن اسناد (OCR)",
  embedding: "ایندکس اسناد",
};
const ACCESS_LABEL: [keyof NonNullable<ReturnType<typeof useAuthStore.getState>["user"]>, string][] = [
  ["accounting_access", "ابزارهای حسابداری"],
  ["budget_management_access", "مدیریت بودجه"],
  ["technical_office_access", "دفتر فنی"],
  ["daily_payments_access", "پرداختی‌های روزانه"],
  ["workspace_access", "مدیریت پروژه‌ها و تیم‌ها"],
  ["user_management_access", "مدیریت کاربران"],
];

const EFFECT_COPY: Record<EffectName, { title: string; hint: string }> = {
  cursor: { title: "نشانگر سفارشی ماوس", hint: "حلقه‌ای که ماوس را دنبال می‌کند. خاموش باشد نشانگر معمولی سیستم دیده می‌شود." },
  grid: { title: "پس‌زمینهٔ نقطه‌ای تعاملی", hint: "شبکهٔ نقطه‌هایی که با حرکت ماوس و کلیک واکنش نشان می‌دهد." },
  glow: { title: "درخشش پس‌زمینه", hint: "لکه‌های نورانی محو و متحرک پشت صفحه." },
};

const usd = (value: number) =>
  `${value.toLocaleString("fa-IR", { minimumFractionDigits: 2, maximumFractionDigits: Math.abs(value) < 1 && value !== 0 ? 4 : 2 })} دلار`;

function Meter({ percent, tone, label }: { percent: number; tone: "ok" | "warn" | "bad"; label: string }) {
  return (
    <div className="pf-meter" role="progressbar" aria-label={label} aria-valuemin={0} aria-valuemax={100} aria-valuenow={percent} data-tone={tone}>
      <span style={{ width: `${percent}%` }} />
    </div>
  );
}

function QuotaWindowCell({ window: quotaWindow }: { window: QuotaWindow }) {
  const limit = quotaWindow.limit_usd;
  const percent = limit ? Math.min(100, Math.round((quotaWindow.used_usd / limit) * 100)) : 0;
  const tone = quotaWindow.exhausted ? "bad" : percent >= 80 ? "warn" : "ok";
  return (
    <div className="pf-window">
      <div className="pf-window__head">
        <h3>{WINDOW_LABEL[quotaWindow.name]}</h3>
        <span>{WINDOW_HINT[quotaWindow.name]}</span>
      </div>
      <p className="pf-window__value">{usd(quotaWindow.used_usd)}</p>
      {limit !== null ? (
        <>
          <Meter percent={percent} tone={tone} label={`مصرف ${WINDOW_LABEL[quotaWindow.name]}`} />
          <p className="pf-window__detail">
            {percent.toLocaleString("fa-IR")}٪ از سقف {usd(limit)} · باقی‌مانده <strong>{usd(Math.max(limit - quotaWindow.used_usd, 0))}</strong>
          </p>
          {quotaWindow.exhausted && <p className="pf-window__alert">این سقف تمام شده است؛ {formatQuotaReset(quotaWindow.resets_at) || "کمی بعد"} می‌توانید ادامه دهید.</p>}
        </>
      ) : (
        <p className="pf-window__detail">بدون سقف</p>
      )}
    </div>
  );
}

/** On/off switches for the decorative effects; remembered per browser, applied on every visit. */
function EffectsCard() {
  const effects = useEffects();
  const allOff = EFFECT_NAMES.every((name) => !effects[name]);
  return (
    <section className="pf-card" aria-labelledby="pf-fx">
      <div className="pf-card__head">
        <div>
          <h2 id="pf-fx">جلوه‌های تصویری</h2>
          <p>اگر سایت روی سیستم شما کند است، این‌ها را خاموش کنید. انتخاب شما روی همین مرورگر ذخیره می‌شود.</p>
        </div>
        <Button
          variant="secondary"
          size="sm"
          onClick={() => setEffects({ cursor: allOff, grid: allOff, glow: allOff })}
        >
          {allOff ? "فعال‌سازی همه" : "حالت سبک (خاموش‌کردن همه)"}
        </Button>
      </div>
      <ul className="pf-effects">
        {EFFECT_NAMES.map((name) => (
          <li key={name}>
            <div>
              <label htmlFor={`fx-${name}`}>{EFFECT_COPY[name].title}</label>
              <p>{EFFECT_COPY[name].hint}</p>
            </div>
            <Switch id={`fx-${name}`} checked={effects[name]} onChange={(checked) => setEffects({ [name]: checked })} />
          </li>
        ))}
      </ul>
    </section>
  );
}

/** سوییچ حساب: مدیر ارشد بدون رمز عبور وارد حساب هر کاربر می‌شود (impersonate) و هر زمان می‌خروج.
 *  backend فقط به super_admin اجازه می‌دهد؛ بنر «بازگشت» تا وقتی نشست سوییچ فعال است دیده می‌شود. */
function UserSwitcherCard() {
  const router = useRouter();
  const user = useAuthStore((state) => state.user);
  const originalSession = useAuthStore((state) => state.originalSession);
  const startImpersonation = useAuthStore((state) => state.startImpersonation);
  const stopImpersonationSession = useAuthStore((state) => state.stopImpersonationSession);
  const [users, setUsers] = useState<User[]>([]);
  const [listState, setListState] = useState<"idle" | "loading" | "error">("idle");
  const [pickerOpen, setPickerOpen] = useState(false);
  const [search, setSearch] = useState("");
  const [busyUserId, setBusyUserId] = useState<string | null>(null);
  const [stopping, setStopping] = useState(false);
  const [switchError, setSwitchError] = useState<string | null>(null);

  const isImpersonating = Boolean(originalSession || user?.is_impersonated);
  const isSuperAdmin = user?.role === "super_admin" || originalSession?.user?.role === "super_admin";

  const loadUsers = useCallback(async () => {
    setListState("loading");
    try {
      setUsers(await adminApi.listUsers());
      setListState("idle");
    } catch {
      setListState("error");
    }
  }, []);

  function openPicker() {
    setPickerOpen((current) => !current);
    if (!pickerOpen && users.length === 0) void loadUsers();
  }

  async function switchTo(target: User) {
    if (target.id === user?.id) return;
    setBusyUserId(target.id);
    setSwitchError(null);
    try {
      const session = await adminApi.impersonateUser(target.id);
      startImpersonation(session.access_token, session.refresh_token, session.user);
      router.push("/chat");
      router.refresh();
    } catch (err) {
      setSwitchError(friendlyErrorMessage(err, "تغییر حساب کاربری ناموفق بود."));
      setBusyUserId(null);
    }
  }

  async function stopSession() {
    setStopping(true);
    try {
      // اگر فراخوانی خروج شکست خورد هم نشست محلی را می‌بندیم؛ خطای ۴۰۱ یعنی نشست سمت سرور تمام شده.
      const session = await adminApi.stopImpersonation().catch(() => null);
      if (session) stopImpersonationSession(session.access_token, session.refresh_token, session.user);
      else stopImpersonationSession();
      router.push("/profile");
      router.refresh();
    } finally {
      setStopping(false);
    }
  }

  if (!isSuperAdmin && !isImpersonating) return null;

  const filtered = (() => {
    const query = search.trim().toLocaleLowerCase("fa-IR");
    if (!query) return users;
    return users.filter(
      (candidate) =>
        candidate.email.toLocaleLowerCase("fa-IR").includes(query) ||
        (candidate.full_name ?? "").toLocaleLowerCase("fa-IR").includes(query) ||
        (ROLE_LABEL[candidate.role] ?? "").includes(query)
    );
  })();
  const impersonatorEmail = user?.impersonator_email || originalSession?.user?.email || "مدیر ارشد";

  return (
    <section className="pf-card" aria-labelledby="pf-imp">
      <div className="pf-card__head">
        <div>
          <h2 id="pf-imp">سوییچ حساب کاربری</h2>
          <p>ورود مستقیم به حساب هر کاربر بدون رمز عبور؛ برای پشتیبانی و بررسی مشکلات کاربران.</p>
        </div>
        {!isImpersonating && (
          <Button variant="secondary" size="sm" aria-expanded={pickerOpen} onClick={openPicker}>
            {pickerOpen ? "بستن فهرست" : "انتخاب کاربر"}
          </Button>
        )}
      </div>

      {isImpersonating ? (
        <div className="pf-imp-banner">
          <span>
            در حال مشاهده با حساب <b>{user?.full_name?.trim() || user?.email}</b>
            {user?.full_name && user.email ? <> (<span dir="ltr">{user.email}</span>)</> : null}
            {" · "}
            حساب مدیریت اصلی: <b dir="ltr">{impersonatorEmail}</b>
          </span>
          <Button variant="secondary" size="sm" onClick={() => void stopSession()} isLoading={stopping}>
            بازگشت به حساب مدیریت
          </Button>
        </div>
      ) : (
        pickerOpen && (
          <>
            <input
              type="text"
              value={search}
              onChange={(event) => setSearch(event.target.value)}
              placeholder="جست‌وجوی نام، ایمیل یا نقش…"
              className="pf-imp-search"
              aria-label="جست‌وجوی کاربر"
            />
            {switchError && <p className="pf-imp-error" role="alert">{switchError}</p>}
            <div className="pf-imp-list">
              {listState === "loading" && users.length === 0 ? (
                <p className="pf-note">در حال دریافت فهرست کاربران…</p>
              ) : listState === "error" ? (
                <p className="pf-imp-error" role="alert">
                  خطا در دریافت فهرست کاربران.
                  <Button variant="ghost" size="sm" onClick={() => void loadUsers()}>تلاش دوباره</Button>
                </p>
              ) : filtered.length === 0 ? (
                <p className="pf-note">کاربری با این مشخصات پیدا نشد.</p>
              ) : (
                filtered.map((candidate) => {
                  const isCurrent = candidate.id === user?.id;
                  const isBusy = busyUserId === candidate.id;
                  return (
                    <button
                      key={candidate.id}
                      type="button"
                      disabled={isCurrent || isBusy}
                      onClick={() => void switchTo(candidate)}
                      className={cn("pf-imp-user", isCurrent && "pf-imp-user--current")}
                    >
                      <span className="pf-imp-avatar" aria-hidden="true">
                        {(candidate.full_name || candidate.email).slice(0, 1).toLocaleUpperCase("fa-IR")}
                      </span>
                      <span className="pf-imp-copy">
                        <span className="pf-imp-name">{candidate.full_name?.trim() || candidate.email}</span>
                        {candidate.full_name && <span className="pf-imp-email" dir="ltr">{candidate.email}</span>}
                      </span>
                      <span className="pf-imp-role">{ROLE_LABEL[candidate.role] ?? candidate.role}</span>
                      {isCurrent && <Badge tone="green">شما</Badge>}
                      {isBusy && <RefreshCw className="h-3.5 w-3.5 animate-spin" aria-label="در حال تغییر حساب" />}
                    </button>
                  );
                })
              )}
            </div>
          </>
        )
      )}
    </section>
  );
}

/** The signed-in user's identity, quota windows and personal usage history. */
export function ProfileScreen() {
  const router = useRouter();
  const user = useAuthStore((state) => state.user);
  const logout = useAuthStore((state) => state.logout);
  const [quota, setQuota] = useState<UserQuota | null>(null);
  const [usage, setUsage] = useState<MyUsage | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);

  const load = useCallback(async () => {
    setLoading(true);
    try {
      const [nextQuota, nextUsage] = await Promise.all([authApi.myQuota(), authApi.myUsage(30)]);
      setQuota(nextQuota);
      setUsage(nextUsage);
      setError(null);
    } catch (err) {
      setError(friendlyErrorMessage(err, "دریافت اطلاعات مصرف ناموفق بود."));
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    const timer = window.setTimeout(() => void load(), 0);
    return () => window.clearTimeout(timer);
  }, [load]);

  function signOut() {
    logout();
    router.replace("/login");
  }

  const name = user?.full_name?.trim() || user?.email || "حساب کاربری";
  const maxDay = Math.max(0, ...(usage?.daily.map((day) => day.cost_usd) ?? []));
  const accesses = user ? ACCESS_LABEL.filter(([key]) => Boolean(user[key])) : [];

  return (
    <main className="pf-shell">
      <header className="pf-head">
        <span className="pf-avatar" aria-hidden="true">{name.slice(0, 1).toLocaleUpperCase("fa-IR")}</span>
        <div className="pf-identity">
          <h1>{name}</h1>
          <p>
            {user?.full_name && <span dir="ltr">{user.email}</span>}
            {user && <Badge tone="green">{ROLE_LABEL[user.role]}</Badge>}
          </p>
        </div>
        <div className="pf-actions">
          <Button variant="secondary" onClick={() => void load()} isLoading={loading} aria-label="به‌روزرسانی اطلاعات مصرف" title="به‌روزرسانی"><RefreshCw className="h-4 w-4" aria-hidden="true" /></Button>
          <Button variant="danger" onClick={signOut}><LogOut className="h-4 w-4" aria-hidden="true" />خروج از حساب</Button>
        </div>
      </header>

      {accesses.length > 0 && (
        <p className="pf-access" aria-label="دسترسی‌های شما">
          <span>دسترسی‌ها:</span>
          {accesses.map(([key, label]) => <Badge key={String(key)} tone="gray">{label}</Badge>)}
        </p>
      )}

      <EffectsCard />

      <UserSwitcherCard />

      {error && (
        <div className="pf-error" role="alert">
          <span>{error}</span>
          <Button variant="ghost" size="sm" onClick={() => void load()} disabled={loading}>تلاش دوباره</Button>
        </div>
      )}

      {loading && !quota && <div className="pf-skeleton" aria-busy="true" aria-label="در حال بارگذاری اطلاعات مصرف" />}

      {quota && (
        <section className="pf-card" aria-labelledby="pf-quota">
          <div className="pf-card__head">
            <div>
              <h2 id="pf-quota">سهمیهٔ مصرف</h2>
              <p>سه سقف هم‌زمان اعمال می‌شود؛ هر کدام زودتر پر شود مصرف را متوقف می‌کند.</p>
            </div>
            {quota.unlimited ? <Badge tone="green">بدون سقف</Badge> : quota.enforced ? <Badge tone="green">سقف اعمال می‌شود</Badge> : <Badge tone="yellow">فقط پایش؛ مسدود نمی‌شوید</Badge>}
          </div>
          {quota.unlimited ? (
            <p className="pf-note">برای حساب شما سقفی تعریف نشده است؛ مصرف‌تان همچنان ثبت می‌شود.</p>
          ) : (
            <div className="pf-windows">{quota.windows.map((quotaWindow) => <QuotaWindowCell key={quotaWindow.name} window={quotaWindow} />)}</div>
          )}
        </section>
      )}

      {usage && (
        <div className="pf-grid">
          <section className="pf-card" aria-labelledby="pf-purpose">
            <div className="pf-card__head">
              <div>
                <h2 id="pf-purpose">مصرف این ماه</h2>
                <p>از {new Date(usage.month.start).toLocaleDateString("fa-IR")} · بر اساس تعرفهٔ سازمان</p>
              </div>
              <strong className="pf-total">{usd(usage.month_used_usd)}</strong>
            </div>
            {usage.by_purpose.length === 0 ? (
              <p className="pf-note">در این ماه مصرفی ثبت نشده است.</p>
            ) : (
              <ul className="pf-purposes">
                {usage.by_purpose.map((row) => {
                  const share = usage.month_used_usd > 0 ? Math.round((row.cost_usd / usage.month_used_usd) * 100) : 0;
                  const label = PURPOSE_LABEL[row.purpose] ?? row.purpose;
                  return (
                    <li key={row.purpose}>
                      <div className="pf-purposes__row">
                        <span>{label}<small>{row.calls.toLocaleString("fa-IR")} فراخوانی</small></span>
                        <strong>{usd(row.cost_usd)}</strong>
                      </div>
                      <Meter percent={share} tone="ok" label={`سهم ${label}`} />
                    </li>
                  );
                })}
              </ul>
            )}
            {usage.setup_pool_usd > 0 && (
              <p className="pf-note">{usd(usage.setup_pool_usd)} از پردازش اسناد پروژه‌هایی که آپلود کرده‌اید از «اعتبار مشترک راه‌اندازی» سازمان پرداخت شده و از سهمیهٔ شخصی شما کم نشده است.</p>
            )}
          </section>

          <section className="pf-card" aria-labelledby="pf-daily">
            <div className="pf-card__head">
              <div>
                <h2 id="pf-daily">مصرف روزانه</h2>
                <p>۳۰ روز اخیر · با نگه‌داشتن ماوس روی هر ستون مبلغ آن روز دیده می‌شود</p>
              </div>
            </div>
            {usage.daily.length === 0 ? (
              <p className="pf-note">در ۳۰ روز اخیر مصرفی ثبت نشده است.</p>
            ) : (
              <div className="pf-bars" role="img" aria-label="نمودار مصرف روزانه در ۳۰ روز اخیر">
                {usage.daily.map((day) => (
                  <span key={day.date} className="pf-bars__item" title={`${new Date(day.date).toLocaleDateString("fa-IR")}: ${usd(day.cost_usd)}`}>
                    <span style={{ height: `${maxDay ? Math.max(4, Math.round((day.cost_usd / maxDay) * 100)) : 4}%` }} />
                  </span>
                ))}
              </div>
            )}
            <p className="pf-foot">هزینه‌ها تخمینی‌اند و بر اساس تعرفهٔ تنظیم‌شدهٔ سازمان محاسبه می‌شوند.</p>
          </section>
        </div>
      )}

      {!loading && !error && !quota && !usage && <p className="pf-note">اطلاعات مصرف برای این حساب در دسترس نیست.</p>}
    </main>
  );
}
