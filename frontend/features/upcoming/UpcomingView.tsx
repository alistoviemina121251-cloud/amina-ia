"use client";

import { useEffect, useState } from "react";
import { CircleDashed, Construction, Info } from "lucide-react";
import { useDocumentTitle } from "@/hooks/useDocumentTitle";
import { api } from "@/lib/api";
import { format, useI18n } from "@/lib/i18n";
import type { UpcomingPhase } from "@/lib/navigation";
import type { CompatibilityResponse } from "@/lib/types";
import type { Dictionary } from "@/locales/fr";

type PageKey = keyof Dictionary["upcoming"]["pages"];

/** Modèles capables de cette tâche, et ce que cette machine peut en faire. */
function LiveStatus({ task }: { task: "image_to_video" }) {
  const { dict } = useI18n();
  const [compatibility, setCompatibility] = useState<CompatibilityResponse | null>(null);
  const [offline, setOffline] = useState(false);

  useEffect(() => {
    let cancelled = false;
    api
      .compatibility()
      .then((result) => !cancelled && setCompatibility(result))
      .catch(() => !cancelled && setOffline(true));
    return () => {
      cancelled = true;
    };
  }, []);

  const items = compatibility?.items.filter((item) => item.model.tasks.includes(task)) ?? [];
  const runnable = items.some((item) => item.status === "compatible" || item.status === "limited");
  return (
    <section className="rounded-2xl border border-line bg-ink-900/70 p-5">
      <h2 className="mb-3 text-sm font-semibold text-white">{dict.upcoming.statusTitle}</h2>
      {compatibility ? (
        <>
          <ul className="flex flex-col gap-2">
            {items.map((item) => (
              <li key={item.model.id} className="flex flex-wrap items-center justify-between gap-2 rounded-lg bg-white/5 px-3 py-2 text-sm">
                <span className="text-zinc-200">{item.model.name}</span>
                <span className="text-xs text-zinc-400">{dict.dashboard.statuses[item.status]}</span>
              </li>
            ))}
          </ul>
          {!runnable ? <p className="mt-3 text-sm text-amber-200">{dict.upcoming.noCompatibleModel}</p> : null}
        </>
      ) : (
        <p className="text-sm text-zinc-500">{offline ? dict.backend.offline : dict.common.loading}</p>
      )}
    </section>
  );
}

/** Page honnête pour une fonctionnalité pas encore développée : rien n'est simulé. */
export function UpcomingView({ page, phase }: { page: PageKey; phase: UpcomingPhase }) {
  const { dict } = useI18n();
  const content = dict.upcoming.pages[page];
  useDocumentTitle(content.title);

  return (
    <div className="mx-auto flex max-w-3xl flex-col gap-6">
      <header className="amina-fade-up flex flex-col gap-3">
        <span className="inline-flex w-fit items-center gap-1.5 rounded-full border border-amber-400/30 bg-amber-400/10 px-3 py-1 text-xs font-medium text-amber-100">
          <Construction className="size-3.5" aria-hidden="true" />
          {format(dict.upcoming.badge, { phase: phase === "later" ? dict.common.later : format(dict.common.phase, { n: phase }) })}
        </span>
        <h1 className="text-2xl font-semibold text-white sm:text-3xl">{content.title}</h1>
        <p className="text-sm text-zinc-300">{content.description}</p>
      </header>

      <section className="rounded-2xl border border-line bg-ink-900/70 p-5">
        <h2 className="text-sm font-semibold text-white">{dict.upcoming.plannedTitle}</h2>
        <ul className="mt-3 flex flex-col gap-2 text-sm text-zinc-300">
          {content.items.map((item) => (
            <li key={item} className="flex items-start gap-2">
              <CircleDashed className="mt-0.5 size-4 shrink-0 text-zinc-500" aria-hidden="true" />
              {item}
            </li>
          ))}
        </ul>
        <p className="mt-4 flex items-start gap-2 rounded-lg border border-sky-400/20 bg-sky-400/5 px-3 py-2 text-xs text-sky-100">
          <Info className="mt-0.5 size-3.5 shrink-0" aria-hidden="true" />
          {content.note}
        </p>
      </section>

      <LiveStatus task="image_to_video" />
    </div>
  );
}
