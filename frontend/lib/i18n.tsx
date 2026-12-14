"use client";

import { createContext, useCallback, useContext, useEffect, useMemo, useSyncExternalStore } from "react";
import { en } from "@/locales/en";
import { fr, type Dictionary } from "@/locales/fr";

export type Locale = "fr" | "en";

const STORAGE_KEY = "amina.locale";
const DICTIONARIES: Record<Locale, Dictionary> = { fr, en };
const listeners = new Set<() => void>();

/** Langue choisie, sinon celle de Windows ou du navigateur : le français, ou l'anglais pour toutes les autres. */
function readLocale(): Locale {
  const chosen = window.localStorage.getItem(STORAGE_KEY) ?? window.navigator.language;
  return chosen.startsWith("fr") ? "fr" : "en";
}

function subscribe(callback: () => void) {
  listeners.add(callback);
  window.addEventListener("storage", callback);
  return () => {
    listeners.delete(callback);
    window.removeEventListener("storage", callback);
  };
}

/** Remplace les jetons {nom} par les valeurs fournies. */
export function format(template: string, values: Record<string, string | number> = {}): string {
  return template.replace(/\{(\w+)\}/g, (match, key: string) => (key in values ? String(values[key]) : match));
}

type I18nContextValue = {
  locale: Locale;
  dict: Dictionary;
  setLocale: (locale: Locale) => void;
  formatNumber: (value: number, maximumFractionDigits?: number) => string;
  formatDate: (iso: string) => string;
};

const I18nContext = createContext<I18nContextValue | null>(null);

export function I18nProvider({ children }: { children: React.ReactNode }) {
  // Le serveur rend en français ; le navigateur applique ensuite la langue enregistrée.
  const locale = useSyncExternalStore<Locale>(subscribe, readLocale, () => "fr");

  useEffect(() => {
    document.documentElement.lang = locale;
  }, [locale]);

  const setLocale = useCallback((next: Locale) => {
    window.localStorage.setItem(STORAGE_KEY, next);
    listeners.forEach((listener) => listener());
  }, []);

  const value = useMemo<I18nContextValue>(() => {
    const intlLocale = locale === "fr" ? "fr-FR" : "en-US";
    return {
      locale,
      dict: DICTIONARIES[locale],
      setLocale,
      formatNumber: (value, maximumFractionDigits = 1) =>
        new Intl.NumberFormat(intlLocale, { maximumFractionDigits }).format(value),
      formatDate: (iso) =>
        new Intl.DateTimeFormat(intlLocale, { dateStyle: "medium", timeStyle: "medium" }).format(new Date(iso)),
    };
  }, [locale, setLocale]);

  return <I18nContext.Provider value={value}>{children}</I18nContext.Provider>;
}

export function useI18n(): I18nContextValue {
  const context = useContext(I18nContext);
  if (!context) {
    throw new Error("useI18n doit être utilisé dans <I18nProvider>");
  }
  return context;
}
