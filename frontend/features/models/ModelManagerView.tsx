"use client";

import { useState } from "react";
import Link from "next/link";
import {
  CircleCheck,
  CircleDashed,
  CircleX,
  Download,
  ExternalLink,
  FolderCog,
  HardDrive,
  Info,
  LoaderCircle,
  Star,
  Trash,
} from "lucide-react";
import { ErrorPanel, LoadingPanel, OfflineNotice } from "@/components/OfflineNotice";
import { useLanguageName } from "@/features/audio/parts";
import { useDocumentTitle } from "@/hooks/useDocumentTitle";
import { api, ApiError } from "@/lib/api";
import { format, useI18n } from "@/lib/i18n";
import type { DownloadJob, InstallStatus, ManagedModel, ModelManagerResponse, StorageInfo } from "@/lib/types";
import { ACTIVE_STATES, useByteFormat, useModelManager, useReasonMessage } from "./useModelManager";

const STATUS_STYLE: Record<InstallStatus, string> = {
  installed: "border-emerald-400/30 bg-emerald-400/10 text-emerald-200",
  partial: "border-amber-400/30 bg-amber-400/10 text-amber-100",
  not_installed: "border-line bg-white/5 text-zinc-300",
  unavailable: "border-line bg-white/5 text-zinc-500",
};

function StorageCard({ storage }: { storage: StorageInfo }) {
  const { dict } = useI18n();
  const t = dict.models;
  const { bytes } = useByteFormat();
  return (
    <section className="rounded-2xl border border-line bg-ink-900/70 p-5">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div className="min-w-0">
          <h2 className="flex items-center gap-2 text-sm font-semibold text-white">
            <HardDrive className="size-4 text-amina-violet" aria-hidden="true" />
            {t.storageTitle}
          </h2>
          <p className="mt-2 break-all font-mono text-xs text-zinc-200 sm:text-sm">{storage.models_dir}</p>
          <p className="mt-1 text-xs text-zinc-500">
            {t.source[storage.source]} · {format(t.storageFree, { free: bytes(storage.free_bytes), reserve: bytes(storage.reserve_bytes) })}
          </p>
        </div>
        {storage.source !== "env" ? (
          <Link
            href="/settings#models-dir"
            className="inline-flex shrink-0 items-center gap-2 rounded-lg border border-line px-3 py-1.5 text-xs font-medium text-zinc-200 hover:border-amina-violet/50"
          >
            <FolderCog className="size-3.5" aria-hidden="true" />
            {t.storageChange}
          </Link>
        ) : null}
      </div>
    </section>
  );
}

function JobProgress({ job, onCancel, cancelling }: { job: DownloadJob; onCancel: () => void; cancelling: boolean }) {
  const { dict } = useI18n();
  const t = dict.models;
  const { bytes, duration } = useByteFormat();
  const percent = job.total_bytes ? Math.floor((job.done_bytes / job.total_bytes) * 100) : 0;

  return (
    <div className="mt-4 rounded-xl border border-amina-violet/30 bg-amina-violet/5 p-4" aria-live="polite">
      <div className="flex flex-wrap items-center justify-between gap-2 text-sm">
        <span className="font-medium text-white">{format(t.progressTitle, { model: job.model_name })}</span>
        <span className="tabular-nums text-zinc-300">
          {format(t.progressBytes, { done: bytes(job.done_bytes), total: bytes(job.total_bytes), percent })}
        </span>
      </div>
      <div
        className="mt-2 h-2 overflow-hidden rounded-full bg-white/10"
        role="progressbar"
        aria-valuemin={0}
        aria-valuemax={100}
        aria-valuenow={percent}
      >
        <div
          className="h-full rounded-full bg-linear-to-r from-amina-violet to-amina-blue transition-[width] duration-500"
          style={{ width: `${percent}%` }}
        />
      </div>
      <p className="mt-2 text-xs text-zinc-400">
        {job.speed_bps
          ? format(t.progressSpeed, { speed: bytes(job.speed_bps), eta: job.eta_s !== null ? duration(job.eta_s) : "—" })
          : t.progressConnecting}
      </p>
      <ul className="mt-3 flex flex-col gap-1 text-xs">
        {job.files.map((file) => (
          <li key={file.filename} className="flex flex-wrap justify-between gap-2 text-zinc-400">
            <span className={file.filename === job.current_file ? "text-zinc-100" : undefined}>{file.filename}</span>
            <span>{t.fileStates[file.state]}</span>
          </li>
        ))}
      </ul>
      <button
        type="button"
        onClick={onCancel}
        disabled={cancelling}
        className="mt-3 inline-flex items-center gap-2 rounded-lg border border-line px-3 py-1.5 text-xs font-medium text-zinc-200 hover:border-rose-400/50 hover:text-rose-100 disabled:opacity-50"
      >
        <CircleX className="size-3.5" aria-hidden="true" />
        {t.cancelDownload}
      </button>
    </div>
  );
}

