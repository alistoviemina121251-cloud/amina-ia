"use client";

import { useEffect, useState } from "react";
import { Film } from "lucide-react";
import { JobProgress } from "@/components/JobProgress";
import { VideoResult } from "@/features/generation/VideoResult";
import { useByteFormat, useReasonMessage } from "@/features/models/useModelManager";
import { isRendering, useRender } from "@/features/three-d/RenderContext";
import { api } from "@/lib/api";
import { format, useI18n } from "@/lib/i18n";
import type { RenderJob, Video } from "@/lib/types";

/** Progression réelle : Blender annonce chaque image terminée. */
function Progress({ job, otherScene }: { job: RenderJob; otherScene: boolean }) {
  const { dict } = useI18n();
  const t = dict.threeD.render;
  const { cancel } = useRender();
  const { duration } = useByteFormat();
  const counter = format(t.frame, { frame: job.frame, total: job.total_frames });
  return (
    <JobProgress
      status={job.cancelling ? t.cancelling : job.state === "preparing" ? t.preparing : t.rendering}
      progress={
        job.state === "rendering"
          ? {
              value: job.frame,
              total: job.total_frames,
              label: t.rendering,
              text: job.eta_s !== null ? `${counter} · ${format(t.eta, { time: duration(job.eta_s) })}` : counter,
            }
          : null
      }
      elapsed={format(t.elapsed, { time: duration(job.elapsed_s) })}
      note={otherScene ? format(t.otherScene, { name: job.scene_name }) : null}
      cancelling={job.cancelling}
      onCancel={cancel}
    />
  );
}

/** Rendu en cours, dernière vidéo de la scène, ou cadre vide. */
export function RenderPanel({ sceneId }: { sceneId: string | null }) {
  const { dict } = useI18n();
  const t = dict.threeD.render;
  const reasonMessage = useReasonMessage();
  const { job } = useRender();
  const [video, setVideo] = useState<Video | null>(null);
  const [version, setVersion] = useState(0);

  const active = isRendering(job);
  const ownJob = job !== null && job.scene_id === sceneId ? job : null;
  const finishedId = ownJob && !active ? ownJob.id : null;

  useEffect(() => {
    if (!sceneId) return;
    let cancelled = false;
    api.videos
      .list()
      .then((videos) => !cancelled && setVideo(videos.find((item) => item.scene_id === sceneId) ?? null))
      .catch(() => {
        /* moteur hors ligne : déjà signalé dans l'en-tête */
      });
    return () => {
      cancelled = true;
    };
  }, [sceneId, finishedId, version]);

  return (
    <section className="rounded-2xl border border-line bg-ink-900/70 p-5">
      <h2 className="mb-4 text-sm font-semibold text-white">{t.title}</h2>
      {ownJob?.state === "failed" && ownJob.error ? (
        <p className="mb-3 rounded-lg border border-rose-500/30 bg-rose-500/10 px-3 py-2 text-sm text-rose-100" role="alert">
          {reasonMessage(ownJob.error)}
        </p>
      ) : null}
      {ownJob?.state === "cancelled" ? <p className="mb-3 text-sm text-zinc-400">{t.cancelled}</p> : null}
      {active && job ? (
        <Progress job={job} otherScene={ownJob === null} />
      ) : video ? (
        <VideoResult key={video.id} video={video} onDeleted={() => setVersion((value) => value + 1)} />
      ) : (
        <div className="flex flex-col items-center gap-2 rounded-xl border border-dashed border-white/15 bg-ink-950/80 p-8 text-center">
          <Film className="size-6 text-amina-violet" aria-hidden="true" />
          <p className="text-xs text-zinc-400">{t.empty}</p>
        </div>
      )}
    </section>
  );
}
