import i18n from "i18next";
import { initReactI18next } from "react-i18next";
import en from "./en.json";
import tr from "./tr.json";
import { storage } from "../storage";

export const LANGS = ["tr", "en"] as const;
export type Lang = (typeof LANGS)[number];
/** Each language's name in its own language (shown in the switch, never translated). */
export const LANG_NAMES: Record<Lang, string> = { tr: "Türkçe", en: "English" };

function isLang(v: unknown): v is Lang {
  return typeof v === "string" && (LANGS as readonly string[]).includes(v);
}

function initialLang(): Lang {
  const saved = storage.get("sunowl.lang");
  return isLang(saved) ? saved : "tr";
}

void i18n.use(initReactI18next).init({
  resources: { tr: { translation: tr }, en: { translation: en } },
  lng: initialLang(),
  fallbackLng: "tr",
  interpolation: { escapeValue: false },
});

if (typeof document !== "undefined") document.documentElement.lang = i18n.language;

export function setLang(lang: Lang): void {
  storage.set("sunowl.lang", lang);
  document.documentElement.lang = lang;
  void i18n.changeLanguage(lang);
}

/** Locale for number/date formatting; the UI always shows Europe/Istanbul time. */
export const TIME_ZONE = "Europe/Istanbul";
export function locale(lang: string): string {
  return lang === "en" ? "en-GB" : "tr-TR";
}

export default i18n;
