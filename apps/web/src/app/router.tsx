import {
  Navigate,
  Outlet,
  createRootRoute,
  createRoute,
  createRouter,
  type RouterHistory,
} from "@tanstack/react-router";
import { useMe } from "../auth/useAuth";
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
const overviewRoute = createRoute({ getParentRoute: () => appRoute, path: "/", component: placeholder("nav.overview") });
const sitesRoute = createRoute({ getParentRoute: () => appRoute, path: "/sites", component: placeholder("nav.sites") });
const eventsRoute = createRoute({ getParentRoute: () => appRoute, path: "/events", component: placeholder("nav.events") });
const settingsRoute = createRoute({
  getParentRoute: () => appRoute,
  path: "/settings",
  component: placeholder("nav.settings"),
});

const routeTree = rootRoute.addChildren([
  loginRoute,
  appRoute.addChildren([overviewRoute, sitesRoute, eventsRoute, settingsRoute]),
]);

export function makeRouter(history?: RouterHistory) {
  return createRouter({ routeTree, history });
}

declare module "@tanstack/react-router" {
  interface Register {
    router: ReturnType<typeof makeRouter>;
  }
}
