"use client";

import { useState } from "react";
import { useSearchParams } from "next/navigation";
import { ErrorPanel, LoadingPanel, OfflineNotice } from "@/components/OfflineNotice";
import { StudioEditor } from "@/features/studio/StudioEditor";
import { buildInitialRequest, normalizeRequest } from "@/features/studio/studioState";
import { useStudioData } from "@/features/studio/useStudioData";
import { useDocumentTitle } from "@/hooks/useDocumentTitle";
import { format, useI18n } from "@/lib/i18n";
import type { Universe } from "@/lib/types";

/** Studio d'un univers. `?project=<id>` ouvre un projet enregistré. */
export function StudioView({ universe }: { universe: Universe }) {
  const { dict } = useI18n();
  const searchParams = useSearchParams();
  // Lu une seule fois : après le premier enregistrement, l'URL est mise à jour sans recharger le studio.
  const [projectId] = useState(() => searchParams.get("project"));
  const [attempt, setAttempt] = useState(0);
  const state = useStudioData(projectId, attempt);
  useDocumentTitle(dict.studio.universes[universe].title);

  if (state.status === "loading") return <LoadingPanel label={dict.common.loading} />;
  if (state.status === "offline") return <OfflineNotice onRetry={() => setAttempt((value) => value + 1)} />;
  if (state.status === "error") return <ErrorPanel message={format(dict.studio.loadError + " {message}", { message: state.message })} />;

  const { data } = state;
  const initialRequest = data.project
    ? normalizeRequest({ ...data.project.request, universe }, data.options)
    : buildInitialRequest(universe, data.options, data.compatibility, data.preferences);

  return <StudioEditor universe={universe} data={data} initialRequest={initialRequest} />;
}

export function StudioFallback() {
  return <div className="mx-auto h-96 max-w-7xl animate-pulse rounded-2xl border border-line bg-ink-900/40" aria-hidden="true" />;
}
