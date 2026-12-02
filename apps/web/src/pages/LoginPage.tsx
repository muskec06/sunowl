import { useNavigate } from "@tanstack/react-router";
import { type FormEvent, useState } from "react";
import { useTranslation } from "react-i18next";
import { ApiError } from "../api/client";
import { useLogin } from "../auth/useAuth";

export function LoginPage({ onSuccess }: { onSuccess?: () => void }) {
  const { t } = useTranslation();
  const login = useLogin();
  const navigate = useNavigate();
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");

  const submit = (e: FormEvent) => {
    e.preventDefault();
    login.mutate(
      { email, password },
      { onSuccess: () => (onSuccess ? onSuccess() : void navigate({ to: "/" })) },
    );
  };

  const err = login.error;
  const message = err ? (err instanceof ApiError && err.status === 401 ? t("auth.failed") : t("auth.error")) : null;

  return (
    <main className="flex min-h-screen items-center justify-center p-4">
      <form onSubmit={submit} className="w-full max-w-sm space-y-4 rounded-2xl border border-border bg-surface p-6">
        <div>
          <p className="text-2xl font-bold text-accent">{t("app.name")}</p>
          <p className="text-sm text-muted">{t("app.tagline")}</p>
        </div>
        <h1 className="text-lg font-semibold">{t("auth.title")}</h1>
        <label className="block text-sm">
          {t("auth.email")}
          <input
            type="email"
            autoComplete="username"
            required
            value={email}
            onChange={(e) => setEmail(e.target.value)}
            className="mt-1 w-full rounded-lg border border-border bg-surface-2 px-3 py-2"
          />
        </label>
        <label className="block text-sm">
          {t("auth.password")}
          <input
            type="password"
            autoComplete="current-password"
            required
            value={password}
            onChange={(e) => setPassword(e.target.value)}
            className="mt-1 w-full rounded-lg border border-border bg-surface-2 px-3 py-2"
          />
        </label>
        {message ? (
          <p role="alert" className="text-sm text-fault">
            {message}
          </p>
        ) : null}
        <button
          type="submit"
          disabled={login.isPending}
          className="w-full rounded-lg bg-accent px-3 py-2 font-semibold text-bg disabled:opacity-60"
        >
          {login.isPending ? t("auth.submitting") : t("auth.submit")}
        </button>
      </form>
    </main>
  );
}
