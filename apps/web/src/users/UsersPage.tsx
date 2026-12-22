import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { type FormEvent, useRef, useState } from "react";
import { useTranslation } from "react-i18next";
import { api } from "../api/client";
import type { User } from "../api/types";
import { useMe } from "../auth/useAuth";
import { ConfirmBox } from "../components/ConfirmBox";
import { DataTable } from "../components/DataTable";
import { LoadError } from "../components/LoadError";

const KEY = ["users"] as const;
const ROLES = ["viewer", "operator", "admin"] as const;
const field = "rounded-lg border border-border bg-surface-2 px-2 py-1.5";
const btn = "rounded-lg border border-border px-2.5 py-1.5 hover:bg-surface-2 disabled:opacity-50";
const primary = "rounded-lg bg-accent px-3 py-1.5 font-medium text-bg disabled:opacity-50";

type Action = "password" | "2fa" | "deactivate" | "activate" | "role";
interface Temp {
  email: string;
  password: string;
}

/** User administration of the org (admins only); the API enforces the same rules. */
export function UsersPage() {
  const { t } = useTranslation();
  const me = useMe().data;
  const qc = useQueryClient();
  const isAdmin = me?.role === "admin";
  const list = useQuery({ queryKey: KEY, queryFn: () => api<User[]>("/users"), enabled: isAdmin });
  const [temp, setTemp] = useState<Temp | null>(null);
  const [asking, setAsking] = useState<{ user: User; action: Action; role?: string } | null>(null);
  const opener = useRef<HTMLElement | null>(null);
  const reload = () => qc.invalidateQueries({ queryKey: KEY });

  const act = useMutation({
    mutationFn: async ({ user, action, role }: { user: User; action: Action; role?: string }): Promise<Temp | null> => {
      if (action === "password") {
        const r = await api<{ temporary_password: string }>(`/users/${user.id}/password/reset`, { method: "POST" });
        return { email: user.email, password: r.temporary_password };
      }
      if (action === "role") await api(`/users/${user.id}/role`, { method: "PUT", body: { role } });
      else if (action === "2fa") await api(`/users/${user.id}/2fa/reset`, { method: "POST" });
      else await api(`/users/${user.id}/active`, { method: "PUT", body: { active: action === "activate" } });
      return null;
    },
    onSuccess: (r) => {
      setAsking(null);
      if (r) setTemp(r);
    },
    onSettled: reload,
  });

  if (!isAdmin) return <p role="alert">{t("users.adminOnly")}</p>;
  const ask = (e: { currentTarget: HTMLElement }, user: User, action: Action, role?: string) => {
    opener.current = e.currentTarget;
    act.reset();
    setAsking({ user, action, role });
  };

  return (
    <div className="space-y-4 text-sm">
      <h1 className="text-xl font-semibold">{t("nav.users")}</h1>
      <LoadError queries={[list]} />
      <AddUser
        onAdded={(x) => {
          setTemp(x);
          void reload();
        }}
      />
      {temp ? (
        <section role="status" aria-label={t("users.tempTitle")} className="card space-y-2 border-accent p-4">
          <h2 className="font-semibold">{t("users.tempTitle")}</h2>
          <p>
            {temp.email}: <code className="rounded bg-surface-2 px-2 py-1 font-mono text-base select-all">{temp.password}</code>
          </p>
          <p className="text-muted">{t("users.tempHint")}</p>
          <button type="button" className={btn} onClick={() => setTemp(null)}>
            {t("users.tempDone")}
          </button>
        </section>
      ) : null}
      {asking ? (
        <ConfirmBox
          key={`${asking.user.id}-${asking.action}-${asking.role}`}
          role="dialog"
          label={t(`users.do.${asking.action}`)}
          returnTo={opener}
          onClose={() => setAsking(null)}
        >
          <p className="font-semibold">
            {t(`users.do.${asking.action}`)}: {asking.user.email}
          </p>
          <p>
            {asking.role
              ? `${t(`role.${asking.user.role}`)} → ${t(`role.${asking.role}`)}. ${t(`users.roleHelp.${asking.role}`)}`
              : t(`users.explain.${asking.action}`)}
          </p>
          <div className="flex gap-2">
            <button type="button" className={primary} disabled={act.isPending} onClick={() => act.mutate(asking)}>
              {t(`users.do.${asking.action}`)}
            </button>
            <button type="button" className={btn} onClick={() => setAsking(null)}>
              {t("control.back")}
            </button>
          </div>
        </ConfirmBox>
      ) : null}
      {act.error ? (
        <p role="alert" className="text-fault">
          {act.error.message}
        </p>
      ) : null}
      {list.data ? (
        <DataTable
          caption={t("nav.users")}
          rows={list.data}
          rowKey={(u) => u.id}
          columns={[
            {
              key: "email",
              header: t("users.user"),
              sortValue: (u) => u.email,
              cell: (u) => (
                <span className={u.active === false ? "text-muted" : ""}>
                  <span className="font-medium">{u.email}</span>
                  {u.id === me.id ? ` (${t("users.you")})` : ""}
                  {u.name ? <span className="block text-xs text-muted">{u.name}</span> : null}
                </span>
              ),
            },
            {
              key: "role",
              header: t("users.role"),
              sortValue: (u) => ROLES.indexOf(u.role as (typeof ROLES)[number]),
              cell: (u) =>
                u.id === me.id ? (
                  t(`role.${u.role}`)
                ) : (
                  <select
                    className={field}
                    aria-label={`${t("users.role")}: ${u.email}`}
                    value={u.role}
                    disabled={act.isPending}
                    onChange={(e) => ask(e, u, "role", e.target.value)}
                  >
                    {ROLES.map((r) => (
                      <option key={r} value={r}>
                        {t(`role.${r}`)}
                      </option>
                    ))}
                  </select>
                ),
            },
            {
              key: "state",
              header: t("device.stateTitle"),
              sortValue: (u) => Number(u.active === false),
              cell: (u) => (
                <span className="whitespace-nowrap">
                  {u.active === false ? (
                    <span className="text-muted">{t("users.inactive")}</span>
                  ) : u.password_change_required ? (
                    <span className="text-warn">{t("users.waiting")}</span>
                  ) : (
                    <span className="text-ok">{t("users.active")}</span>
                  )}
                </span>
              ),
            },
            {
              key: "mfa",
              header: "2FA",
              sortValue: (u) => Number(u.totp_enabled),
              cell: (u) => (u.totp_enabled ? t("settings.on") : <span className="text-muted">{t("settings.off")}</span>),
            },
            {
              key: "actions",
              header: t("users.actions"),
              cell: (u) =>
                u.id === me.id ? (
                  <span className="text-muted">{t("users.selfHint")}</span>
                ) : (
                  <span className="flex gap-2 whitespace-nowrap">
                    {u.active === false ? (
                      <button type="button" className={btn} onClick={(e) => ask(e, u, "activate")}>
                        {t("users.do.activate")}
                      </button>
                    ) : (
                      <>
                        <button type="button" className={btn} onClick={(e) => ask(e, u, "password")}>
                          {t("users.do.password")}
                        </button>
                        {u.totp_enabled ? (
                          <button type="button" className={btn} onClick={(e) => ask(e, u, "2fa")}>
                            {t("users.do.2fa")}
                          </button>
                        ) : null}
                        <button type="button" className={btn} onClick={(e) => ask(e, u, "deactivate")}>
                          {t("users.do.deactivate")}
                        </button>
                      </>
                    )}
                  </span>
                ),
            },
          ]}
        />
      ) : null}
    </div>
  );
}

