"use client";

import { Film } from "lucide-react";
import { JobProgress } from "@/components/JobProgress";
import { Failure } from "@/features/audio/parts";
import { VideoResult } from "@/features/generation/VideoResult";
import { useByteFormat, useReasonMessage } from "@/features/models/useModelManager";
import { isExporting, useMontageJob } from "@/features/montage/MontageJobContext";
import { format, useI18n } from "@/lib/i18n";
import type { Video } from "@/lib/types";

/** Export en cours, dernière vidéo exportée de ce montage, ou cadre vide. */
export function ResultPanel({ montageId, videos, onDeleted }: { montageId: string | null; videos: Video[]; onDeleted: () => void }) {
  const { dict } = useI18n();
  const t = dict.montage.result;
  const { job, cancel } = useMontageJob();
  const { duration } = useByteFormat();
  const reasonMessage = useReasonMessage();
  const own = job !== null && job.montage_id === montageId ? job : null;
  const video = montageId ? videos.find((item) => item.montage?.montage_id === montageId) : undefined;

  return (
    <section className="rounded-2xl border border-line bg-ink-900/70 p-5">
      <h2 className="mb-4 text-sm font-semibold text-white">{t.title}</h2>
      {own?.state === "failed" && own.error ? (
        <div className="mb-3">
          <Failure message={reasonMessage(own.error)} />
        </div>
      ) : null}
      {own?.state === "cancelled" ? <p className="mb-3 text-sm text-zinc-400">{t.cancelled}</p> : null}
      {job && isExporting(job) ? (
        <JobProgress
          status={job.cancelling ? t.cancelling : job.state === "preparing" ? t.preparing : t.encoding}
          progress={
            job.state === "encoding"
              ? {
                  value: job.step,
                  total: job.total_steps,
                  label: t.encoding,
                  text: [format(t.frame, { frame: job.step, total: job.total_steps }), job.eta_s !== null ? format(t.eta, { time: duration(job.eta_s) }) : null]
                    .filter(Boolean)
                    .join(" · "),
                }
              : null
          }
          elapsed={format(t.elapsed, { time: duration(job.elapsed_s) })}
          note={own ? null : format(t.other, { name: job.montage_name })}
          cancelling={job.cancelling}
          onCancel={cancel}
        />
      ) : video ? (
        <VideoResult key={video.id} video={video} onDeleted={onDeleted} />
      ) : (
        <div className="flex flex-col items-center gap-2 rounded-xl border border-dashed border-white/15 bg-ink-950/80 p-8 text-center">
          <Film className="size-6 text-amina-violet" aria-hidden="true" />
          <p className="text-xs text-zinc-400">{t.empty}</p>
        </div>
      )}
    </section>
  );
}
