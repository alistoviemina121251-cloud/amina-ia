"use client";

import { useEffect, useState } from "react";

/**
 * Dernière tâche d'un moteur, relue régulièrement : `activeMs` pendant un calcul, plus rarement sinon (une tâche peut être
 * lancée depuis une autre fenêtre). `read` doit être une fonction stable.
 */
export function useJob<Job extends { finished_at: string | null }>(read: () => Promise<Job | null>, activeMs: number) {
  const [job, setJob] = useState<Job | null>(null);
  const active = job !== null && job.finished_at === null;

  useEffect(() => {
    let cancelled = false;
    const refresh = () =>
      read()
        .then((current) => !cancelled && setJob(current))
        .catch(() => {
          /* moteur injoignable : l'en-tête l'indique déjà, le tour suivant réessaie */
        });
    void refresh();
    const timer = window.setInterval(refresh, active ? activeMs : 15000);
    return () => {
      cancelled = true;
      window.clearInterval(timer);
    };
  }, [read, active, activeMs]);

  return [job, setJob] as const;
}
