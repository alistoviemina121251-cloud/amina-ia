"use client";

import { useEffect, useState } from "react";
import { api, ApiError } from "@/lib/api";
import type { CompatibilityResponse, Preferences, Project, StudioOptions } from "@/lib/types";

export type StudioData = {
  options: StudioOptions;
  compatibility: CompatibilityResponse;
  preferences: Preferences;
  project: Project | null;
  projectMissing: boolean;
};

export type StudioDataState =
  | { status: "loading" }
  | { status: "offline" }
  | { status: "error"; message: string }
  | { status: "ready"; data: StudioData };

/** Charge en parallèle tout ce dont le studio a besoin, et le projet demandé s'il y en a un. */
export function useStudioData(projectId: string | null, attempt: number): StudioDataState {
  const [state, setState] = useState<StudioDataState>({ status: "loading" });

  useEffect(() => {
    let cancelled = false;
    (async () => {
      try {
        const [options, compatibility, preferences, projectResult] = await Promise.all([
          api.studioOptions(),
          api.compatibility(),
          api.settings.get(),
          projectId
            ? api.projects.get(projectId).then(
                (project) => ({ project, missing: false }),
                (error: unknown) => {
                  if (error instanceof ApiError && error.status === 404) return { project: null, missing: true };
                  throw error;
                },
              )
            : Promise.resolve({ project: null, missing: false }),
        ]);
        if (!cancelled) {
          setState({
            status: "ready",
            data: { options, compatibility, preferences, project: projectResult.project, projectMissing: projectResult.missing },
          });
        }
      } catch (error) {
        if (cancelled) return;
        if (error instanceof ApiError && error.kind === "offline") setState({ status: "offline" });
        else setState({ status: "error", message: error instanceof Error ? error.message : String(error) });
      }
    })();
    return () => {
      cancelled = true;
    };
  }, [projectId, attempt]);

  return state;
}
