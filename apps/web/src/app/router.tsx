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
import { InverterPage } from "../device/InverterPage";
import { ChartsPage, parseSearch } from "../history/ChartsPage";
import { SitePage } from "../site/SitePage";
import { LoginPage } from "../pages/LoginPage";
import { Placeholder } from "../pages/Placeholder";
import { AppShell } from "./AppShell";

const rootRoute = createRootRoute({ component: Outlet });

function LoginRoute() {
  const me = useMe();
  if (me.data) return <Navigate to="/" />;
  return <LoginPage />;
}

const loginRoute = createRoute({ getParentRoute: () => rootRoute, path: "/login", component: LoginRoute });
const appRoute = createRoute({ getParentRoute: () => rootRoute, id: "app", component: AppShell });
const placeholder = (titleKey: string) => () => <Placeholder titleKey={titleKey} />;
const overviewRoute = createRoute({ getParentRoute: () => appRoute, path: "/", component: () => <OverviewPage /> });
const sitesRoute = createRoute({ getParentRoute: () => appRoute, path: "/sites", component: placeholder("nav.sites") });
const siteRoute = createRoute({
  getParentRoute: () => appRoute,
  path: "/sites/$siteId",
  component: function SiteRoute() {
    const { siteId } = siteRoute.useParams();
    return <SitePage key={siteId} siteId={Number(siteId)} />;
  },
});
const deviceRoute = createRoute({
  getParentRoute: () => appRoute,
  path: "/devices/$deviceId",
  component: function DeviceRoute() {
    const { deviceId } = deviceRoute.useParams();
    return <InverterPage key={deviceId} deviceId={Number(deviceId)} />;
  },
});
const chartsRoute = createRoute({
  getParentRoute: () => appRoute,
  path: "/charts",
  validateSearch: parseSearch,
  component: function ChartsRoute() {
    const search = chartsRoute.useSearch();
    const navigate = chartsRoute.useNavigate();
    return <ChartsPage search={search} onChange={(s) => void navigate({ search: s, replace: true })} />;
  },
});
const eventsRoute = createRoute({ getParentRoute: () => appRoute, path: "/events", component: placeholder("nav.events") });
const settingsRoute = createRoute({
  getParentRoute: () => appRoute,
  path: "/settings",
  component: placeholder("nav.settings"),
});

const routeTree = rootRoute.addChildren([
  loginRoute,
  appRoute.addChildren([overviewRoute, sitesRoute, siteRoute, deviceRoute, chartsRoute, eventsRoute, settingsRoute]),
]);

export function makeRouter(history?: RouterHistory) {
  return createRouter({ routeTree, history });
}

declare module "@tanstack/react-router" {
  interface Register {
    router: ReturnType<typeof makeRouter>;
  }
}
