"use client";

import { useCallback, useEffect, useState } from "react";
import { api, ApiError } from "@/lib/api";
import { format, useI18n } from "@/lib/i18n";
import type { DownloadJob, JobState, ModelManagerResponse, Reason } from "@/lib/types";

export const ACTIVE_STATES: ReadonlySet<JobState> = new Set(["preparing", "downloading", "verifying"]);

export type ManagerState =
  | { status: "loading" }
  | { status: "offline" }
  | { status: "error"; message: string }
  | { status: "ready"; data: ModelManagerResponse };

/** État du gestionnaire. Pendant un téléchargement, la progression réelle est relue chaque seconde. */
export function useModelManager() {
  const [state, setState] = useState<ManagerState>({ status: "loading" });
  const [version, setVersion] = useState(0);
  const reload = useCallback(() => setVersion((value) => value + 1), []);

  useEffect(() => {
    let cancelled = false;
    api.manager
      .get()
      .then((data) => !cancelled && setState({ status: "ready", data }))
      .catch((error: unknown) => {
        if (cancelled) return;
        if (error instanceof ApiError && error.kind === "offline") setState({ status: "offline" });
        else setState({ status: "error", message: error instanceof Error ? error.message : String(error) });
      });
    return () => {
      cancelled = true;
    };
  }, [version]);

  const job = state.status === "ready" ? state.data.job : null;
  const active = job !== null && ACTIVE_STATES.has(job.state);

  useEffect(() => {
    if (!active) return;
    let cancelled = false;
    const timer = window.setInterval(async () => {
      try {
        const current = await api.manager.current();
        if (cancelled) return;
        if (!current || !ACTIVE_STATES.has(current.state)) {
          setVersion((value) => value + 1); // terminé : relire l'état des fichiers
          return;
        }
        setState((previous) =>
          previous.status === "ready" ? { status: "ready", data: { ...previous.data, job: current } } : previous,
        );
      } catch {
        /* moteur momentanément injoignable : le tour suivant réessaie */
      }
    }, 1000);
    return () => {
      cancelled = true;
      window.clearInterval(timer);
    };
  }, [active]);

  const applyJob = useCallback((next: DownloadJob) => {
    setState((previous) => (previous.status === "ready" ? { status: "ready", data: { ...previous.data, job: next } } : previous));
  }, []);

  return { state, reload, applyJob };
}

/** Formats lisibles : tailles en Go/Mo (base 1024, comme l'Explorateur Windows) et durées restantes. */
export function useByteFormat() {
  const { dict, formatNumber } = useI18n();
  const bytes = useCallback(
    (value: number) => {
      const gib = value / 1024 ** 3;
      if (gib >= 1) return format(dict.common.gb, { value: formatNumber(gib, 1) });
      return format(dict.common.mb, { value: formatNumber(value / 1024 ** 2, value < 10 * 1024 ** 2 ? 1 : 0) });
    },
    [dict, formatNumber],
  );
  const duration = useCallback(
    (seconds: number) => {
      if (seconds < 60) return format(dict.common.seconds, { value: Math.max(1, Math.round(seconds)) });
      if (seconds < 3600) return format(dict.common.minutes, { value: Math.round(seconds / 60) });
      return format(dict.common.hoursMinutes, { h: Math.floor(seconds / 3600), m: Math.round((seconds % 3600) / 60) });
    },
    [dict],
  );
  return { bytes, duration };
}

/** Message traduit d'un code d'erreur stable du moteur (repli : le code brut). */
export function useReasonMessage() {
  const { dict, formatNumber } = useI18n();
  return useCallback(
    (reason: Reason | { code?: string; params?: Reason["params"] }) => {
      const code = reason.code ?? "UNEXPECTED_ERROR";
      const template = ({ ...dict.models.errors, ...dict.components.errors, ...dict.generation.errors, ...dict.threeD.errors, ...dict.audio.errors, ...dict.montage.checks, ...dict.montage.errors } as Record<string, string>)[code];
      if (!template) return code;
      const params = Object.fromEntries(
        Object.entries(reason.params ?? {}).map(([key, value]) => [key, typeof value === "number" ? formatNumber(value) : value]),
      );
      return format(template, params);
    },
    [dict, formatNumber],
  );
}

/** Message traduit de n'importe quelle erreur d'appel au moteur. */
export function useErrorMessage() {
  const reasonMessage = useReasonMessage();
  return useCallback(
    (error: unknown) => {
      if (error instanceof ApiError && error.code) return reasonMessage(error);
      return error instanceof Error ? error.message : String(error);
    },
    [reasonMessage],
  );
}
