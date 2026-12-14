"use client";

import { useCallback, useId } from "react";
import { TriangleExclamationPoint } from "lucide-react";
import { fieldClass, Label } from "@/components/form";
import { format, useI18n } from "@/lib/i18n";

/** Éléments communs aux trois onglets du Voice Studio. */

export const panelClass = "flex flex-col gap-5 rounded-2xl border border-line bg-ink-900/70 p-5";

/** Durées courtes : « 7,4 s », puis « 1 min 12 s ». */
export function useClock() {
  const { dict, formatNumber } = useI18n();
  return useCallback(
    (seconds: number) => {
      const short = (value: number, digits: number) => format(dict.common.seconds, { value: formatNumber(value, digits) });
      if (seconds < 60) return short(seconds, 1);
      const total = Math.round(seconds);
      return `${format(dict.common.minutes, { value: Math.floor(total / 60) })} ${short(total % 60, 0)}`;
    },
    [dict, formatNumber],
  );
}

/** Nom d'une langue dans la langue de l'interface, avec une majuscule, sauf `inSentence` (« espagnol », mais « Spanish »). */
export function useLanguageName() {
  const { locale } = useI18n();
  return useCallback(
    (id: string, inSentence = false) => {
      const name = new Intl.DisplayNames([locale], { type: "language" }).of(id) ?? id;
      return inSentence ? name : name.charAt(0).toLocaleUpperCase(locale) + name.slice(1);
    },
    [locale],
  );
}

export function Notice({ children }: { children: React.ReactNode }) {
  return (
    <p className="flex items-start gap-2 rounded-lg border border-amber-400/30 bg-amber-400/10 px-3 py-2 text-sm text-amber-100">
      <TriangleExclamationPoint className="mt-0.5 size-4 shrink-0" aria-hidden="true" />
      <span>{children}</span>
    </p>
  );
}

/** Avertit si la mémoire vive libre est plus petite que celle mesurée pendant ce calcul. */
export function LowMemory({ free, needed }: { free: number | null; needed: number }) {
  const { dict, formatNumber } = useI18n();
  return free !== null && free < needed ? <Notice>{format(dict.audio.lowMemory, { free: formatNumber(free) })}</Notice> : null;
}

export function Failure({ message }: { message: string | null }) {
  return message ? (
    <p className="rounded-lg border border-rose-500/30 bg-rose-500/10 px-3 py-2 text-sm text-rose-100" role="alert">
      {message}
    </p>
  ) : null;
}

/** Titre et graine, communs aux voix et aux bruitages. */
export function TitleAndSeed({
  title,
  seed,
  onTitle,
  onSeed,
}: {
  title: string;
  seed: number | null;
  onTitle: (value: string) => void;
  onSeed: (value: number | null) => void;
}) {
  const { dict } = useI18n();
  const t = dict.audio;
  const id = useId();
  return (
    <details className="rounded-lg border border-line bg-ink-950/60 px-3 py-2">
      <summary className="cursor-pointer text-sm text-zinc-300">{t.advanced}</summary>
      <div className="mt-3 grid grid-cols-1 gap-4 pb-2 sm:grid-cols-2">
        <div>
          <Label htmlFor={`${id}-title`}>{t.titleField}</Label>
          <input id={`${id}-title`} value={title} maxLength={120} onChange={(event) => onTitle(event.target.value)} className={fieldClass} />
        </div>
        <div>
          <Label htmlFor={`${id}-seed`}>{t.seed}</Label>
          <input
            id={`${id}-seed`}
            type="number"
            min={0}
            max={4294967295}
            value={seed ?? ""}
            onChange={(event) => {
              const value = Math.trunc(Number(event.target.value));
              onSeed(event.target.value === "" ? null : Math.min(4294967295, Math.max(0, value)));
            }}
            className={fieldClass}
          />
          <p className="mt-1 text-xs text-zinc-500">{t.seedHint}</p>
        </div>
      </div>
    </details>
  );
}
