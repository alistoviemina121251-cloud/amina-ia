"use client";

import { useEffect, useRef, useState } from "react";
import { CircleCheck, Download, ExternalLink, Trash } from "lucide-react";
import { primaryButtonClass, smallButtonClass } from "@/components/form";
import { JobProgress } from "@/components/JobProgress";
import { isInstalling, useComponentJob } from "@/features/components/ComponentJobContext";
import { useByteFormat, useErrorMessage, useReasonMessage } from "@/features/models/useModelManager";
import { format, useI18n } from "@/lib/i18n";
import { api } from "@/lib/api";
import type { ComponentInfo, ComponentJob } from "@/lib/types";

/** Étape mesurée de l'installation : octets faits, débit et temps restant. `null` si l'étape ne peut pas être mesurée. */
function useMeasure() {
  const { dict } = useI18n();
  const t = dict.components;
  const { bytes, duration } = useByteFormat();
  return (job: ComponentJob) => {
    if (job.total_steps === 0) return null;
    const counted = format(t.progress, { done: bytes(job.step), total: bytes(job.total_steps) });
    const left = job.speed_bps ? (job.total_steps - job.step) / job.speed_bps : null;
    const speed = job.speed_bps && left !== null ? format(t.speed, { speed: bytes(job.speed_bps), time: duration(left) }) : null;
    return { value: job.step, total: job.total_steps, label: t.states[job.state], text: [counted, speed].filter(Boolean).join(" · ") };
  };
}

function RemoveButton({ item, onChanged }: { item: ComponentInfo; onChanged: () => void }) {
  const { dict } = useI18n();
  const t = dict.components;
  const { bytes } = useByteFormat();
  const errorMessage = useErrorMessage();
  const { job } = useComponentJob();
  const [state, setState] = useState<"idle" | "confirm" | "removing">("idle");
  const [error, setError] = useState<string | null>(null);
  const partial = item.status === "partial";

  const remove = async () => {
    setState("removing");
    setError(null);
    try {
      await api.components.remove(item.id);
      onChanged();
    } catch (cause) {
      setError(errorMessage(cause));
    } finally {
      setState("idle");
    }
  };

  return (
    <>
      {state === "idle" ? (
        <button type="button" disabled={isInstalling(job)} onClick={() => setState("confirm")} className={smallButtonClass}>
          <Trash className="size-4" aria-hidden="true" />
          {partial ? dict.models.discardPartial : t.remove}
        </button>
      ) : (
        <>
          <button type="button" disabled={state === "removing"} onClick={remove} className={`${smallButtonClass} border-rose-500/50 text-rose-200`}>
            <Trash className="size-4" aria-hidden="true" />
            {state === "removing"
              ? t.removing
              : format(dict.models.confirmDeleteFiles, { size: bytes(partial ? item.partial_bytes : item.installed_bytes) })}
          </button>
          <button type="button" disabled={state === "removing"} onClick={() => setState("idle")} className={smallButtonClass}>
            {dict.common.cancel}
          </button>
        </>
      )}
      {error ? (
        <p className="basis-full text-sm text-rose-300" role="alert">
          {error}
        </p>
      ) : null}
    </>
  );
}