function JobResult({ job }: { job: DownloadJob }) {
  const { dict } = useI18n();
  const reasonMessage = useReasonMessage();
  if (ACTIVE_STATES.has(job.state)) return null;
  const tone =
    job.state === "completed"
      ? "border-emerald-400/30 bg-emerald-400/10 text-emerald-100"
      : job.state === "failed"
        ? "border-rose-400/30 bg-rose-400/10 text-rose-100"
        : "border-amber-400/30 bg-amber-400/10 text-amber-100";
  const key = job.state as "completed" | "failed" | "cancelled";
  return (
    <div className={`mt-4 rounded-lg border px-3 py-2 text-xs ${tone}`} role="status">
      {format(dict.models.jobResult[key], { model: job.model_name })}
      {job.error ? <span className="mt-1 block">{reasonMessage(job.error)}</span> : null}
    </div>
  );
}

type CardProps = {
  model: ManagedModel;
  job: DownloadJob | null;
  busy: boolean;
  onStarted: (job: DownloadJob) => void;
  onChanged: () => void;
};

function ModelCard({ model, job, busy, onStarted, onChanged }: CardProps) {
  const { dict, locale } = useI18n();
  const t = dict.models;
  const { bytes } = useByteFormat();
  const reasonMessage = useReasonMessage();
  const [acceptLicense, setAcceptLicense] = useState(false);
  const [acceptIncompatible, setAcceptIncompatible] = useState(false);
  const [pending, setPending] = useState(false);
  const [confirmDelete, setConfirmDelete] = useState(false);
  const [message, setMessage] = useState<{ tone: "error" | "info"; text: string } | null>(null);
  // Résultat de téléchargement masqué après une suppression (il ne décrit plus l'état du disque).
  const [hiddenResult, setHiddenResult] = useState<string | null>(null);

  const ownJob = job && job.model_id === model.model_id ? job : null;
  const downloading = ownJob !== null && ACTIVE_STATES.has(ownJob.state);
  const blocked = model.block_reason !== null;
  const needsChecks =
    (model.needs_license_acceptance && !acceptLicense) || (model.needs_incompatible_confirmation && !acceptIncompatible);
  const languageName = useLanguageName();
  const FileList = model.kind === "video" ? "div" : "details";
  const onDisk = model.installed_bytes + model.files.reduce((sum, file) => sum + file.partial_bytes, 0);

  const fail = (error: unknown) => {
    const text =
      error instanceof ApiError && error.code
        ? reasonMessage({ code: error.code, params: error.params })
        : error instanceof Error
          ? error.message
          : String(error);
    setMessage({ tone: "error", text });
  };

  const start = async () => {
    setPending(true);
    setMessage(null);
    setHiddenResult(null);
    try {
      onStarted(await api.manager.download(model.model_id, { accept_license: acceptLicense, accept_incompatible: acceptIncompatible }));
    } catch (error) {
      fail(error);
    } finally {
      setPending(false);
    }
  };

  const cancel = async () => {
    setPending(true);
    try {
      onStarted(await api.manager.cancel());
    } catch (error) {
      fail(error);
    } finally {
      setPending(false);
    }
  };

  const remove = async () => {
    setPending(true);
    setMessage(null);
    try {
      const { freed_bytes } = await api.manager.deleteFiles(model.model_id);
      setMessage({ tone: "info", text: format(t.freed, { size: bytes(freed_bytes) }) });
      setConfirmDelete(false);
      if (ownJob) setHiddenResult(ownJob.started_at);
      onChanged();
    } catch (error) {
      fail(error);
    } finally {
      setPending(false);
    }
  };

  return (
    <article className="rounded-2xl border border-line bg-ink-900/70 p-5">
      <header className="flex flex-wrap items-start justify-between gap-3">
        <div className="min-w-0">
          <h3 className="flex flex-wrap items-center gap-2 text-base font-semibold text-white">
            {model.kind === "voice" && model.language
              ? format(t.voiceName, { language: languageName(model.language) })
              : model.kind === "sound"
                ? format(t.soundName, { model: model.name })
                : model.name}
            {model.recommended ? (
              <span className="inline-flex items-center gap-1 rounded-full border border-amina-violet/40 bg-amina-violet/15 px-2 py-0.5 text-[11px] font-medium text-violet-100">
                <Star className="size-3" aria-hidden="true" />
                {t.recommended}
              </span>
            ) : null}
          </h3>
          <p className="mt-1 flex flex-wrap items-center gap-x-2 gap-y-1 text-xs text-zinc-400">
            <span>{model.license}</span>
            <span aria-hidden="true">·</span>
            <span>{dict.dashboard.licenseStatus[model.license_status]}</span>
            {model.license_url ? (
              <a
                href={model.license_url}
                target="_blank"
                rel="noopener noreferrer"
                className="inline-flex items-center gap-1 text-amina-blue hover:underline"
              >
                {t.readLicense}
                <ExternalLink className="size-3" aria-hidden="true" />
              </a>
            ) : null}
          </p>
          {model.kind !== "video" && model.notes[locale] ? <p className="mt-2 text-sm text-zinc-300">{model.notes[locale]}</p> : null}
        </div>
        <div className="flex flex-wrap gap-2 text-[11px] font-medium">
          {model.tested ? null : (
            <span className="rounded-full border border-amber-400/30 bg-amber-400/10 px-2 py-0.5 text-amber-100">{t.untested}</span>
          )}
          <span className="rounded-full border border-line bg-white/5 px-2 py-0.5 text-zinc-300">
            {dict.dashboard.statuses[model.compatibility]}
          </span>
          <span className={`rounded-full border px-2 py-0.5 ${STATUS_STYLE[model.status]}`}>{t.status[model.status]}</span>
        </div>
      </header>

      {model.files.length ? (
        <FileList className="mt-4">
          {model.kind === "video" ? (
            <h4 className="text-xs font-semibold uppercase tracking-wide text-zinc-500">{t.filesTitle}</h4>
          ) : (
            <summary className="cursor-pointer text-xs text-zinc-400">{format(t.showFiles, { count: model.files.length })}</summary>
          )}
          <ul className="mt-2 flex flex-col gap-1.5">
            {model.files.map((file) => (
              <li key={file.filename} className="flex flex-wrap items-center justify-between gap-2 rounded-lg bg-white/5 px-3 py-2 text-xs">
                <span className="flex min-w-0 items-center gap-2">
                  {file.installed ? (
                    <CircleCheck className="size-3.5 shrink-0 text-emerald-300" aria-hidden="true" />
                  ) : (
                    <CircleDashed className="size-3.5 shrink-0 text-zinc-500" aria-hidden="true" />
                  )}
                  <span className="text-zinc-400">{t.roles[file.role]}</span>
                  <span className="break-all font-mono text-zinc-200">{file.filename}</span>
                </span>
                <span className="tabular-nums text-zinc-400">
                  {bytes(file.size_bytes)}
                  {!file.installed && file.partial_bytes ? ` · ${format(t.received, { size: bytes(file.partial_bytes) })}` : ""}
                </span>
              </li>
            ))}
          </ul>
          <p className="mt-2 text-xs text-zinc-500">
            {format(t.total, { size: bytes(model.total_bytes) })}
            {model.status !== "installed" ? ` · ${format(t.remaining, { size: bytes(model.missing_bytes) })}` : ""}
          </p>
        </FileList>
      ) : null}

      {downloading && ownJob ? <JobProgress job={ownJob} onCancel={cancel} cancelling={pending} /> : null}
      {ownJob && !downloading && ownJob.started_at !== hiddenResult ? <JobResult job={ownJob} /> : null}

      {!downloading ? (
        <div className="mt-4 flex flex-col gap-3">
          {blocked && model.block_reason ? (
            <p className="flex items-start gap-2 rounded-lg border border-amber-400/30 bg-amber-400/10 px-3 py-2 text-xs text-amber-100">
              <Info className="mt-0.5 size-3.5 shrink-0" aria-hidden="true" />
              {reasonMessage(model.block_reason)}
            </p>
          ) : null}

          {!blocked && model.status !== "installed" ? (
            <>
              {model.needs_license_acceptance ? (
                <label className="flex items-start gap-2 text-xs text-zinc-300">
                  <input
                    type="checkbox"
                    checked={acceptLicense}
                    onChange={(event) => setAcceptLicense(event.target.checked)}
                    className="mt-0.5 accent-amina-violet"
                  />
                  {format(t.acceptLicense, { license: model.license })}
                </label>
              ) : null}
              {model.needs_incompatible_confirmation ? (
                <label className="flex items-start gap-2 text-xs text-amber-100">
                  <input
                    type="checkbox"
                    checked={acceptIncompatible}
                    onChange={(event) => setAcceptIncompatible(event.target.checked)}
                    className="mt-0.5 accent-amina-violet"
                  />
                  {t.confirmIncompatible}
                </label>
              ) : null}
            </>
          ) : null}

          <div className="flex flex-wrap items-center gap-2">
            {model.status !== "installed" && model.status !== "unavailable" ? (
              <button
                type="button"
                onClick={start}
                disabled={blocked || needsChecks || busy || pending}
                className="inline-flex items-center gap-2 rounded-lg bg-linear-to-r from-amina-violet to-amina-indigo px-4 py-2 text-sm font-semibold text-white transition-opacity hover:opacity-90 disabled:cursor-not-allowed disabled:opacity-40"
              >
                {pending ? <LoaderCircle className="size-4 animate-spin" aria-hidden="true" /> : <Download className="size-4" aria-hidden="true" />}
                {format(model.status === "partial" ? t.resume : t.download, { size: bytes(model.missing_bytes) })}
              </button>
            ) : null}

            {onDisk > 0 ? (
              confirmDelete ? (
                <>
                  <button
                    type="button"
                    onClick={remove}
                    disabled={busy || pending}
                    className="inline-flex items-center gap-2 rounded-lg border border-rose-400/50 bg-rose-500/15 px-3 py-2 text-xs font-semibold text-rose-100 disabled:opacity-40"
                  >
                    <Trash className="size-3.5" aria-hidden="true" />
                    {format(t.confirmDeleteFiles, { size: bytes(onDisk) })}
                  </button>
                  <button type="button" onClick={() => setConfirmDelete(false)} className="px-2 py-2 text-xs text-zinc-400 hover:text-white">
                    {dict.common.cancel}
                  </button>
                </>
              ) : (
                <button
                  type="button"
                  onClick={() => setConfirmDelete(true)}
                  disabled={busy}
                  className="inline-flex items-center gap-2 px-2 py-2 text-xs text-zinc-400 hover:text-rose-200 disabled:opacity-40"
                >
                  <Trash className="size-3.5" aria-hidden="true" />
                  {model.status === "installed" ? t.deleteFiles : t.discardPartial}
                </button>
              )
            ) : null}
          </div>

          {busy && !blocked && model.status !== "installed" && model.status !== "unavailable" ? (
            <p className="text-xs text-zinc-500">{t.errors.BUSY}</p>
          ) : null}
        </div>
      ) : null}

      {message ? (
        <p className={`mt-3 text-xs ${message.tone === "error" ? "text-rose-200" : "text-emerald-200"}`} role="status">
          {message.text}
        </p>
      ) : null}
    </article>
  );
}

