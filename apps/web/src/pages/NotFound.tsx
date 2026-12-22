import { Link } from "@tanstack/react-router";
import { useTranslation } from "react-i18next";
import { usePageTitle } from "../components/title";

export function NotFound() {
  const { t } = useTranslation();
  usePageTitle(t("notFound.title"));
  return (
    <div className="card mx-auto mt-10 max-w-md space-y-3 p-6 text-center">
      <h1 className="text-xl font-semibold">{t("notFound.title")}</h1>
      <p className="text-sm text-muted">{t("notFound.text")}</p>
      <Link to="/" className="inline-block rounded-lg bg-accent px-3 py-1.5 text-sm font-medium text-bg">
        {t("notFound.home")}
      </Link>
    </div>
  );
}
