"use client";

import { Languages } from "lucide-react";
import { useI18n, type Locale } from "@/lib/i18n";

const OPTIONS: { value: Locale; label: string }[] = [
  { value: "fr", label: "FR" },
  { value: "en", label: "EN" },
];

export function LanguageSwitcher() {
  const { locale, setLocale, dict } = useI18n();
  return (
    <div role="group" aria-label={dict.common.language} className="flex items-center gap-1 rounded-lg border border-line bg-ink-900 p-1">
      <Languages className="mx-1 size-4 text-zinc-500" aria-hidden="true" />
      {OPTIONS.map((option) => (
        <button
          key={option.value}
          type="button"
          onClick={() => setLocale(option.value)}
          aria-pressed={locale === option.value}
          className={`rounded-md px-2 py-1 text-xs font-semibold transition-colors ${
            locale === option.value ? "bg-amina-violet/20 text-white" : "text-zinc-400 hover:text-white"
          }`}
        >
          {option.label}
        </button>
      ))}
    </div>
  );
}
