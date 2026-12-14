"use client";

import { createContext, useCallback, useContext, useMemo } from "react";
import { useJob } from "@/hooks/useJob";
import { api } from "@/lib/api";
import type { GenerationJob, GenerationRequest, GenerationState } from "@/lib/types";

const ACTIVE: ReadonlySet<GenerationState> = new Set(["starting_engine", "loading", "sampling", "decoding"]);

export const isActive = (job: GenerationJob | null): boolean => job !== null && ACTIVE.has(job.state);

type Generation = {
  job: GenerationJob | null;
  start: (request: GenerationRequest, projectId: string | null) => Promise<void>;
  cancel: () => Promise<void>;
};

const GenerationContext = createContext<Generation | null>(null);

/** Génération en cours, partagée par toutes les pages. Pendant le calcul, l'état réel est relu chaque seconde. */
export function GenerationProvider({ children }: { children: React.ReactNode }) {
  const [job, setJob] = useJob(api.generation.current, 1000);
  const start = useCallback(async (request: GenerationRequest, projectId: string | null) => {
    setJob(await api.generation.start(request, projectId));
  }, [setJob]);
  const cancel = useCallback(async () => setJob(await api.generation.cancel()), [setJob]);

  const value = useMemo(() => ({ job, start, cancel }), [job, start, cancel]);
  return <GenerationContext value={value}>{children}</GenerationContext>;
}

export function useGeneration(): Generation {
  const value = useContext(GenerationContext);
  if (!value) throw new Error("useGeneration doit être utilisé dans GenerationProvider");
  return value;
}
