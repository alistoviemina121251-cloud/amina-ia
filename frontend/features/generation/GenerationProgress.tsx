"use client";

import { useState } from "react";
import { CircleX, LoaderCircle } from "lucide-react";
import { useGeneration } from "@/features/generation/GenerationContext";
import { useByteFormat, useErrorMessage } from "@/features/models/useModelManager";
import { format, useI18n } from "@/lib/i18n";
import type { GenerationJob } from "@/lib/types";

/** Progression réelle : la barre n'existe que pendant le calcul, où ComfyUI annonce chaque étape. */
export function GenerationProgress({ job, showPrompt }: { job: GenerationJob; showPrompt: boolean }) {
  const { dict } = useI18n();
  const t = dict.generation;
  const { cancel } = useGeneration();
  const { duration } = useByteFormat();
  const errorMessage = useErrorMessage();
  const [error, setError] = useState<string | null>(null);
  const percent = job.state === "sampling" ? Math.round((job.step / job.total_steps) * 100) : null;

  const onCancel = async () => {
    setError(null);
    try {
      await cancel();
    } catch (cause) {
      setError(errorMessage(cause));
    }
  };

  return (
    <div className="flex w-full max-w-sm flex-col items-center gap-3 p-4 text-center">
      <LoaderCircle className="size-6 animate-spin text-amina-violet" aria-hidden="true" />
      <p className="text-sm font-medium text-white" role="status">
        {job.cancelling ? t.cancelling : t.states[job.state]}
      </p>
      {percent !== null ? (
        <>
          <div
            role="progressbar"
            aria-valuemin={0}
            aria-valuemax={job.total_steps}
            aria-valuenow={job.step}
            aria-label={t.states.sampling}
            className="h-2 w-full overflow-hidden rounded-full bg-white/10"
          >
            <div
              className="h-full rounded-full bg-linear-to-r from-amina-violet to-amina-blue transition-[width] duration-500"
              style={{ width: `${percent}%` }}
            />
          </div>
          <p className="text-xs tabular-nums text-zinc-300">
            {format(t.step, { step: job.step, total: job.total_steps })}
            {job.eta_s !== null ? ` · ${format(t.eta, { time: duration(job.eta_s) })}` : ""}
          </p>
        </>
      ) : null}
      <p className="text-xs tabular-nums text-zinc-500">{format(t.elapsed, { time: duration(job.elapsed_s) })}</p>
      {showPrompt ? <p className="line-clamp-2 text-xs text-zinc-400">{format(t.otherProject, { prompt: job.prompt })}</p> : null}
      <button
        type="button"
        onClick={onCancel}
        disabled={job.cancelling}
        className="inline-flex items-center gap-1.5 rounded-lg border border-line bg-ink-900 px-3 py-1.5 text-sm text-zinc-200 hover:text-white disabled:opacity-50"
      >
        <CircleX className="size-4" aria-hidden="true" />
        {dict.common.cancel}
      </button>
      {error ? <p className="text-xs text-rose-300">{error}</p> : null}
    </div>
  );
}
