"use client";

import { useEffect, useState } from "react";

type PlanState<Plan> = { key: string; data?: Plan; error?: unknown };

/** Plan et vérifications calculés par le moteur local, peu après la dernière modification. `read` doit être une fonction stable. */
export function usePlan<Spec, Plan>(spec: Spec, read: (spec: Spec) => Promise<Plan>, delayMs = 150) {
  const key = JSON.stringify(spec);
  const [state, setState] = useState<PlanState<Plan> | null>(null);

  useEffect(() => {
    let cancelled = false;
    const timer = window.setTimeout(() => {
      read(JSON.parse(key) as Spec)
        .then((data) => !cancelled && setState({ key, data }))
        // Le dernier plan valable reste affiché pendant une erreur passagère.
        .catch((error: unknown) => !cancelled && setState((previous) => ({ key, data: previous?.data, error })));
    }, delayMs);
    return () => {
      cancelled = true;
      window.clearTimeout(timer);
    };
  }, [key, read, delayMs]);

  return { plan: state?.data, error: state?.key === key ? state.error : undefined, pending: state?.key !== key };
}
