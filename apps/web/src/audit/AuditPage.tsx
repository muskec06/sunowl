import { useInfiniteQuery } from "@tanstack/react-query";
import { useState } from "react";
import { useTranslation } from "react-i18next";
import { useSites } from "../fleet/hooks";
import { actionText, detailText, targetText } from "./describe";
import { API_PREFIX, api } from "../api/client";
import { useMe } from "../auth/useAuth";
import { formatTime } from "../components/format";
import { rangeFor } from "../components/time";

export interface AuditItem {
  id: number;
  ts: string;
  actor: string;
  action: string;
  target: string | null;
  data: Record<string, unknown> | null;
}

interface AuditPage {
  items: AuditItem[];
  next_before_id: number | null;
}

export const ACTION_GROUPS = ["", "command.", "keepalive.", "auth.", "user."] as const;
const field = "rounded-lg border border-border bg-surface-2 px-2 py-1.5";

/** Query string for /audit and /audit.csv; dates are local (Europe/Istanbul) calendar days. */
export function auditQuery(f: { actor: string; action: string; target: string; from: string; to: string }): URLSearchParams {
  const q = new URLSearchParams();
  if (f.actor.trim()) q.set("actor", f.actor.trim());
  if (f.action) q.set("action", f.action);
  if (f.target.trim()) q.set("target", f.target.trim());
  if (f.from) q.set("from", rangeFor("day", f.from).from.toISOString());
  if (f.to) q.set("to", rangeFor("day", f.to).to.toISOString());
  return q;
}

export function AuditPage() {
  const { t, i18n } = useTranslation();
  const me = useMe();
  const [f, setF] = useState({ actor: "", action: "", target: "", from: "", to: "" });
  const q = auditQuery(f);
  const sites = useSites();
  const isAdmin = me.data?.role === "admin";
  const list = useInfiniteQuery({
    queryKey: ["audit", q.toString()],
    queryFn: ({ pageParam }) => {
      const p = new URLSearchParams(q);
      p.set("limit", "100");
      if (pageParam) p.set("before_id", String(pageParam));
      return api<AuditPage>(`/audit?${p}`);
    },
    initialPageParam: 0,
    getNextPageParam: (last) => last.next_before_id ?? undefined,
    enabled: isAdmin,
  });
  const set = (k: keyof typeof f) => (e: { target: { value: string } }) => setF({ ...f, [k]: e.target.value });

  if (me.data && !isAdmin) {
    return (
      <div className="space-y-4">
        <h1 className="text-xl font-semibold">{t("audit.title")}</h1>
        <p role="alert" className="text-muted">
          {t("audit.adminOnly")}
        </p>
      </div>
    );
  }
  const codes = new Map((sites.data ?? []).map((x) => [x.id, x.code]));
  const exists = (k: string) => i18n.exists(k);
  const items = list.data?.pages.flatMap((p) => p.items) ?? [];
  return (
    <div className="space-y-4">
      <h1 className="text-xl font-semibold">{t("audit.title")}</h1>
      <form className="flex flex-wrap items-end gap-3 text-sm" onSubmit={(e) => e.preventDefault()}>
        <label className="flex flex-col gap-1">
          <span className="text-muted">{t("audit.actor")}</span>
          <input className={`${field} w-full`} value={f.actor} onChange={set("actor")} />
        </label>
        <label className="flex flex-col gap-1">
          <span className="text-muted">{t("audit.action")}</span>
          <select className={field} value={f.action} onChange={set("action")}>
            {ACTION_GROUPS.map((a) => (
              <option key={a} value={a}>
                {t(`audit.groups.${a.replace(".", "") || "all"}`)}
              </option>
            ))}
          </select>
        </label>
        <label className="flex flex-col gap-1">
          <span className="text-muted">{t("audit.target")}</span>
          <input className={field} placeholder="command:12" value={f.target} onChange={set("target")} />
        </label>
        <label className="flex flex-col gap-1">
          <span className="text-muted">{t("audit.from")}</span>
          <input type="date" className={field} value={f.from} onChange={set("from")} />
        </label>
        <label className="flex flex-col gap-1">
          <span className="text-muted">{t("audit.to")}</span>
          <input type="date" className={field} value={f.to} onChange={set("to")} />
        </label>
        <a
          className="ml-auto rounded-lg border border-accent px-3 py-1.5 text-accent"
          href={`${API_PREFIX}/audit.csv?${q}`}
          download
        >
          {t("audit.csv")}
        </a>
      </form>
      <section className="overflow-x-auto card p-4 text-sm">
        {list.error ? (
          <p role="alert" className="text-fault">
            {list.error.message}
          </p>
        ) : items.length === 0 ? (
          <p className="text-muted">{list.isPending ? t("common.loading") : t("common.empty")}</p>
        ) : (
          <table className="w-full text-left">
            <thead className="text-muted max-md:hidden">
              <tr>
                <th className="pr-3">{t("audit.time")}</th>
                <th className="pr-3">{t("audit.actor")}</th>
                <th className="pr-3">{t("audit.action")}</th>
                <th className="pr-3">{t("audit.target")}</th>
                <th>{t("audit.details")}</th>
              </tr>
            </thead>
            <tbody>
              {items.map((r) => (
                <tr key={r.id} className="border-t border-border align-top max-md:block max-md:py-2">
                  <td className="py-1.5 pr-3 whitespace-nowrap max-md:mr-2 max-md:inline-block max-md:p-0 max-md:text-xs max-md:text-muted">
                    {formatTime(r.ts, i18n.language)}
                  </td>
                  <td className="py-1.5 pr-3 max-md:inline-block max-md:p-0 max-md:text-xs max-md:text-muted">{r.actor}</td>
                  <td className="py-1.5 pr-3 font-medium whitespace-nowrap max-md:block max-md:p-0" title={r.action}>
                    {actionText(r.action, t, exists)}
                  </td>
                  <td className="py-1.5 pr-3 whitespace-nowrap max-md:block max-md:p-0" title={r.target ?? undefined}>
                    {targetText(r.target, t, exists)}
                  </td>
                  <td className="py-1.5 wrap-anywhere text-muted max-md:block max-md:p-0">
                    {detailText(r.data, t, i18n.language, exists, (id) => codes.get(id))}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
        {list.hasNextPage ? (
          <button
            type="button"
            className="mt-3 rounded-lg border border-border px-3 py-1.5"
            disabled={list.isFetchingNextPage}
            onClick={() => void list.fetchNextPage()}
          >
            {t("audit.more")}
          </button>
        ) : null}
      </section>
    </div>
  );
}