export function ModelManagerView() {
  const { dict } = useI18n();
  const t = dict.models;
  useDocumentTitle(t.title);
  const { state, reload, applyJob } = useModelManager();
  const sections = (data: ModelManagerResponse): { title: string; hint?: string; models: ManagedModel[] }[] => [
    { title: t.videoTitle, models: data.items },
    { title: t.audioTitle, hint: t.audioHint, models: data.audio },
  ];

  return (
    <div className="mx-auto flex max-w-4xl flex-col gap-6">
      <header className="amina-fade-up">
        <h1 className="text-2xl font-semibold text-white sm:text-3xl">{t.title}</h1>
        <p className="mt-1 text-sm text-zinc-400">{t.subtitle}</p>
        <p className="mt-3 flex items-start gap-2 rounded-lg border border-sky-400/20 bg-sky-400/5 px-3 py-2 text-xs text-sky-100">
          <Info className="mt-0.5 size-3.5 shrink-0" aria-hidden="true" />
          {t.privacy}
        </p>
      </header>

      {state.status === "loading" ? <LoadingPanel label={dict.common.loading} /> : null}
      {state.status === "offline" ? <OfflineNotice onRetry={reload} /> : null}
      {state.status === "error" ? <ErrorPanel message={state.message} /> : null}

      {state.status === "ready" ? (
        <>
          <StorageCard storage={state.data.storage} />
          {sections(state.data).map(({ title, hint, models }) => (
            <section key={title} className="flex flex-col gap-4">
              <header>
                <h2 className="text-lg font-semibold text-white">{title}</h2>
                {hint ? <p className="mt-1 text-sm text-zinc-400">{hint}</p> : null}
              </header>
              {models.map((model) => (
                <ModelCard
                  key={model.model_id}
                  model={model}
                  job={state.data.job}
                  busy={state.data.job !== null && ACTIVE_STATES.has(state.data.job.state)}
                  onStarted={applyJob}
                  onChanged={reload}
                />
              ))}
            </section>
          ))}
        </>
      ) : null}
    </div>
  );
}
