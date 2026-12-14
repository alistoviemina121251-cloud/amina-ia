"use client";

import { createContext, useCallback, useContext, useMemo } from "react";
import { useJob } from "@/hooks/useJob";
import { api } from "@/lib/api";
import type { ComponentId, ComponentJob } from "@/lib/types";

export const isInstalling = (job: ComponentJob | null): boolean => job !== null && job.finished_at === null;

type Installation = {
  job: ComponentJob | null;
  start: (id: ComponentId) => Promise<void>;
  cancel: () => Promise<void>;
};

const ComponentJobContext = createContext<Installation | null>(null);

/** Installation d'un programme en cours, partagée par toutes les pages. */
export function ComponentJobProvider({ children }: { children: React.ReactNode }) {
  const [job, setJob] = useJob(api.components.job, 500);
  const start = useCallback(async (id: ComponentId) => setJob(await api.components.install(id)), [setJob]);
  const cancel = useCallback(async () => setJob(await api.components.cancel()), [setJob]);
  const value = useMemo(() => ({ job, start, cancel }), [job, start, cancel]);
  return <ComponentJobContext value={value}>{children}</ComponentJobContext>;
}

export function useComponentJob(): Installation {
  const value = useContext(ComponentJobContext);
  if (!value) throw new Error("useComponentJob doit être utilisé dans ComponentJobProvider");
  return value;
}
