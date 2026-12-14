"use client";

import { useEffect, useState } from "react";
import { api } from "@/lib/api";
import type { GenerationRequest, PreflightResponse } from "@/lib/types";

type Result = { key: string; data?: PreflightResponse; error?: string };

/** Vérifie la requête auprès du moteur local, 300 ms après la dernière modification. `version` : à changer pour revérifier. */
export function usePreflight(request: GenerationRequest, version: number, delayMs = 300) {
  const key = JSON.stringify(request);
  const [result, setResult] = useState<Result | null>(null);

  useEffect(() => {
    let cancelled = false;
    const timer = window.setTimeout(() => {
      api
        .preflight(JSON.parse(key) as GenerationRequest)
        .then((data) => !cancelled && setResult({ key, data }))
        .catch((error: unknown) => !cancelled && setResult({ key, error: error instanceof Error ? error.message : String(error) }));
    }, delayMs);
    return () => {
      cancelled = true;
      window.clearTimeout(timer);
    };
  }, [key, version, delayMs]);

  return {
    data: result?.data,
    error: result?.key === key ? result.error : undefined,
    pending: result?.key !== key,
  };
}