function AddUser({ onAdded }: { onAdded: (x: Temp) => void }) {
  const { t } = useTranslation();
  const [v, setV] = useState({ email: "", name: "", role: "viewer" });
  const add = useMutation({
    mutationFn: () => api<User & { temporary_password: string }>("/users", { method: "POST", body: v }),
    onSuccess: (u) => {
      setV({ email: "", name: "", role: "viewer" });
      onAdded({ email: u.email, password: u.temporary_password });
    },
  });
  const submit = (e: FormEvent) => {
    e.preventDefault();
    add.mutate();
  };
  return (
    <form aria-label={t("users.add")} onSubmit={submit} className="card space-y-3 p-4">
      <h2 className="font-semibold">{t("users.add")}</h2>
      <div className="flex flex-wrap items-end gap-3">
        <label className="flex min-w-0 grow flex-col gap-1 sm:max-w-xs">
          <span className="text-muted">{t("auth.email")}</span>
          <input type="email" required autoComplete="off" className={field} value={v.email} onChange={(e) => setV({ ...v, email: e.target.value })} />
        </label>
        <label className="flex min-w-0 grow flex-col gap-1 sm:max-w-xs">
          <span className="text-muted">{t("users.name")}</span>
          <input autoComplete="off" maxLength={100} className={field} value={v.name} onChange={(e) => setV({ ...v, name: e.target.value })} />
        </label>
        <label className="flex flex-col gap-1">
          <span className="text-muted">{t("users.role")}</span>
          <select className={field} value={v.role} onChange={(e) => setV({ ...v, role: e.target.value })}>
            {ROLES.map((r) => (
              <option key={r} value={r}>
                {t(`role.${r}`)}
              </option>
            ))}
          </select>
        </label>
        <button type="submit" className={primary} disabled={add.isPending}>
          {t("users.addButton")}
        </button>
      </div>
      <p className="text-xs text-muted">{t(`users.roleHelp.${v.role}`)}</p>
      {add.error ? (
        <p role="alert" className="text-fault">
          {add.error.message}
        </p>
      ) : null}
    </form>
  );
}
