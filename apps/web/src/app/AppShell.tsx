import { Link, Navigate, Outlet } from "@tanstack/react-router";
import { useState } from "react";
import { useTranslation } from "react-i18next";
import { useLogout, useMe } from "../auth/useAuth";
import { type Theme, applyTheme, initialTheme } from "../components/theme";
import { setLang } from "../i18n";

export const NAV = [
  { to: "/", key: "nav.overview" },
  { to: "/sites", key: "nav.sites" },
  { to: "/charts", key: "nav.charts" },
  { to: "/events", key: "nav.events" },
  { to: "/settings", key: "nav.settings" },
] as const;

export function AppShell() {
  const { t, i18n } = useTranslation();
  const me = useMe();
  const logout = useLogout();
  const [theme, setTheme] = useState<Theme>(initialTheme);

  if (me.isPending) return <p className="p-6 text-muted">{t("common.loading")}</p>;
  if (!me.data) return <Navigate to="/login" />;

  const toggleTheme = () => {
    const next: Theme = theme === "dark" ? "light" : "dark";
    applyTheme(next);
    setTheme(next);
  };

  return (
    <div className="flex min-h-screen flex-col md:flex-row">
      <nav aria-label="main" className="flex shrink-0 flex-col gap-1 border-border bg-surface p-3 md:w-56 md:border-r">
        <p className="mb-3 px-2 text-xl font-bold text-accent">{t("app.name")}</p>
        {NAV.map((n) => (
          <Link
            key={n.to}
            to={n.to}
            activeOptions={{ exact: n.to === "/" }}
            className="rounded-lg px-2 py-1.5 text-muted hover:bg-surface-2 hover:text-fg [&.active]:bg-surface-2 [&.active]:text-fg"
          >
            {t(n.key)}
          </Link>
        ))}
        <div className="mt-auto space-y-1 pt-4 text-sm">
          <p className="px-2 text-muted">
            {me.data.email} · {t(`role.${me.data.role}`)}
          </p>
          <button type="button" className="block px-2 text-muted hover:text-fg" onClick={toggleTheme}>
            {theme === "dark" ? t("theme.light") : t("theme.dark")}
          </button>
          <button
            type="button"
            className="block px-2 text-muted hover:text-fg"
            onClick={() => setLang(i18n.language === "en" ? "tr" : "en")}
          >
            {t("lang.switch")}
          </button>
          <button type="button" className="block px-2 text-muted hover:text-fg" onClick={() => logout.mutate()}>
            {t("auth.logout")}
          </button>
        </div>
      </nav>
      <main className="flex-1 p-4 md:p-6">
        <Outlet />
      </main>
    </div>
  );
}
