"use client";

import { useEffect, useState } from "react";
import { Sparkles } from "lucide-react";
import { isActive, useGeneration } from "@/features/generation/GenerationContext";
import { GenerationProgress } from "@/features/generation/GenerationProgress";
import { VideoResult } from "@/features/generation/VideoResult";
import { useReasonMessage } from "@/features/models/useModelManager";
import { api } from "@/lib/api";
import { useI18n } from "@/lib/i18n";
import type { AspectRatio, Video } from "@/lib/types";

const ASPECT_CSS: Record<AspectRatio, string> = { "16:9": "16 / 9", "9:16": "9 / 16", "1:1": "1 / 1" };

/** Aperçu du studio : progression réelle, dernière vidéo du projet, ou cadre vide. */
export function PreviewPanel({ aspectRatio, projectId }: { aspectRatio: AspectRatio; projectId: string | null }) {
  const { dict } = useI18n();
  const t = dict.generation;
  const { job } = useGeneration();
  const reasonMessage = useReasonMessage();
  const [video, setVideo] = useState<Video | null>(null);
  const [version, setVersion] = useState(0);

  const active = isActive(job);
  const ownJob = job !== null && job.project_id === projectId ? job : null;
  const finishedId = ownJob && !active ? ownJob.id : null;

  useEffect(() => {
    if (!projectId) return;
    let cancelled = false;
    api.videos
      .list(projectId)
      .then((videos) => !cancelled && setVideo(videos[0] ?? null))
      .catch(() => {
        /* moteur hors ligne : déjà signalé dans l'en-tête */
      });
    return () => {
      cancelled = true;
    };
  }, [projectId, finishedId, version]);

  const frameStyle = { aspectRatio: ASPECT_CSS[aspectRatio], maxWidth: aspectRatio === "9:16" && !active ? "14.6rem" : undefined };

  return (
    <section className="rounded-2xl border border-line bg-ink-900/70 p-5">
      <h2 className="text-sm font-semibold text-white">{dict.studio.preview}</h2>
      {ownJob?.state === "failed" && ownJob.error ? (
        <p className="mt-3 rounded-lg border border-rose-500/30 bg-rose-500/10 px-3 py-2 text-sm text-rose-100" role="alert">
          {reasonMessage(ownJob.error)}
        </p>
      ) : null}
      {ownJob?.state === "cancelled" ? <p className="mt-3 text-sm text-zinc-400">{t.cancelled}</p> : null}
      <div className="mt-4">
        {video && !active ? (
          <VideoResult key={video.id} video={video} onDeleted={() => setVersion((value) => value + 1)} />
        ) : (
          <div
            className="mx-auto grid max-h-[26rem] min-h-64 w-full place-items-center rounded-xl border border-dashed border-white/15 bg-ink-950/80"
            style={frameStyle}
          >
            {active && job ? (
              <GenerationProgress job={job} showPrompt={ownJob === null} />
            ) : (
              <div className="flex max-w-xs flex-col items-center gap-2 p-4 text-center">
                <Sparkles className="size-6 text-amina-violet" aria-hidden="true" />
                <p className="text-xs text-zinc-400">{dict.studio.previewEmpty}</p>
              </div>
            )}
          </div>
        )}
      </div>
    </section>
  );
}
