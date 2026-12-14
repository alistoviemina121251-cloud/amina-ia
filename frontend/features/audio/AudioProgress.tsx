"use client";

import { CircleCheck } from "lucide-react";
import { JobProgress } from "@/components/JobProgress";
import { isWorking, useAudioJob } from "@/features/audio/AudioJobContext";
import { Failure, useClock } from "@/features/audio/parts";
import { VideoResult } from "@/features/generation/VideoResult";
import { useReasonMessage } from "@/features/models/useModelManager";
import { format, useI18n } from "@/lib/i18n";
import type { AudioJob, Video } from "@/lib/types";

function Running({ job }: { job: AudioJob }) {
  const { dict } = useI18n();
  const t = dict.audio.progress;
  const clock = useClock();
  const { cancel } = useAudioJob();
  // Passages lus, étapes de calcul ou images écrites : toujours des mesures du moteur.
  const templates: Partial<Record<AudioJob["state"], string>> = { speaking: t.passages, sampling: t.steps, encoding: t.frames };
  const template = job.total_steps > 0 ? templates[job.state] : undefined;
  // Le passage en cours est numéroté, mais la barre n'avance que pour un passage terminé.
  const shown = job.state === "speaking" ? Math.min(job.step + 1, job.total_steps) : job.step;
  return (
    <JobProgress
      title={job.title}
      status={job.cancelling ? t.cancelling : (t.states as Record<string, string>)[job.state]}
      progress={
        template
          ? {
              value: job.step,
              total: job.total_steps,
              label: t.title,
              text: format(template, { step: shown, total: job.total_steps, time: clock(job.audio_s) }),
            }
          : null
      }
      elapsed={format(t.elapsed, { time: clock(job.elapsed_s) })}
      cancelling={job.cancelling}
      onCancel={cancel}
    />
  );
}

/** Tâche en cours, ou résultat de la dernière. `videos` : une vidéo supprimée n'est plus affichée. */
export function AudioProgress({ videos, onVideoDeleted }: { videos: Video[]; onVideoDeleted: () => void }) {
  const { dict } = useI18n();
  const t = dict.audio.progress;
  const reasonMessage = useReasonMessage();
  const { job } = useAudioJob();
  const video = videos.find((item) => item.id === job?.video?.id) ?? null;

  return (
    <section className="rounded-2xl border border-line bg-ink-900/70 p-5">
      <h2 className="mb-4 text-sm font-semibold text-white">{t.title}</h2>
      {job === null ? <p className="text-sm text-zinc-400">{t.idle}</p> : null}
      {job && isWorking(job) ? <Running job={job} /> : null}
      {job?.state === "failed" && job.error ? <Failure message={reasonMessage(job.error)} /> : null}
      {job?.state === "cancelled" ? <p className="text-sm text-zinc-400">{t.cancelled}</p> : null}
      {job?.state === "completed" ? (
        <p className="flex items-start gap-2 text-sm text-emerald-200" role="status">
          <CircleCheck className="mt-0.5 size-4 shrink-0" aria-hidden="true" />
          {format(t.done, { title: job.title })}
        </p>
      ) : null}
      {video ? (
        <div className="mt-4">
          <VideoResult key={video.id} video={video} onDeleted={onVideoDeleted} />
        </div>
      ) : null}
    </section>
  );
}
