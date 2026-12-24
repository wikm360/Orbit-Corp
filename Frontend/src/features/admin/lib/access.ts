import type { User, UserRole } from "@/shared/types";

export const ROLE_LABEL: Record<UserRole, string> = { super_admin: "مدیر ارشد", admin: "مدیر", user: "کاربر" };

export function displayName(user: Pick<User, "full_name" | "email">): string {
  return user.full_name?.trim() || user.email;
}

export function initials(user: Pick<User, "full_name" | "email">): string {
  const name = displayName(user).trim();
  const parts = name.split(/\s+/).filter(Boolean);
  const letters = parts.length > 1 ? [parts[0]![0], parts[1]![0]] : [name[0]];
  return letters.join("").toUpperCase();
}
