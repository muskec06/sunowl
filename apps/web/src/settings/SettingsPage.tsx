import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { type FormEvent, useState } from "react";
import { LoadError } from "../components/LoadError";
import { useTranslation } from "react-i18next";
import { encode } from "uqr";
import { api } from "../api/client";
import type { OrgInfo, User } from "../api/types";
import { ME_KEY, useMe } from "../auth/useAuth";
import { LicenseSection } from "../license/license";

const field = "mt-1 w-full rounded-lg border border-border bg-surface-2 px-3 py-2";
const button = "rounded-lg bg-accent px-3 py-2 text-sm font-semibold text-bg disabled:opacity-60";
const ghost = "rounded-lg border border-border px-3 py-2 text-sm hover:bg-surface-2 disabled:opacity-60";
const ORG_KEY = ["org"] as const;

/** QR code as plain SVG rectangles (no innerHTML): dark modules on a light quiet zone, readable in both themes. */
export function QrCode({ text, size = 192 }: { text: string; size?: number }) {
  const { data } = encode(text, { ecc: "M", border: 2 });
  const n = data.length;
  let d = "";
  data.forEach((row, y) =>
    row.forEach((on, x) => {
      if (on) d += `M${x} ${y}h1v1h-1z`;
    }),
  );
  return (
    <svg role="img" aria-label="QR" width={size} height={size} viewBox={`0 0 ${n} ${n}`} shapeRendering="crispEdges">
      <rect width={n} height={n} fill="#fff" />
      <path d={d} fill="#000" />
    </svg>
  );
}

function CodeInput({ value, onChange, label }: { value: string; onChange: (v: string) => void; label: string }) {
  return (
    <label className="block text-sm">
      {label}
      <input
        autoComplete="one-time-code"
        required
        minLength={6}
        maxLength={16}
        value={value}
        onChange={(e) => onChange(e.target.value)}
        className={`${field} font-mono tracking-widest`}
      />
    </label>
  );
}

function BackupCodes({ codes, onDone }: { codes: string[]; onDone: () => void }) {
  const { t } = useTranslation();
  return (
    <div className="space-y-3" aria-label={t("settings.backupTitle")}>
      <h3 className="font-semibold">{t("settings.backupTitle")}</h3>
      <p className="text-sm text-muted">{t("settings.backupHint")}</p>
      <ul className="grid grid-cols-2 gap-2 font-mono text-sm">
        {codes.map((c) => (
          <li key={c} className="rounded bg-surface-2 px-2 py-1">
            {c}
          </li>
        ))}
      </ul>
      <button type="button" className={button} onClick={onDone}>
        {t("settings.saved")}
      </button>
    </div>
  );
}

function MfaSection({ me }: { me: User }) {
  const { t } = useTranslation();
  const qc = useQueryClient();
  const [code, setCode] = useState("");
  const [password, setPassword] = useState("");
  const [backup, setBackup] = useState<string[] | null>(null);
  const refreshMe = () => qc.invalidateQueries({ queryKey: ME_KEY });

  const setup = useMutation({ mutationFn: () => api<{ secret: string; otpauth_uri: string }>("/auth/2fa/setup", { method: "POST" }) });
  const enable = useMutation({
    mutationFn: () => api<{ backup_codes: string[] }>("/auth/2fa/enable", { method: "POST", body: { code: code.trim() } }),
    onSuccess: (r) => {
      setBackup(r.backup_codes);
      setCode("");
      setup.reset();
    },
  });
  const regen = useMutation({
    mutationFn: () => api<{ backup_codes: string[] }>("/auth/2fa/backup-codes", { method: "POST", body: { code: code.trim() } }),
    onSuccess: (r) => {
      setBackup(r.backup_codes);
      setCode("");
    },
  });
  const disable = useMutation({
    mutationFn: () => api<void>("/auth/2fa/disable", { method: "POST", body: { code: code.trim(), password } }),
    onSuccess: () => {
      setCode("");
      setPassword("");
      void refreshMe();
    },
  });
  const failed = [enable, regen, disable, setup].find((m) => m.isError)?.error;

  if (backup)
    return (
      <BackupCodes
        codes={backup}
        onDone={() => {
          setBackup(null);
          void refreshMe();
        }}
      />
    );

  const submit = (e: FormEvent, m: { mutate: () => void }) => {
    e.preventDefault();
    m.mutate();
  };

  return (
    <div className="space-y-3">
      <p className="text-sm">
        {t("settings.mfa")}:{" "}
        <span className={me.totp_enabled ? "font-semibold text-ok" : "font-semibold text-muted"}>
          {me.totp_enabled ? t("settings.on") : t("settings.off")}
        </span>
      </p>
      {!me.totp_enabled && !setup.data ? (
        <button type="button" className={button} disabled={setup.isPending} onClick={() => setup.mutate()}>
          {t("settings.enable")}
        </button>
      ) : null}
      {!me.totp_enabled && setup.data ? (
        <form className="space-y-3" onSubmit={(e) => submit(e, enable)}>
          <p className="text-sm text-muted">{t("settings.setupHint")}</p>
          <QrCode text={setup.data.otpauth_uri} />
          <p className="text-sm">
            {t("settings.secret")}: <code className="break-all font-mono">{setup.data.secret}</code>
          </p>
          <CodeInput value={code} onChange={setCode} label={t("settings.code")} />
          <button type="submit" className={button} disabled={enable.isPending}>
            {t("settings.confirm")}
          </button>
        </form>
      ) : null}
      {me.totp_enabled ? (
        <form className="max-w-sm space-y-3" onSubmit={(e) => submit(e, regen)}>
          <CodeInput value={code} onChange={setCode} label={t("settings.code")} />
          <label className="block text-sm">
            {t("settings.password")}
            <input
              type="password"
              autoComplete="current-password"
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              className={field}
            />
          </label>
          <div className="flex flex-wrap gap-2">
            <button type="submit" className={ghost} disabled={regen.isPending}>
              {t("settings.newBackup")}
            </button>
            <button type="button" className={ghost} disabled={disable.isPending || !password} onClick={() => disable.mutate()}>
              {t("settings.disable")}
            </button>
          </div>
        </form>
      ) : null}
      {failed ? (
        <p role="alert" className="text-sm text-fault">
          {failed.message || t("settings.error")}
        </p>
      ) : null}
    </div>
  );
}

