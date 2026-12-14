"use client";

import { createContext, useCallback, useContext, useMemo } from "react";
import { useJob } from "@/hooks/useJob";
import { api } from "@/lib/api";
import type { MontageJob } from "@/lib/types";

export const isExporting = (job: MontageJob | null): boolean => job !== null && job.finished_at === null;

type MontageExport = {
  job: MontageJob | null;
  start: (montageId: string) => Promise<void>;
  cancel: () => Promise<void>;
};

const MontageJobContext = createContext<MontageExport | null>(null);

/** Export vidéo en cours, partagé par toutes les pages. */
export function MontageJobProvider({ children }: { children: React.ReactNode }) {
  const [job, setJob] = useJob(api.montage.job, 500);
  const start = useCallback(async (montageId: string) => setJob(await api.montage.export(montageId)), [setJob]);
  const cancel = useCallback(async () => setJob(await api.montage.cancel()), [setJob]);
  const value = useMemo(() => ({ job, start, cancel }), [job, start, cancel]);
  return <MontageJobContext value={value}>{children}</MontageJobContext>;
}

export function useMontageJob(): MontageExport {
  const value = useContext(MontageJobContext);
  if (!value) throw new Error("useMontageJob doit être utilisé dans MontageJobProvider");
  return value;
}
