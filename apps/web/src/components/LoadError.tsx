import { useTranslation } from "react-i18next";

/** The part of a TanStack Query result this module needs. */
export interface QueryLike {
  data: unknown;
  isError: boolean;
  errorUpdateCount: number;
  isFetching: boolean;
  refetch: () => unknown;
}

/** The last attempt failed. A query without data goes back to "pending" on every poll; keep calling that failed. */
export const hasFailed = (q: QueryLike) => q.isError || (q.data === undefined && q.errorUpdateCount > 0);

/** One banner for all failed queries of a screen: nothing loaded, or shown values are getting old. */
export function LoadError({ queries, what }: { queries: QueryLike[]; what?: string }) {
  const { t } = useTranslation();
  const failed = queries.filter(hasFailed);
  if (failed.length === 0) return null;
  const missing = failed.some((q) => q.data === undefined);
  return (
    <div
      role="alert"
      className="flex flex-wrap items-center justify-between gap-3 rounded-lg border border-fault/40 bg-fault/10 p-3 text-sm"
    >
      <p>
        <span aria-hidden="true" className="text-fault">
          ■{" "}
        </span>
        {t(missing ? "common.loadError" : "common.staleError")}
        {what ? ` (${what})` : ""}
      </p>
      <button
        type="button"
        className="rounded-lg border border-border bg-surface px-3 py-1.5 disabled:opacity-50"
        disabled={failed.every((q) => q.isFetching)}
        onClick={() => failed.forEach((q) => void q.refetch())}
      >
        {t("common.retry")}
      </button>
    </div>
  );
}

/** Text for a panel without data: loading, or failed (never an "all good / nothing here" message). */
export function NoData({ query }: { query: QueryLike }) {
  const { t } = useTranslation();
  return hasFailed(query) ? (
    <p className="text-fault">{t("common.panelError")}</p>
  ) : (
    <p className="text-muted">{t("common.loading")}</p>
  );
}
