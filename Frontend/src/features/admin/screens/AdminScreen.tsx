"use client";

import { FormEvent, useMemo, useState } from "react";
import { Badge } from "@/shared/components/ui/Badge";
import { Button } from "@/shared/components/ui/Button";
import { Input } from "@/shared/components/ui/Input";
import { Select } from "@/shared/components/ui/Select";
import { MultiSelect, MultiSelectOption } from "@/shared/components/ui/MultiSelect";
import { useAuthStore } from "@/features/auth/hooks/useAuthStore";
import { User, UserRole } from "@/shared/types";
import { TokenQuotaControls } from "../components/TokenQuotaControls";
import { BackupAdminPanel } from "../components/BackupAdminPanel";
import { BrandingPanel } from "../components/BrandingPanel";
import { RahkaranDbPanel } from "../components/RahkaranDbPanel";
import { QuotaAdminPanel } from "../components/QuotaAdminPanel";
import { UserQuotaControls } from "../components/UserQuotaControls";
import { DocumentAdminTable } from "../components/DocumentAdminTable";
import { useAdmin } from "../hooks/useAdmin";

const ROLE_LABEL: Record<UserRole, string> = { super_admin: "مدیر ارشد", admin: "مدیر", user: "کاربر" };
const TEAM_ROLE_OPTIONS = [{ value: "member", label: "عضو" }, { value: "leader", label: "سرپرست" }];
const USER_ROLE_OPTIONS = [{ value: "user", label: "کاربر" }, { value: "admin", label: "مدیر" }, { value: "super_admin", label: "مدیر ارشد" }];

/** The delegable accesses of one user (backend refuses what is filtered out here: super_admin targets and admins for workspace). */
function accessOptions(user: User): MultiSelectOption[] {
  const options: MultiSelectOption[] = [
    { value: "accounting", label: "دسترسی مالی", description: "ابزار پرس‌وجوی حسابداری راهکاران در چت و داشبورد بودجه" },
    { value: "technical_office", label: "دفتر فنی", description: "قراردادها، صورت‌وضعیت‌ها و ثبت درآمد" },
    { value: "daily_payments", label: "پرداختی‌های روزانه", description: "صفحه‌ی پرداختی‌های روزانه؛ مستقل از دسترسی مالی" },
  ];
  if (user.accounting_access) options.push({ value: "budget_management", label: "مدیریت بودجه", description: "بارگذاری و تأیید نسخه‌های بودجه‌ی داشبورد" });
  if (user.role === "user") options.push({ value: "workspace", label: "مدیریت فضای کاری", description: "ساخت تیم/پروژه و مدیریت اعضا" });
  options.push({ value: "user_management", label: "مدیریت کاربران", description: "ساخت و ویرایش کاربران عادی" });
  return options;
}

function accessValues(user: User): string[] {
  const values: string[] = [];
  if (user.accounting_access) values.push("accounting");
  if (user.technical_office_access) values.push("technical_office");
  if (user.daily_payments_access) values.push("daily_payments");
  if (user.budget_management_access) values.push("budget_management");
  if (user.role === "user" && user.workspace_access) values.push("workspace");
  if (user.user_management_access) values.push("user_management");
  return values;
}

