import { useNavigate } from "@tanstack/react-router";
import { type FormEvent, useState } from "react";
import { useTranslation } from "react-i18next";
import { ApiError } from "../api/client";
import { isChallenge, useLogin, useLogin2fa } from "../auth/useAuth";
import { LangSwitch } from "../brand/LangSwitch";
import { Logo, SunOwlMark } from "../brand/Logo";
import { type IconName, icons } from "../brand/icons";

const field =
  "mt-1.5 w-full rounded-lg border border-border bg-surface-2 px-3 py-2.5 transition-colors placeholder:text-muted/60 focus:border-accent focus:outline-none";
const FEATURES: { icon: IconName; key: string }[] = [
  { icon: "pulse", key: "login.f1" },
  { icon: "bolt", key: "login.f2" },
  { icon: "shield", key: "login.f3" },
];

/** Decorative hero: rising sun over rows of PV panels (pure SVG, no image request). */
function Hero() {
  const { t } = useTranslation();
  return (
    <aside className="relative hidden overflow-hidden border-r border-border lg:flex lg:w-[52%] lg:flex-col lg:justify-between lg:p-12">
      <div aria-hidden className="absolute inset-0 -z-10">
        <div className="absolute -top-40 -right-40 h-[36rem] w-[36rem] rounded-full bg-[radial-gradient(circle,rgba(255,210,92,0.35),rgba(247,162,27,0.12)_45%,transparent_70%)]" />
        <svg
          className="absolute right-0 bottom-0 left-0 w-full opacity-60"
          viewBox="0 0 800 260"
          preserveAspectRatio="none"
        >
          <defs>
            <linearGradient id="pv" x1="0" y1="0" x2="0" y2="1">
              <stop offset="0" stopColor="#1f3a6b" />
              <stop offset="1" stopColor="#0b1530" />
            </linearGradient>
          </defs>
          {[0, 1, 2].map((row) =>
            Array.from({ length: 9 }, (_, i) => {
              const y = 70 + row * 62;
              const w = 70 + row * 14;
              const x = i * (w + 16) - row * 30;
              return (
                <g key={`${row}-${i}`} transform={`translate(${x} ${y}) skewX(-18)`}>
                  <rect width={w} height={40 + row * 6} rx="3" fill="url(#pv)" stroke="#2b4a80" />
                  <path
                    d={`M${w / 3} 0V${40 + row * 6}M${(2 * w) / 3} 0V${40 + row * 6}M0 ${(40 + row * 6) / 2}H${w}`}
                    stroke="#2b4a80"
                  />
                </g>
              );
            }),
          )}
        </svg>
      </div>
      <Logo size={44} tagline={t("app.tagline")} />
      <div className="max-w-lg">
        <h2 className="text-4xl leading-tight font-bold tracking-tight">
          {t("login.heroA")} <span className="brand-text">{t("login.heroB")}</span>
        </h2>
        <p className="mt-4 text-muted">{t("login.heroText")}</p>
        <ul className="mt-8 space-y-3">
          {FEATURES.map((f) => (
            <li key={f.key} className="flex items-center gap-3 text-sm">
              <span className="inline-flex h-9 w-9 items-center justify-center rounded-lg border border-border bg-surface/70 text-accent backdrop-blur">
                {icons[f.icon]}
              </span>
              {t(f.key)}
            </li>
          ))}
        </ul>
      </div>
      <p className="text-xs text-muted">© {new Date().getFullYear()} SunOwl</p>
    </aside>
  );
}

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
  else if (err instanceof ApiError && err.status === 429) message = t("auth.tooMany");
  else if (err) message = t("auth.error");
  const pending = login.isPending || login2fa.isPending;

  return (
    <main className="flex min-h-screen">
      <Hero />
      <div className="relative flex flex-1 flex-col items-center justify-center p-4 sm:p-8">
        <LangSwitch className="absolute top-4 right-4" />
        <form onSubmit={submit} className="card fade-in w-full max-w-sm space-y-5 p-7">
          <div className="flex flex-col items-center text-center lg:hidden">
            <SunOwlMark size={56} />
            <p className="mt-3 text-2xl font-bold tracking-tight">
              Sun<span className="brand-text">Owl</span>
            </p>
            <p className="text-sm text-muted">{t("app.tagline")}</p>
          </div>
          <div>
            <h1 className="text-xl font-semibold">{mfaToken ? t("auth.mfaTitle") : t("auth.title")}</h1>
            {mfaToken ? null : <p className="mt-1 text-sm text-muted">{t("login.subtitle")}</p>}
          </div>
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
            className="w-full rounded-lg bg-gradient-to-r from-accent-2 to-accent px-3 py-2.5 font-semibold text-bg shadow-[0_8px_24px_-8px_rgba(247,162,27,0.6)] transition hover:brightness-105 disabled:opacity-60"
          >
            {pending ? t("auth.submitting") : mfaToken ? t("auth.verify") : t("auth.submit")}
          </button>
          {mfaToken ? (
            <button type="button" onClick={restart} className="w-full text-sm text-muted hover:text-fg">
              {t("auth.back")}
            </button>
          ) : null}
        </form>
      </div>
    </main>
  );
}
