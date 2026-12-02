import { useNavigate } from "@tanstack/react-router";
import { type FormEvent, useState } from "react";
import { useTranslation } from "react-i18next";
import { ApiError } from "../api/client";
import { isChallenge, useLogin, useLogin2fa } from "../auth/useAuth";

const field = "mt-1 w-full rounded-lg border border-border bg-surface-2 px-3 py-2";

export function LoginPage({ onSuccess }: { onSuccess?: () => void }) {
  const { t } = useTranslation();
  const login = useLogin();
  const login2fa = useLogin2fa();
  const navigate = useNavigate();
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [mfaToken, setMfaToken] = useState<string | null>(null);
  const [code, setCode] = useState("");
  const done = () => (onSuccess ? onSuccess() : void navigate({ to: "/" }));

  const submit = (e: FormEvent) => {
    e.preventDefault();
    if (mfaToken) {
      login2fa.mutate({ mfa_token: mfaToken, code: code.trim() }, { onSuccess: done });
      return;
    }
    login.mutate(
      { email, password },
      {
        onSuccess: (r) => {
          if (isChallenge(r)) setMfaToken(r.mfa_token);
          else done();
        },
      },
    );
  };

  const restart = () => {
    setMfaToken(null);
    setCode("");
    login2fa.reset();
  };

  const err = mfaToken ? login2fa.error : login.error;
  let message: string | null = null;
  if (err instanceof ApiError && err.status === 401) message = mfaToken ? t("auth.codeFailed") : t("auth.failed");
  else if (err instanceof ApiError && err.status === 403) message = t("auth.suspended");
  else if (err) message = t("auth.error");
  const pending = login.isPending || login2fa.isPending;

  return (
    <main className="flex min-h-screen items-center justify-center p-4">
      <form onSubmit={submit} className="w-full max-w-sm space-y-4 rounded-2xl border border-border bg-surface p-6">
        <div>
          <p className="text-2xl font-bold text-accent">{t("app.name")}</p>
          <p className="text-sm text-muted">{t("app.tagline")}</p>
        </div>
        <h1 className="text-lg font-semibold">{mfaToken ? t("auth.mfaTitle") : t("auth.title")}</h1>
        {mfaToken ? (
          <>
            <p className="text-sm text-muted">{t("auth.mfaHint")}</p>
            <label className="block text-sm">
              {t("auth.code")}
              <input
                autoComplete="one-time-code"
                inputMode="text"
                autoFocus
                required
                minLength={6}
                maxLength={16}
                value={code}
                onChange={(e) => setCode(e.target.value)}
                className={`${field} font-mono tracking-widest`}
              />
            </label>
          </>
        ) : (
          <>
            <label className="block text-sm">
              {t("auth.email")}
              <input
                type="email"
                autoComplete="username"
                required
                value={email}
                onChange={(e) => setEmail(e.target.value)}
                className={field}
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
                className={field}
              />
            </label>
          </>
        )}
        {message ? (
          <p role="alert" className="text-sm text-fault">
            {message}
          </p>
        ) : null}
        <button
          type="submit"
          disabled={pending}
          className="w-full rounded-lg bg-accent px-3 py-2 font-semibold text-bg disabled:opacity-60"
        >
          {pending ? t("auth.submitting") : mfaToken ? t("auth.verify") : t("auth.submit")}
        </button>
        {mfaToken ? (
          <button type="button" onClick={restart} className="w-full text-sm text-muted hover:text-fg">
            {t("auth.back")}
          </button>
        ) : null}
      </form>
    </main>
  );
}
