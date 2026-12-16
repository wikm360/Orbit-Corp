"use client";

import { Eye, EyeOff } from "lucide-react";
import { useRouter } from "next/navigation";
import { FormEvent, useEffect, useState } from "react";

import { BrandLogo } from "@/features/branding/BrandLogo";
import { useBranding } from "@/features/branding/BrandingProvider";
import { Button } from "@/shared/components/ui/Button";
import { Input } from "@/shared/components/ui/Input";

import { authApi } from "../api/authApi";
import { useAuthStore } from "../hooks/useAuthStore";
import { authErrorMessage } from "../lib/errorMessages";

import "../auth.css";

type Mode = "login" | "register";

const COPY: Record<Mode, { title: string; submit: string; switchText: string; switchAction: string }> = {
  login: { title: "ورود", submit: "ورود", switchText: "حساب ندارید؟", switchAction: "ثبت‌نام" },
  register: { title: "ثبت‌نام", submit: "ساخت حساب", switchText: "حساب دارید؟", switchAction: "ورود" },
};

/** One centred card for sign-in and sign-up; nothing else on the page. */
export function LoginScreen() {
  const router = useRouter();
  const branding = useBranding();
  const setSession = useAuthStore((state) => state.setSession);
  const token = useAuthStore((state) => state.token);
  const hasHydrated = useAuthStore((state) => state.hasHydrated);

  const [mode, setMode] = useState<Mode>("login");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [fullName, setFullName] = useState("");
  const [showPassword, setShowPassword] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [isLoading, setIsLoading] = useState(false);

  const copy = COPY[mode];

  useEffect(() => {
    if (hasHydrated && token) router.replace("/chat");
  }, [hasHydrated, router, token]);

  function switchMode() {
    setMode(mode === "login" ? "register" : "login");
    setError(null);
  }

  async function handleSubmit(event: FormEvent) {
    event.preventDefault();
    setError(null);
    setIsLoading(true);
    try {
      const response =
        mode === "login"
          ? await authApi.login({ email: email.trim(), password })
          : await authApi.register({ email: email.trim(), password, full_name: fullName.trim() || undefined });
      setSession(response.access_token, response.refresh_token, response.user);
      router.push("/chat");
    } catch (err) {
      setError(authErrorMessage(err, mode));
      setIsLoading(false);
    }
  }

  return (
    <main className="auth-page">
      <div className="auth-card">
        <header className="auth-brand">
          <span className="auth-brand__logo-frame">
            <BrandLogo className="auth-brand__logo" rounded="rounded-lg" />
          </span>
          <strong className="auth-brand__name">{branding.name}</strong>
        </header>

        <h1 className="auth-title">{copy.title}</h1>

        <form onSubmit={handleSubmit} className="auth-form">
          {mode === "register" && (
            <Input label="نام و نام خانوادگی" autoComplete="name" maxLength={100} value={fullName} onChange={(e) => setFullName(e.target.value)} />
          )}

          <Input
            label="ایمیل"
            type="email"
            inputMode="email"
            autoComplete="email"
            required
            dir="ltr"
            className="text-left"
            value={email}
            onChange={(e) => setEmail(e.target.value)}
            autoFocus
          />

          <Input
            label="رمز عبور"
            type={showPassword ? "text" : "password"}
            autoComplete={mode === "login" ? "current-password" : "new-password"}
            required
            minLength={8}
            maxLength={72}
            dir="ltr"
            className="text-left"
            hint={mode === "register" ? "حداقل ۸ کاراکتر" : undefined}
            value={password}
            onChange={(e) => setPassword(e.target.value)}
            endSlot={
              <button type="button" className="auth-eye" onClick={() => setShowPassword((value) => !value)} aria-label={showPassword ? "پنهان کردن رمز" : "نمایش رمز"}>
                {showPassword ? <EyeOff className="h-4 w-4" aria-hidden="true" /> : <Eye className="h-4 w-4" aria-hidden="true" />}
              </button>
            }
          />

          {error && <p className="auth-error" role="alert">{error}</p>}

          <Button type="submit" size="lg" isLoading={isLoading} className="w-full">{copy.submit}</Button>
        </form>

        <p className="auth-switch">
          {copy.switchText}{" "}
          <button type="button" onClick={switchMode}>{copy.switchAction}</button>
        </p>
      </div>
    </main>
  );
}
