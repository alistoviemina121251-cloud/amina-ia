"use client";

import { useEffect, useState } from "react";
import { api } from "@/lib/api";
import type { Health } from "@/lib/types";

export type BackendState = { status: "checking" } | { status: "online"; health: Health } | { status: "offline" };

/** Interroge /api/health toutes les `intervalMs` millisecondes. */
export function useBackendHealth(intervalMs = 10000): BackendState {
  const [state, setState] = useState<BackendState>({ status: "checking" });

  useEffect(() => {
    let cancelled = false;
    const check = () => {
      api
        .health()
        .then((health) => !cancelled && setState({ status: "online", health }))
        .catch(() => !cancelled && setState({ status: "offline" }));
    };
    check();
    const timer = window.setInterval(check, intervalMs);
    return () => {
      cancelled = true;
      window.clearInterval(timer);
    };
  }, [intervalMs]);

  return state;
}
