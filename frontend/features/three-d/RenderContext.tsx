"use client";

import { createContext, useCallback, useContext, useMemo } from "react";
import { useJob } from "@/hooks/useJob";
import { api } from "@/lib/api";
import type { RenderJob } from "@/lib/types";

export const isRendering = (job: RenderJob | null): boolean => job !== null && (job.state === "preparing" || job.state === "rendering");

type Render = {
  job: RenderJob | null;
  start: (sceneId: string) => Promise<void>;
  cancel: () => Promise<void>;
};

const RenderContext = createContext<Render | null>(null);

/** Rendu Blender en cours, partagé par toutes les pages. Pendant le calcul, l'état réel est relu chaque seconde. */
export function RenderProvider({ children }: { children: React.ReactNode }) {
  const [job, setJob] = useJob(api.threeD.render.current, 1000);
  const start = useCallback(async (sceneId: string) => setJob(await api.threeD.scenes.render(sceneId)), [setJob]);
  const cancel = useCallback(async () => setJob(await api.threeD.render.cancel()), [setJob]);

  const value = useMemo(() => ({ job, start, cancel }), [job, start, cancel]);
  return <RenderContext value={value}>{children}</RenderContext>;
}

export function useRender(): Render {
  const value = useContext(RenderContext);
  if (!value) throw new Error("useRender doit être utilisé dans RenderProvider");
  return value;
}
