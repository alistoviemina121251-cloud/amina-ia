"use client";

import { useState } from "react";
import { CircleX, LoaderCircle } from "lucide-react";
import { smallButtonClass } from "@/components/form";
import { useErrorMessage } from "@/features/models/useModelManager";
import { useI18n } from "@/lib/i18n";

/** Calcul en cours : état, barre et compteur mesurés par le moteur, annulation. Sans `progress`, aucune barre n'est affichée. */
export function JobProgress({
  title,
  status,
  progress,
  elapsed,
  note,
  cancelling,
  onCancel,
}: {
  title?: string;
  status: string;
  progress?: { value: number; total: number; label: string; text: string } | null;
  elapsed: string;
  note?: string | null;
  cancelling: boolean;
  onCancel: () => Promise<void>;
}) {
  const { dict } = useI18n();
  const errorMessage = useErrorMessage();
  const [error, setError] = useState<string | null>(null);

  return (
    <div className="flex flex-col items-center gap-3 rounded-xl border border-dashed border-white/15 bg-ink-950/80 p-6 text-center">
      <LoaderCircle className="size-6 animate-spin text-amina-violet" aria-hidden="true" />
      {title ? <p className="max-w-full truncate text-xs text-zinc-400">{title}</p> : null}
      <p className="text-sm font-medium text-white" role="status">
        {status}
      </p>
      {progress ? (
        <>
          <div
            role="progressbar"
            aria-valuemin={0}
            aria-valuemax={progress.total}
            aria-valuenow={progress.value}
            aria-valuetext={progress.text}
            aria-label={progress.label}
            className="h-2 w-full max-w-sm overflow-hidden rounded-full bg-white/10"
          >
            <div
              className="h-full rounded-full bg-linear-to-r from-amina-violet to-amina-blue transition-[width] duration-500"
              style={{ width: `${(progress.value / progress.total) * 100}%` }}
            />
          </div>
          <p className="text-xs tabular-nums text-zinc-300">{progress.text}</p>
        </>
      ) : null}
      <p className="text-xs tabular-nums text-zinc-500">{elapsed}</p>
      {note ? <p className="text-xs text-zinc-400">{note}</p> : null}
      <button
        type="button"
        disabled={cancelling}
        onClick={() => {
          setError(null);
          onCancel().catch((cause: unknown) => setError(errorMessage(cause)));
        }}
        className={smallButtonClass}
      >
        <CircleX className="size-4" aria-hidden="true" />
        {dict.common.cancel}
      </button>
      {error ? <p className="text-xs text-rose-300">{error}</p> : null}
    </div>
  );
}
