import { Link, Navigate, Outlet, useRouterState } from "@tanstack/react-router";
import { useState } from "react";
import { useTranslation } from "react-i18next";
import { useLogout, useMe } from "../auth/useAuth";
import { type Theme, applyTheme, initialTheme } from "../components/theme";
import { setLang } from "../i18n";
import { LicenseBanner } from "../license/license";

export const NAV = [
  { to: "/", key: "nav.overview" },
  { to: "/sites", key: "nav.sites" },
  { to: "/charts", key: "nav.charts" },
  { to: "/control", key: "nav.control" },
  { to: "/plan", key: "nav.plan" },
  { to: "/analytics", key: "nav.analytics" },
  { to: "/alarms", key: "nav.alarms" },
  { to: "/audit", key: "nav.audit", admin: true },
  { to: "/system", key: "nav.system", admin: true },
  { to: "/settings", key: "nav.settings" },
] as const;

export function AppShell() {
  const { t, i18n } = useTranslation();
  const me = useMe();
  const logout = useLogout();
  const [theme, setTheme] = useState<Theme>(initialTheme);
  const path = useRouterState({ select: (s) => s.location.pathname });

  if (me.isPending) return <p className="p-6 text-muted">{t("common.loading")}</p>;
  if (!me.data) return <Navigate to="/login" />;
  // the org requires 2FA for this role: only the setup screen works until it is enabled
  if (me.data.mfa_setup_required && path !== "/settings") return <Navigate to="/settings" />;

  const toggleTheme = () => {
    const next: Theme = theme === "dark" ? "light" : "dark";
    applyTheme(next);
    setTheme(next);
  };

  return (
    <div className="flex min-h-screen flex-col md:flex-row">
      <nav
        aria-label="main"
        className="flex shrink-0 flex-row items-center gap-1 overflow-x-auto border-b border-border bg-surface p-2 whitespace-nowrap md:w-56 md:flex-col md:items-stretch md:overflow-visible md:border-r md:border-b-0 md:p-3"
      >
        <p className="px-2 text-lg font-bold text-accent md:mb-3 md:text-xl">{t("app.name")}</p>
        {NAV.filter((n) => !("admin" in n) || me.data?.role === "admin").map((n) => (
          <Link
            key={n.to}
            to={n.to}
            activeOptions={{ exact: n.to === "/" }}
            className="rounded-lg px-2 py-1.5 text-muted hover:bg-surface-2 hover:text-fg [&.active]:bg-surface-2 [&.active]:text-fg"
          >
            {t(n.key)}
          </Link>
        ))}
        <div className="flex items-center gap-1 text-sm md:mt-auto md:block md:space-y-1 md:pt-4">
          <p className="hidden px-2 text-muted md:block">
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
      <main className="flex-1">
        <LicenseBanner />
        <div className="p-4 md:p-6">
          <Outlet />
        </div>
      </main>
    </div>
  );
}
