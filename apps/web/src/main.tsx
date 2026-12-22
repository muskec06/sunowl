import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { RouterProvider } from "@tanstack/react-router";
import { StrictMode } from "react";
import { createRoot } from "react-dom/client";
import { ApiError } from "./api/client";
import { makeRouter } from "./app/router";
import { applyTheme, initialTheme } from "./components/theme";
import "./i18n";
import "./index.css";

applyTheme(initialTheme());
// One retry, and none for 4xx: a broken screen must say so within seconds.
const retry = (count: number, e: Error) => count < 1 && !(e instanceof ApiError && e.status < 500);
const queryClient = new QueryClient({ defaultOptions: { queries: { refetchOnWindowFocus: false, retry } } });
const router = makeRouter();

createRoot(document.getElementById("root")!).render(
  <StrictMode>
    <QueryClientProvider client={queryClient}>
      <RouterProvider router={router} />
    </QueryClientProvider>
  </StrictMode>,
);
