import { Link, Navigate, Outlet, useRouterState } from "@tanstack/react-router";
import { useState } from "react";
import { LoadError } from "../components/LoadError";
import { useTranslation } from "react-i18next";
import { useLogout, useMe } from "../auth/useAuth";
import { LangSwitch } from "../brand/LangSwitch";
import { Logo } from "../brand/Logo";
import { type IconName, icons } from "../brand/icons";
import { usePageTitle } from "../components/title";
import { type Theme, applyTheme, initialTheme } from "../components/theme";
import { LicenseBanner } from "../license/license";

interface NavItem {
  to: string;
  key: string;
  icon: IconName;
  admin?: boolean;
}

export const NAV_GROUPS: { key: string; items: NavItem[] }[] = [
  {
    key: "nav.group.monitor",
    items: [
      { to: "/", key: "nav.overview", icon: "overview" },
      { to: "/sites", key: "nav.sites", icon: "sites" },
      { to: "/charts", key: "nav.charts", icon: "charts" },
      { to: "/alarms", key: "nav.alarms", icon: "alarms" },
    ],
  },
  {
    key: "nav.group.operate",
    items: [
      { to: "/control", key: "nav.control", icon: "control" },
      { to: "/plan", key: "nav.plan", icon: "plan" },
      { to: "/analytics", key: "nav.analytics", icon: "analytics" },
    ],
  },
  {
    key: "nav.group.admin",
    items: [
      { to: "/notifications", key: "nav.notify", icon: "notify", admin: true },
      { to: "/users", key: "nav.users", icon: "users", admin: true },
      { to: "/audit", key: "nav.audit", icon: "audit", admin: true },
      { to: "/system", key: "nav.system", icon: "system", admin: true },
      { to: "/settings", key: "nav.settings", icon: "settings" },
    ],
  },
];
export const NAV = NAV_GROUPS.flatMap((g) => g.items);

const iconBtn =
  "inline-flex h-11 w-11 items-center justify-center rounded-lg border border-border bg-surface-2 text-muted transition-colors hover:text-fg md:h-8 md:w-8";

export function AppShell() {
  const { t } = useTranslation();
  const me = useMe();
  const logout = useLogout();
  const [theme, setTheme] = useState<Theme>(initialTheme);
  const [menuOpen, setMenuOpen] = useState(false); // phone only; the menu is always shown on wide screens
  const closeMenu = () => setMenuOpen(false);
  const path = useRouterState({ select: (s) => s.location.pathname });

  const nav = NAV.find((n) => n.to === path);
  usePageTitle(nav && t(nav.key)); // detail pages set their own

  if (me.isPending) return <p className="p-6 text-muted">{t("common.loading")}</p>;
  if (!me.data && me.isError)
    return (
      <div className="p-6">
        <LoadError queries={[me]} />
      </div>
    );
  if (!me.data) return <Navigate to="/login" />;
  // the org requires 2FA for this role: only the setup screen works until it is enabled
  if ((me.data.mfa_setup_required || me.data.password_change_required) && path !== "/settings") return <Navigate to="/settings" />;

  const toggleTheme = () => {
    const next: Theme = theme === "dark" ? "light" : "dark";
    applyTheme(next);
    setTheme(next);
  };
  const isAdmin = me.data.role === "admin";
  const initials = me.data.email.slice(0, 2).toUpperCase();

  return (
    <div className="flex min-h-screen flex-col md:flex-row">
      <nav
        aria-label="main"
        className="sticky top-0 z-20 flex max-h-dvh shrink-0 flex-col overflow-y-auto border-b border-border bg-surface/95 p-2 whitespace-nowrap backdrop-blur md:h-screen md:w-64 md:border-r md:border-b-0 md:p-4"
        onKeyDown={(e) => e.key === "Escape" && setMenuOpen(false)}
      >
        <div className="flex items-center justify-between gap-2">
          <Link to="/" className="shrink-0 rounded-lg px-1 md:mb-5 md:px-2" aria-label={t("app.name")} onClick={closeMenu}>
            <span className="md:hidden">
              <Logo size={28} />
            </span>
            <span className="hidden md:inline">
              <Logo size={36} tagline={t("app.tagline")} />
            </span>
          </Link>
          <button
            type="button"
            className="inline-flex h-11 items-center gap-2 rounded-lg border border-border bg-surface-2 px-3 text-sm md:hidden"
            aria-expanded={menuOpen}
            aria-controls="nav-menu"
            onClick={() => setMenuOpen(!menuOpen)}
          >
            <span aria-hidden="true">{menuOpen ? "✕" : "☰"}</span>
            {t("nav.menu")}
          </button>
        </div>
        <div id="nav-menu" className={`${menuOpen ? "flex" : "hidden"} flex-1 flex-col pt-3 md:flex md:pt-0`}>
        {NAV_GROUPS.map((g) => {
          const items = g.items.filter((n) => !n.admin || isAdmin);
          if (!items.length) return null;
          return (
            <div key={g.key} className="mb-4 flex flex-col gap-1">
              <p className="px-3 pb-1 text-[11px] font-semibold tracking-wider text-muted uppercase">
                {t(g.key)}
              </p>
              {items.map((n) => (
                <Link
                  key={n.to}
                  to={n.to}
                  activeOptions={{ exact: n.to === "/" }}
                  onClick={closeMenu}
                  className="group relative flex items-center gap-3 rounded-lg px-3 py-3 text-sm md:py-2 text-muted transition-colors hover:bg-surface-2 hover:text-fg [&.active]:bg-gradient-to-r [&.active]:from-accent/15 [&.active]:to-transparent [&.active]:font-medium [&.active]:text-fg"
                >
                  <span className="text-muted transition-colors group-hover:text-fg group-[.active]:text-accent">
                    {icons[n.icon]}
                  </span>
                  {t(n.key)}
                  <span
                    aria-hidden
                    className="absolute top-1.5 bottom-1.5 left-0 hidden w-0.5 rounded-full bg-accent group-[.active]:block"
                  />
                </Link>
              ))}
            </div>
          );
        })}
        <div className="mt-auto flex shrink-0 flex-col gap-3 border-t border-border pt-4">
          <div className="flex items-center gap-3 px-1">
            <span className="inline-flex h-9 w-9 shrink-0 items-center justify-center rounded-full bg-gradient-to-br from-accent-2 to-accent text-xs font-bold text-bg">
              {initials}
            </span>
            <span className="min-w-0 leading-tight">
              <span className="block truncate text-sm">{me.data.email}</span>
              <span className="block text-xs text-muted">{t(`role.${me.data.role}`)}</span>
            </span>
          </div>
          <div className="flex items-center justify-between gap-2 px-1">
            <LangSwitch />
            <span className="flex gap-1.5">
              <button
                type="button"
                className={iconBtn}
                onClick={toggleTheme}
                aria-label={theme === "dark" ? t("theme.light") : t("theme.dark")}
                title={theme === "dark" ? t("theme.light") : t("theme.dark")}
              >
                {theme === "dark" ? icons.sun : icons.moon}
              </button>
              <button
                type="button"
                className={iconBtn}
                onClick={() => logout.mutate()}
                aria-label={t("auth.logout")}
                title={t("auth.logout")}
              >
                {icons.logout}
              </button>
            </span>
          </div>
        </div>
        </div>
      </nav>
      <main className="min-w-0 flex-1">
        <LicenseBanner />
        <div key={path} className="fade-in mx-auto max-w-[1600px] p-4 md:p-8">
          <Outlet />
        </div>
      </main>
    </div>
  );
}