const MIN_PASSWORD = 8; // same rule as the server

function PasswordSection({ me }: { me: User }) {
  const { t } = useTranslation();
  const qc = useQueryClient();
  const [v, setV] = useState({ current: "", new: "", again: "" });
  const save = useMutation({
    mutationFn: () => api<User>("/auth/password", { method: "POST", body: { current: v.current, new: v.new } }),
    onSuccess: (u) => {
      setV({ current: "", new: "", again: "" });
      qc.setQueryData(ME_KEY, u);
    },
  });
  const differs = v.again !== "" && v.new !== v.again;
  const input = (k: keyof typeof v, autoComplete: string, minLength?: number) => (
    <label className="block text-sm">
      {t(`settings.pw.${k}`)}
      <input
        type="password"
        required
        autoComplete={autoComplete}
        minLength={minLength}
        value={v[k]}
        onChange={(e) => {
          save.reset();
          setV({ ...v, [k]: e.target.value });
        }}
        className={field}
      />
    </label>
  );
  return (
    <form
      aria-label={t("settings.pw.title")}
      className="max-w-sm space-y-3"
      onSubmit={(e) => {
        e.preventDefault();
        save.mutate();
      }}
    >
      <h3 className="text-sm font-semibold">{t("settings.pw.title")}</h3>
      {/* lets password managers attach the new password to the right account */}
      <input type="hidden" name="username" autoComplete="username" value={me.email} />
      {input("current", "current-password")}
      {input("new", "new-password", MIN_PASSWORD)}
      {input("again", "new-password", MIN_PASSWORD)}
      <p className="text-xs text-muted">{t("settings.pw.hint", { n: MIN_PASSWORD })}</p>
      {differs ? <p className="text-sm text-warn">{t("settings.pw.differs")}</p> : null}
      <button type="submit" className={button} disabled={save.isPending || differs || v.new.length < MIN_PASSWORD || !v.again || !v.current}>
        {t("settings.pw.save")}
      </button>
      {save.isSuccess ? (
        <p role="status" className="text-sm text-ok">
          {t("settings.pw.done")}
        </p>
      ) : null}
      {save.isError ? (
        <p role="alert" className="text-sm text-fault">
          {save.error.message || t("settings.error")}
        </p>
      ) : null}
    </form>
  );
}

function OrgSection({ me }: { me: User }) {
  const { t } = useTranslation();
  const qc = useQueryClient();
  const org = useQuery({ queryKey: ORG_KEY, queryFn: () => api<OrgInfo>("/org") });
  const save = useMutation({
    mutationFn: (require_2fa: boolean) => api<OrgInfo>("/org/security", { method: "PUT", body: { require_2fa } }),
    onSuccess: (o) => qc.setQueryData(ORG_KEY, o),
  });
  if (!org.data) return <LoadError queries={[org]} />;
  const o = org.data;
  const cap = (x: { used: number; max: number | null }) => `${x.used} / ${x.max ?? t("settings.unlimited")}`;
  return (
    <section className="space-y-3 card p-4">
      <h2 className="font-semibold">
        {t("settings.org")}: {o.name}
      </h2>
      <dl className="grid grid-cols-3 gap-2 text-sm">
        {(["sites", "devices", "users"] as const).map((k) => (
          <div key={k}>
            <dt className="text-muted">{t(`settings.${k}`)}</dt>
            <dd className="font-semibold tabular-nums">{cap(o[k])}</dd>
          </div>
        ))}
      </dl>
      <label className="flex items-center gap-2 text-sm">
        <input
          type="checkbox"
          checked={o.require_2fa}
          disabled={save.isPending || (!o.require_2fa && !me.totp_enabled)}
          onChange={(e) => save.mutate(e.target.checked)}
        />
        {t("settings.require")}
      </label>
      {save.isError ? (
        <p role="alert" className="text-sm text-fault">
          {save.error.message || t("settings.error")}
        </p>
      ) : null}
    </section>
  );
}

export function SettingsPage() {
  const { t } = useTranslation();
  const me = useMe().data;
  if (!me) return null;
  return (
    <div className="max-w-2xl space-y-4">
      <h1 className="text-xl font-semibold">{t("settings.title")}</h1>
      {me.password_change_required ? (
        <p role="status" className="rounded-lg border border-warn bg-surface p-3 text-sm">
          {t("settings.pw.required")}
        </p>
      ) : null}
      {me.mfa_setup_required && !me.password_change_required ? (
        <p role="status" className="rounded-lg border border-warn bg-surface p-3 text-sm">
          {t("settings.required")}
        </p>
      ) : null}
      <section className="space-y-3 card p-4">
        <h2 className="font-semibold">{t("settings.security")}</h2>
        <PasswordSection me={me} />
        {me.password_change_required ? null : (
          <div className="border-t border-border pt-3">
            <MfaSection me={me} />
          </div>
        )}
      </section>
      {me.role === "admin" && !me.mfa_setup_required && !me.password_change_required ? (
        <>
          <OrgSection me={me} />
          <LicenseSection />
        </>
      ) : null}
    </div>
  );
}
