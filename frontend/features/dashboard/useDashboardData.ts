"use client";

import { useCallback, useEffect, useState } from "react";
import { api, ApiError } from "@/lib/api";
import type { CompatibilityResponse, HardwareReport } from "@/lib/types";

export type DashboardData =
  | { status: "loading" }
  | { status: "offline" }
  | { status: "error"; message: string }
  | { status: "ready"; hardware: HardwareReport; compatibility: CompatibilityResponse };

/** Charge le diagnostic réel et la compatibilité des modèles. `refresh()` relance une vraie détection. */
export function useDashboardData() {
  const [data, setData] = useState<DashboardData>({ status: "loading" });
  const [request, setRequest] = useState({ id: 0, force: false });
  const [refreshing, setRefreshing] = useState(false);

  useEffect(() => {
    let cancelled = false;
    (async () => {
      try {
        const hardware = await api.hardware(request.force);
        const compatibility = await api.compatibility();
        if (!cancelled) setData({ status: "ready", hardware, compatibility });
      } catch (error) {
        if (cancelled) return;
        if (error instanceof ApiError && error.kind === "offline") setData({ status: "offline" });
        else setData({ status: "error", message: error instanceof Error ? error.message : String(error) });
      } finally {
        if (!cancelled) setRefreshing(false);
      }
    })();
    return () => {
      cancelled = true;
    };
  }, [request]);

  const refresh = useCallback(() => {
    setRefreshing(true);
    setRequest((previous) => ({ id: previous.id + 1, force: true }));
  }, []);

  return { data, refresh, refreshing };
}