/** Un programme d'AMINA : son rôle, sa licence, ses tailles, et son installation réelle. `onChanged` : installé ou supprimé. */
export function ComponentCard({ item, onChanged }: { item: ComponentInfo; onChanged: () => void }) {
  const { dict } = useI18n();
  const t = dict.components;
  const { bytes, duration } = useByteFormat();
  const reasonMessage = useReasonMessage();
  const errorMessage = useErrorMessage();
  const measure = useMeasure();
  const { job, start, cancel } = useComponentJob();
  const [refused, setRefused] = useState<string | null>(null);
  const [starting, setStarting] = useState(false);

  const own = job?.component_id === item.id ? job : null;
  const active = own !== null && isInstalling(own);
  const otherActive = !active && isInstalling(job);
  const installed = item.status === "installed" || item.status === "included";

  // Fin de l'installation suivie par cette carte : la page relit son état une seule fois.
  const followed = useRef(false);
  const state = own?.state;
  useEffect(() => {
    if (active) followed.current = true;
    else if (followed.current) {
      followed.current = false;
      onChanged();
    }
  }, [active, state, onChanged]);

  const install = async () => {
    setRefused(null);
    setStarting(true);
    try {
      await start(item.id);
    } catch (cause) {
      setRefused(errorMessage(cause));
    } finally {
      setStarting(false);
    }
  };

  return (
    <article className="rounded-xl border border-line bg-ink-950/60 p-4">
      <div className="flex flex-wrap items-start justify-between gap-x-4 gap-y-1">
        <div className="min-w-0">
          <h3 className="text-sm font-semibold text-white">{t.titles[item.id]}</h3>
          <p className="mt-0.5 text-sm text-zinc-400">{t.purposes[item.id]}</p>
        </div>
        {installed ? (
          <span className="inline-flex items-center gap-1.5 text-xs font-medium text-emerald-300">
            <CircleCheck className="size-4" aria-hidden="true" />
            {item.status === "included" ? t.included : dict.models.status.installed}
          </span>
        ) : null}
      </div>

      <dl className="mt-3 flex flex-col gap-1 text-xs text-zinc-500">
        <div className="flex flex-wrap items-center gap-x-1.5">
          <dt className="sr-only">{t.program}</dt>
          <dd>
            <a href={item.source_url} target="_blank" rel="noopener noreferrer" className="inline-flex items-center gap-1 text-zinc-300 hover:underline">
              {item.name}
              <ExternalLink className="size-3" aria-hidden="true" />
            </a>{" "}
            {item.version}
          </dd>
          <dt className="sr-only">{t.license}</dt>
          <dd>· {item.license}</dd>
        </div>
        {installed ? null : (
          <div>
            <dt className="sr-only">{t.sizes}</dt>
            <dd>{format(t.sizesDetail, { download: bytes(item.download_bytes), disk: bytes(item.installed_bytes), hosts: item.hosts.join(", ") })}</dd>
          </div>
        )}
      </dl>

      {active ? (
        <div className="mt-4">
          <JobProgress
            status={own.cancelling ? t.cancelling : t.states[own.state]}
            progress={measure(own)}
            elapsed={format(dict.generation.elapsed, { time: duration(own.elapsed_s) })}
            note={own.state === "downloading" ? t.noteDownload : t.noteLong}
            cancelling={own.cancelling}
            onCancel={cancel}
          />
        </div>
      ) : (
        <>
          {own?.state === "failed" && own.error && !installed ? (
            <p className="mt-3 text-sm text-rose-300" role="alert">
              {format(t.failed, { message: reasonMessage(own.error) })}
            </p>
          ) : null}
          {refused ? (
            <p className="mt-3 text-sm text-rose-300" role="alert">
              {refused}
            </p>
          ) : null}
          {!installed && item.block_reason ? (
            <p className="mt-3 text-sm text-amber-200">{reasonMessage(item.block_reason)}</p>
          ) : null}
          <div className="mt-3 flex flex-wrap items-center gap-2 empty:hidden">
            {installed ? null : (
              <button
                type="button"
                disabled={item.block_reason !== null || otherActive || starting}
                onClick={install}
                className={primaryButtonClass}
              >
                <Download className="size-4" aria-hidden="true" />
                {item.status === "partial"
                  ? format(t.resume, { size: bytes(item.download_bytes - item.partial_bytes) })
                  : format(t.install, { size: bytes(item.download_bytes) })}
              </button>
            )}
            {item.status === "installed" || item.status === "partial" ? <RemoveButton item={item} onChanged={onChanged} /> : null}
          </div>
          {otherActive && !installed ? <p className="mt-2 text-xs text-zinc-500">{t.otherRunning}</p> : null}
        </>
      )}
    </article>
  );
}
