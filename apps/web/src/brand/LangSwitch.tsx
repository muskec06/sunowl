import { useTranslation } from "react-i18next";
import { LANG_NAMES, LANGS, setLang } from "../i18n";

/** Segmented language switch built from LANGS: adding a language = a JSON file + an entry in LANGS. */
export function LangSwitch({ className = "" }: { className?: string }) {
  const { i18n } = useTranslation();
  return (
    <div
      role="group"
      aria-label="Language / Dil"
      className={`inline-flex rounded-lg border border-border bg-surface-2 p-0.5 ${className}`}
    >
      {LANGS.map((l) => {
        const active = i18n.language === l;
        return (
          <button
            key={l}
            type="button"
            lang={l}
            aria-label={LANG_NAMES[l]}
            aria-pressed={active}
            onClick={() => setLang(l)}
            className={`rounded-md px-2.5 py-1 text-xs font-semibold uppercase tracking-wide transition-colors ${
              active ? "bg-accent text-bg shadow-sm" : "text-muted hover:text-fg"
            }`}
          >
            {l}
          </button>
        );
      })}
    </div>
  );
}
