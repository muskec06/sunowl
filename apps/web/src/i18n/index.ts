import i18n from "i18next";
import { initReactI18next } from "react-i18next";
import en from "./en.json";
import tr from "./tr.json";
import { storage } from "../storage";

export const LANGS = ["tr", "en"] as const;
export type Lang = (typeof LANGS)[number];

function initialLang(): Lang {
  const saved = storage.get("sunowl.lang");
  return saved === "en" || saved === "tr" ? saved : "tr";
}

void i18n.use(initReactI18next).init({
  resources: { tr: { translation: tr }, en: { translation: en } },
  lng: initialLang(),
  fallbackLng: "tr",
  interpolation: { escapeValue: false },
});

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
