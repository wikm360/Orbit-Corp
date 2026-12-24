"use client";

import { useCallback, useEffect, useState } from "react";
import { Button } from "@/shared/components/ui/Button";
import { formatQuotaReset, friendlyErrorMessage } from "@/shared/lib/errorMessages";
import type { QuotaWindowName, User, UserQuota } from "@/shared/types";
import { ProgressBar, StatusPill } from "@/shared/ui";
import { adminApi } from "../api/adminApi";
import { Disclosure, Field, Notice } from "./ui";
import { WINDOW_LABEL, parseAmount, usd } from "../lib/quotaFormat";

const NAMES: QuotaWindowName[] = ["five_hour", "weekly", "monthly"];

/** Dollar quota of one user: the three windows (used / cap) for everyone who may see it; super admins can also set a per-user
 *  exception (an empty cap follows the role's plan; "نامحدود" removes every cap). The server enforces the same rules. */
export function UserQuotaControls({ user, canEdit }: { user: User; canEdit: boolean }) {
  const [quota, setQuota] = useState<UserQuota | null>(null);
  const [fields, setFields] = useState<Record<QuotaWindowName, string>>({ five_hour: "", weekly: "", monthly: "" });
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  const load = useCallback(async () => {
    try {
      const data = await adminApi.userQuota(user.id);
      setQuota(data);
      setFields(Object.fromEntries(data.windows.map((w) => [w.name, w.overridden && w.limit_usd !== null ? String(w.limit_usd) : ""])) as Record<QuotaWindowName, string>);
      setError(null);
    } catch (err) { setError(friendlyErrorMessage(err, "دریافت سهمیه‌ی دلاری ناموفق بود.")); }
  }, [user.id]);
  useEffect(() => { const timer = window.setTimeout(() => void load(), 0); return () => window.clearTimeout(timer); }, [load]);

  async function save(unlimited: boolean) {
    const values = NAMES.map((name) => parseAmount(fields[name]));
    if (values.some((v) => v !== null && (Number.isNaN(v) || v <= 0))) { setError("هر سقف باید عدد مثبت (دلار) یا خالی باشد."); return; }
    setBusy(true);
    try {
      setQuota(await adminApi.setUserQuota(user.id, { five_hour_usd: values[0] ?? null, weekly_usd: values[1] ?? null, monthly_usd: values[2] ?? null, unlimited }));
      setError(null);
      await load();
    } catch (err) { setError(friendlyErrorMessage(err, "ذخیره ناموفق بود.")); } finally { setBusy(false); }
  }

  if (user.role === "super_admin") return null;
  if (!quota) return error ? <Notice>{error}</Notice> : <div className="ad-empty">در حال دریافت سهمیه…</div>;

  return <div className="space-y-3">
    <div className="flex flex-wrap items-center gap-2">
      {quota.unlimited && <StatusPill tone="violet">نامحدود (استثنا)</StatusPill>}
      {!quota.enforced && <StatusPill>فقط پایش — اعمال نمی‌شود</StatusPill>}
    </div>
    <div className="ad-grid-3">{quota.windows.map((w) => {
      const percent = w.limit_usd ? Math.min(100, Math.round((w.used_usd / w.limit_usd) * 100)) : 0;
      return <div key={w.name} className="ad-meter-card">
        <div className="ad-meter-card__head"><p className="ad-meter-card__label">{WINDOW_LABEL[w.name]}{w.overridden ? " · استثنا" : ""}</p><p className="ad-meter-card__value">{usd(w.used_usd)}</p></div>
        {w.limit_usd !== null
          ? <ProgressBar value={percent} label={`${WINDOW_LABEL[w.name]} ${user.email}`} tone={w.exhausted ? "danger" : percent >= 80 ? "violet" : "mint"} />
          : <p className="ad-meter-card__sub">بدون سقف</p>}
        {w.limit_usd !== null && <p className={`ad-meter-card__sub${w.exhausted ? " ad-meter-card__sub--danger" : ""}`}>{w.exhausted ? `تمام شده ${formatQuotaReset(w.resets_at)}` : `از ${usd(w.limit_usd)}`}</p>}
      </div>;
    })}</div>
    {canEdit && <Disclosure title="ویرایش سقف این کاربر" meta="خالی = طبق پلن نقش">
      <div className="ad-form-row">
        {NAMES.map((name) => <Field key={name} label={`${WINDOW_LABEL[name]} (دلار)`}><input className="ad-input" aria-label={`سقف ${WINDOW_LABEL[name]} ${user.email} (دلار)`} inputMode="decimal" placeholder="طبق پلن" value={fields[name]} onChange={(event) => setFields((c) => ({ ...c, [name]: event.target.value }))} /></Field>)}
      </div>
      <div className="flex flex-wrap gap-2">
        <Button type="button" size="sm" variant="secondary" disabled={busy} onClick={() => void save(false)}>ذخیرهٔ استثنا</Button>
        <Button type="button" size="sm" variant="ghost" disabled={busy} onClick={() => void save(true)}>نامحدود کردن</Button>
        <Button type="button" size="sm" variant="ghost" disabled={busy} onClick={() => { setFields({ five_hour: "", weekly: "", monthly: "" }); void adminApi.setUserQuota(user.id, { five_hour_usd: null, weekly_usd: null, monthly_usd: null, unlimited: false }).then(load).catch((err) => setError(friendlyErrorMessage(err))); }}>بازگشت به پلن</Button>
      </div>
    </Disclosure>}
    {error && <Notice>{error}</Notice>}
  </div>;
}