export function AdminScreen() {
  const currentUser = useAuthStore((state) => state.user);
  const { users, teams, memberships, isLoading, isMutating, error, refresh, createTeam, assignUserToTeam, removeUserFromTeam, setUserRole, setAccountingAccess, setUserManagementAccess, setWorkspaceAccess, setTokenLimit, extendTokenLimit, resetTokenUsage, setTechnicalOfficeAccess, setDailyPaymentsAccess, setBudgetManagementAccess} = useAdmin();
  const [newTeamName, setNewTeamName] = useState("");
  const [selectedUser, setSelectedUser] = useState<Record<string, string>>({});
  const [selectedRole, setSelectedRole] = useState<Record<string, "leader" | "member">>({});

  const isSuperAdmin = currentUser?.role === "super_admin";

  /** One handler per access key; the hook's `mutate` refreshes users after each toggle. */
  const accessActions = useMemo(() => ({
    accounting: setAccountingAccess,
    technical_office: setTechnicalOfficeAccess,
    daily_payments: setDailyPaymentsAccess,
    budget_management: setBudgetManagementAccess,
    workspace: setWorkspaceAccess,
    user_management: setUserManagementAccess,
  }), [setAccountingAccess, setTechnicalOfficeAccess, setDailyPaymentsAccess, setBudgetManagementAccess, setWorkspaceAccess, setUserManagementAccess]);

  async function handleCreateTeam(event: FormEvent) {
    event.preventDefault();
    if (!newTeamName.trim()) return;
    try { await createTeam(newTeamName.trim()); setNewTeamName(""); } catch { /* Error is shown in the panel. */ }
  }

  if (isLoading) return <main className="mx-auto max-w-6xl p-6 text-sm text-gray-500">در حال بارگذاری پنل مدیریت...</main>;

  return <main className="mx-auto max-w-6xl space-y-6 p-4 sm:p-6 lg:p-8">
    <div className="flex items-center justify-between gap-3">
      <div><h1 className="text-2xl font-bold text-gray-900">پنل مدیریت</h1><p className="mt-1 text-sm text-gray-500">کاربران، تیم‌ها و اسناد سازمان</p></div>
      <Button type="button" variant="ghost" size="sm" onClick={() => void refresh()} disabled={isMutating}>به‌روزرسانی</Button>
    </div>
    {error && <p role="alert" className="rounded-xl bg-red-50 p-3 text-sm text-red-700">{error}</p>}
    <RahkaranDbPanel />
    <section className="rounded-2xl border border-gray-200 bg-white p-5">
      <h2 className="mb-4 font-semibold text-gray-800">تیم‌ها</h2>
      <form onSubmit={handleCreateTeam} className="mb-5 flex flex-wrap gap-2">
        <Input aria-label="نام تیم جدید" placeholder="نام تیم جدید" maxLength={80} value={newTeamName} onChange={(event) => setNewTeamName(event.target.value)} />
        <Button type="submit" isLoading={isMutating} disabled={!newTeamName.trim()}>ایجاد تیم</Button>
      </form>
      <div className="space-y-5">{teams.map((team) => {
        const currentMembers = memberships[team.id] ?? [];
        const availableUsers = users.filter((user) => !currentMembers.some((member) => member.user.id === user.id));
        return <div key={team.id} className="rounded-xl border border-gray-100 p-4">
          <h3 className="font-medium text-gray-900">{team.name}</h3>
          <div className="mt-3 space-y-2">{currentMembers.map((member) => <div key={member.user.id} className="flex flex-wrap items-center gap-2 text-sm">
            <span className="min-w-0 flex-1 break-all">{member.user.full_name || member.user.email}</span>
            <Select size="sm" aria-label={`نقش ${member.user.email} در ${team.name}`} value={member.role} disabled={isMutating} onValueChange={(nextValue) => void assignUserToTeam(member.user.id, team.id, nextValue as "leader" | "member").catch(() => {})} options={TEAM_ROLE_OPTIONS} className="w-36" />
            <Button type="button" variant="ghost" size="sm" disabled={isMutating} onClick={() => void removeUserFromTeam(member.user.id, team.id).catch(() => {})}>حذف عضویت</Button>
          </div>)}</div>
          {availableUsers.length > 0 && <div className="mt-4 flex flex-wrap gap-2">
            <Select aria-label={`کاربر برای تیم ${team.name}`} value={selectedUser[team.id] ?? ""} onValueChange={(nextValue) => setSelectedUser((current) => ({ ...current, [team.id]: nextValue }))} options={availableUsers.map((user) => ({ value: user.id, label: user.full_name || user.email, description: user.full_name ? user.email : undefined }))} placeholder="انتخاب کاربر" className="min-w-56 flex-1" />
            <Select aria-label={`نقش در تیم ${team.name}`} value={selectedRole[team.id] ?? "member"} onValueChange={(nextValue) => setSelectedRole((current) => ({ ...current, [team.id]: nextValue as "leader" | "member" }))} options={TEAM_ROLE_OPTIONS} className="w-36" />
            <Button type="button" size="sm" disabled={isMutating || !selectedUser[team.id]} onClick={() => void assignUserToTeam(selectedUser[team.id] ?? "", team.id, selectedRole[team.id] ?? "member").then(() => setSelectedUser((current) => ({ ...current, [team.id]: "" }))).catch(() => {})}>افزودن</Button>
          </div>}
        </div>;
      })}</div>
    </section>
    {isSuperAdmin && <BackupAdminPanel />}
    {isSuperAdmin && <BrandingPanel />}
    <QuotaAdminPanel canEdit={isSuperAdmin} />
    <section className="rounded-2xl border border-gray-200 bg-white p-5">
      <h2 className="mb-1 font-semibold text-gray-800">کاربران</h2>
      <p className="mb-1 text-xs text-gray-500">سقف مصرف: هر کاربر طبق پلن سطح خودش سقف دلاری دارد و در صورت نیاز استثنای جداگانه؛ با رسیدن به سقف، چت و گزارش حجم و آپلود او متوقف می‌شود. تغییر سقف و پلن فقط با مدیر ارشد است (مدیر فقط می‌بیند). «سقف توکنی» قدیمی هم کنار آن کار می‌کند.</p>
      <p className="mb-1 text-xs text-gray-500">مدیریت کاربران: ساخت کاربر، تغییر ایمیل، ریست رمز و حذف کاربران عادی از صفحه‌ی جداگانه‌ی «مدیریت کاربران» — بدون دسترسی به بقیه‌ی پنل مدیریت. مناسب تیم IT سازمان؛ فقط مدیر ارشد می‌دهد یا می‌گیرد.</p>
      <p className="mb-1 text-xs text-gray-500">مدیریت فضای کاری: ساخت تیم و پروژه، افزودن/حذف اعضای تیم و پروژه و تعیین دسترسی اعضا در صفحه‌ی «فضای کاری». این دسترسی محتوای پروژه‌ها (اسناد، چت، حافظه) را باز نمی‌کند و دارنده نمی‌تواند خودش را عضو کند. مدیران همیشه دارند؛ فقط مدیر ارشد می‌دهد یا می‌گیرد.</p>
      <p className="mb-1 text-xs text-gray-500">دفتر فنی: قراردادها، صورت‌وضعیت‌ها و ثبت درآمد (منوی «دفتر فنی»). فقط مدیر ارشد به هر کاربری می‌دهد یا می‌گیرد؛ مدیر ارشد همیشه دارد.</p>
      <p className="mb-1 text-xs text-gray-500">پرداختی‌های روزانه: صفحه‌ی «پرداختی‌های روزانه» (تبدیل فایل اکسل به سند حسابداری). کاملاً مستقل از دسترسی مالی است — داشتن دسترسی مالی این صفحه را باز نمی‌کند. مصرف مدل هوش مصنوعی این بخش هم به‌نام سازنده ثبت و از سقف او کم می‌شود. فقط مدیر ارشد می‌دهد یا می‌گیرد.</p>
      <p className="mb-1 text-xs text-gray-500">مدیریت بودجه: بارگذاری، بررسی و تأیید نسخه‌های بودجه‌ی داشبورد؛ دارنده باید دسترسی مالی هم داشته باشد. فقط مدیر ارشد این مجوز را واگذار می‌کند.</p>
      <p className="mb-4 text-xs text-gray-500">دسترسی مالی: استفاده از ابزار پرس‌وجوی پایگاه داده‌ی حسابداری راهکاران در چت و داشبورد بودجه. شامل «پرداختی‌های روزانه» نمی‌شود. فقط مدیر ارشد می‌تواند آن را به هر کاربری (با هر نقش) بدهد یا بگیرد؛ مدیر ارشد همیشه دسترسی دارد.</p>
      <div className="space-y-3">{users.map((user) => {
        const options = accessOptions(user);
        return <div key={user.id} className="flex flex-wrap items-center justify-between gap-3 border-b border-gray-100 pb-3 text-sm">
          <span className="flex min-w-0 flex-wrap items-center gap-2">
            <span className="break-all">{user.full_name || user.email} — {ROLE_LABEL[user.role]}</span>
            {user.accounting_access ? <Badge tone="green">دسترسی مالی</Badge> : <Badge tone="gray">بدون دسترسی مالی</Badge>}
            {user.technical_office_access && <Badge tone="green">دفتر فنی</Badge>}
            {user.daily_payments_access && <Badge tone="green">پرداختی‌های روزانه</Badge>}
            {user.budget_management_access && <Badge tone="green">مدیریت بودجه</Badge>}
            {user.user_management_access && <Badge tone="green">مدیریت کاربران</Badge>}
            {user.role === "user" && user.workspace_access && <Badge tone="green">مدیریت فضای کاری</Badge>}
          </span>
          {isSuperAdmin && <span className="flex flex-wrap items-center gap-2">
            {user.role === "super_admin"
              ? <span className="text-xs text-gray-500">همیشه دسترسی دارد</span>
              : <MultiSelect
                aria-label={`دسترسی‌های ${user.email}`}
                values={accessValues(user)}
                options={options}
                onToggle={(value, checked) => void accessActions[value as keyof typeof accessActions](user.id, checked).catch(() => {})}
                disabled={isMutating}
                placeholder="دسترسی‌ها"
                size="sm"
                className="w-64"
              />}
            <Select aria-label={`نقش سازمانی ${user.email}`} value={user.role} disabled={isMutating || user.id === currentUser.id} onValueChange={(nextValue) => void setUserRole(user.id, nextValue as UserRole).catch(() => {})} options={USER_ROLE_OPTIONS} className="w-36" />
          </span>}
          <UserQuotaControls user={user} canEdit={isSuperAdmin} />
          <TokenQuotaControls user={user} busy={isMutating} editable={isSuperAdmin}
            onSetLimit={(limit) => setTokenLimit(user.id, limit)} onExtend={(add) => extendTokenLimit(user.id, add)} onReset={() => resetTokenUsage(user.id)} />
        </div>;
      })}</div>
    </section>
    <section className="rounded-2xl border border-gray-200 bg-white p-5">
      <h2 className="mb-4 font-semibold text-gray-800">همه اسناد</h2>
      <DocumentAdminTable />
    </section>
  </main>;
}
