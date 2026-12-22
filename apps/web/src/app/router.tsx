import {
  Navigate,
  Outlet,
  createRootRoute,
  createRoute,
  createRouter,
  type RouterHistory,
} from "@tanstack/react-router";
import { useMe } from "../auth/useAuth";
import { OverviewPage } from "../fleet/OverviewPage";
import { SitesPage } from "../fleet/SitesPage";
import { parseSearch } from "../history/search";
import { Suspense, lazy } from "react";
import { useTranslation } from "react-i18next";
import { LoginPage } from "../pages/LoginPage";
import { NotFound } from "../pages/NotFound";
import { AppShell } from "./AppShell";

// Screens with charts (ECharts) load on demand so the first paint ships only the shell + overview.
const SitePage = lazy(() => import("../site/SitePage").then((m) => ({ default: m.SitePage })));
const InverterPage = lazy(() => import("../device/InverterPage").then((m) => ({ default: m.InverterPage })));
const ControlPage = lazy(() => import("../control/ControlPage").then((m) => ({ default: m.ControlPage })));
const AnalyticsPage = lazy(() => import("../analytics/AnalyticsPage").then((m) => ({ default: m.AnalyticsPage })));
const PlanPage = lazy(() => import("../plan/PlanPage").then((m) => ({ default: m.PlanPage })));
const AlarmsPage = lazy(() => import("../alarms/AlarmsPage").then((m) => ({ default: m.AlarmsPage })));
const NotifyPage = lazy(() => import("../notify/NotifyPage").then((m) => ({ default: m.NotifyPage })));
const UsersPage = lazy(() => import("../users/UsersPage").then((m) => ({ default: m.UsersPage })));
const AuditPage = lazy(() => import("../audit/AuditPage").then((m) => ({ default: m.AuditPage })));
const SettingsPage = lazy(() => import("../settings/SettingsPage").then((m) => ({ default: m.SettingsPage })));
const SystemPage = lazy(() => import("../system/SystemPage").then((m) => ({ default: m.SystemPage })));
const ChartsPage = lazy(() => import("../history/ChartsPage").then((m) => ({ default: m.ChartsPage })));

function Loading({ children }: { children: React.ReactNode }) {
  const { t } = useTranslation();
  return <Suspense fallback={<p className="text-muted">{t("common.loading")}</p>}>{children}</Suspense>;
}

const rootRoute = createRootRoute({ component: Outlet });

function LoginRoute() {
  const me = useMe();
  if (me.data) return <Navigate to="/" />;
  return <LoginPage />;
}

const loginRoute = createRoute({ getParentRoute: () => rootRoute, path: "/login", component: LoginRoute });
const appRoute = createRoute({ getParentRoute: () => rootRoute, id: "app", component: AppShell });
/** Numeric id of a path segment, or null for something like /sites/abc. */
const idOf = (s: string) => (/^\d+$/.test(s) ? Number(s) : null);
const overviewRoute = createRoute({ getParentRoute: () => appRoute, path: "/", component: () => <OverviewPage /> });
const sitesRoute = createRoute({ getParentRoute: () => appRoute, path: "/sites", component: () => <SitesPage /> });
const siteRoute = createRoute({
  getParentRoute: () => appRoute,
  path: "/sites/$siteId",
  component: function SiteRoute() {
    const siteId = idOf(siteRoute.useParams().siteId);
    if (siteId === null) return <NotFound />;
    return (
      <Loading>
        <SitePage key={siteId} siteId={siteId} />
      </Loading>
    );
  },
});
const deviceRoute = createRoute({
  getParentRoute: () => appRoute,
  path: "/devices/$deviceId",
  component: function DeviceRoute() {
    const deviceId = idOf(deviceRoute.useParams().deviceId);
    if (deviceId === null) return <NotFound />;
    return (
      <Loading>
        <InverterPage key={deviceId} deviceId={deviceId} />
      </Loading>
    );
  },
});
const chartsRoute = createRoute({
  getParentRoute: () => appRoute,
  path: "/charts",
  validateSearch: parseSearch,
  component: function ChartsRoute() {
    const search = chartsRoute.useSearch();
    const navigate = chartsRoute.useNavigate();
    return (
      <Loading>
        <ChartsPage search={search} onChange={(s) => void navigate({ search: s, replace: true })} />
      </Loading>
    );
  },
});
const controlRoute = createRoute({
  getParentRoute: () => appRoute,
  path: "/control",
  component: () => (
    <Loading>
      <ControlPage />
    </Loading>
  ),
});
const notifyRoute = createRoute({
  getParentRoute: () => appRoute,
  path: "/notifications",
  component: () => (
    <Loading>
      <NotifyPage />
    </Loading>
  ),
});
const usersRoute = createRoute({
  getParentRoute: () => appRoute,
  path: "/users",
  component: () => (
    <Loading>
      <UsersPage />
    </Loading>
  ),
});
const auditRoute = createRoute({
  getParentRoute: () => appRoute,
  path: "/audit",
  component: () => (
    <Loading>
      <AuditPage />
    </Loading>
  ),
});
const alarmsRoute = createRoute({
  getParentRoute: () => appRoute,
  path: "/alarms",
  validateSearch: (s: Record<string, unknown>): { site?: number } =>
    s.site !== undefined && Number.isFinite(Number(s.site)) ? { site: Number(s.site) } : {},
  component: function AlarmsRoute() {
    const { site } = alarmsRoute.useSearch();
    return (
      <Loading>
        <AlarmsPage key={site ?? "all"} initialSite={site} />
      </Loading>
    );
  },
});
const planRoute = createRoute({
  getParentRoute: () => appRoute,
  path: "/plan",
  component: () => (
    <Loading>
      <PlanPage />
    </Loading>
  ),
});
const analyticsRoute = createRoute({
  getParentRoute: () => appRoute,
  path: "/analytics",
  component: () => (
    <Loading>
      <AnalyticsPage />
    </Loading>
  ),
});
const settingsRoute = createRoute({
  getParentRoute: () => appRoute,
  path: "/settings",
  component: () => (
    <Loading>
      <SettingsPage />
    </Loading>
  ),
});

const systemRoute = createRoute({
  getParentRoute: () => appRoute,
  path: "/system",
  component: () => (
    <Loading>
      <SystemPage />
    </Loading>
  ),
});

// Any other address: inside the shell, so the menu stays (signed-out users go to the login page).
const unknownRoute = createRoute({ getParentRoute: () => appRoute, path: "$", component: NotFound });

const routeTree = rootRoute.addChildren([
  loginRoute,
  appRoute.addChildren([overviewRoute, sitesRoute, siteRoute, deviceRoute, chartsRoute, controlRoute, planRoute, analyticsRoute, alarmsRoute, notifyRoute, usersRoute, auditRoute, systemRoute, settingsRoute, unknownRoute]),
]);

export function makeRouter(history?: RouterHistory) {
  return createRouter({ routeTree, history, defaultNotFoundComponent: NotFound });
}

declare module "@tanstack/react-router" {
  interface Register {
    router: ReturnType<typeof makeRouter>;
  }
}
