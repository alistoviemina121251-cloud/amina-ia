"use client";

import { useEffect, useState } from "react";
import Link from "next/link";
import { Box, Clapperboard, Copy, FolderOpen, Plus, Trash, Type, type LucideIcon } from "lucide-react";
import { ErrorPanel, LoadingPanel, OfflineNotice } from "@/components/OfflineNotice";
import { isActive, useGeneration } from "@/features/generation/GenerationContext";
import { VideoResult } from "@/features/generation/VideoResult";
import { isExporting, useMontageJob } from "@/features/montage/MontageJobContext";
import { isRendering, useRender } from "@/features/three-d/RenderContext";
import { useDocumentTitle } from "@/hooks/useDocumentTitle";
import { api, ApiError } from "@/lib/api";
import { format, useI18n } from "@/lib/i18n";
import { STUDIO_ROUTE } from "@/lib/navigation";
import type { ModelSpec, Project, Universe, Video } from "@/lib/types";

const UNIVERSE_ICON: Record<Universe, LucideIcon> = { realistic: Clapperboard, animation3d: Box, free: Type };

type State =
  | { status: "loading" }
  | { status: "offline" }
  | { status: "error"; message: string }
  | { status: "ready"; projects: Project[]; models: ModelSpec[]; videos: Video[] };

function ProjectCard({
  project,
  modelName,
  videoCount,
  onDuplicate,
  onDelete,
}: {
  project: Project;
  modelName: string;
  videoCount: number;
  onDuplicate: () => Promise<void>;
  onDelete: () => Promise<void>;
}) {
  const { dict, formatDate, formatNumber } = useI18n();
  const t = dict.projects;
  const [confirming, setConfirming] = useState(false);
  const [busy, setBusy] = useState(false);
  const Icon = UNIVERSE_ICON[project.universe];
  const { request } = project;

  const run = async (action: () => Promise<void>) => {
    setBusy(true);
    try {
      await action();
    } finally {
      setBusy(false);
      setConfirming(false);
    }
  };

  return (
    <li className="flex flex-col gap-3 rounded-2xl border border-line bg-ink-900/70 p-5">
      <div className="flex items-start justify-between gap-3">
        <div className="min-w-0">
          <h2 className="truncate font-semibold text-white" title={project.name}>
            {project.name}
          </h2>
          <p className="mt-0.5 text-xs text-zinc-500">{format(t.updatedAt, { date: formatDate(project.updated_at) })}</p>
        </div>
        <span className="inline-flex shrink-0 items-center gap-1 rounded-full border border-line px-2 py-0.5 text-[11px] text-zinc-300">
          <Icon className="size-3" aria-hidden="true" />
          {t.universeLabels[project.universe]}
        </span>
      </div>
      <p className="line-clamp-3 text-sm text-zinc-300">{request.prompt.trim() || t.noPrompt}</p>
      <div className="flex flex-wrap gap-2 text-xs">
        <span className="rounded-md bg-white/5 px-2 py-0.5 text-zinc-300">{modelName}</span>
        <span className="rounded-md bg-white/5 px-2 py-0.5 text-zinc-400">
          {request.aspect_ratio} · {request.resolution} · {format(dict.common.seconds, { value: formatNumber(request.duration_s) })}
        </span>
        <span className="rounded-md bg-white/5 px-2 py-0.5 text-zinc-500">
          {videoCount > 0 ? format(t.videoCount, { count: videoCount }) : t.status}
        </span>
      </div>
      <div className="mt-auto flex flex-wrap items-center gap-2 pt-1">
        <Link
          href={`${STUDIO_ROUTE[project.universe]}?project=${encodeURIComponent(project.id)}`}
          className="inline-flex items-center gap-1.5 rounded-lg bg-amina-violet/20 px-3 py-1.5 text-sm font-medium text-white ring-1 ring-amina-violet/40 hover:bg-amina-violet/30"
        >
          <FolderOpen className="size-4" aria-hidden="true" />
          {dict.common.open}
        </Link>
        <button
          type="button"
          disabled={busy}
          onClick={() => run(onDuplicate)}
          className="inline-flex items-center gap-1.5 rounded-lg border border-line px-3 py-1.5 text-sm text-zinc-300 hover:text-white disabled:opacity-50"
        >
          <Copy className="size-4" aria-hidden="true" />
          {dict.common.duplicate}
        </button>
        {confirming ? (
          <>
            <button
              type="button"
              disabled={busy}
              onClick={() => run(onDelete)}
              className="inline-flex items-center gap-1.5 rounded-lg bg-rose-500/20 px-3 py-1.5 text-sm font-medium text-rose-100 ring-1 ring-rose-500/40 hover:bg-rose-500/30 disabled:opacity-50"
            >
              <Trash className="size-4" aria-hidden="true" />
              {dict.common.confirmDelete}
            </button>
            <button type="button" onClick={() => setConfirming(false)} className="px-2 py-1.5 text-sm text-zinc-400 hover:text-white">
              {dict.common.cancel}
            </button>
          </>
        ) : (
          <button
            type="button"
            onClick={() => setConfirming(true)}
            className="inline-flex items-center gap-1.5 rounded-lg px-3 py-1.5 text-sm text-zinc-400 hover:text-rose-200"
          >
            <Trash className="size-4" aria-hidden="true" />
            {dict.common.delete}
          </button>
        )}
      </div>
    </li>
  );
}

export function ProjectsView() {
  const { dict } = useI18n();
  const t = dict.projects;
  useDocumentTitle(t.title);
  const [state, setState] = useState<State>({ status: "loading" });
  const [attempt, setAttempt] = useState(0);
  const [actionError, setActionError] = useState<string | null>(null);

  // Une génération, un rendu 3D ou un export qui se termine pendant que la page est ouverte : relire la liste.
  const { job } = useGeneration();
  const render = useRender().job;
  const montage = useMontageJob().job;
  const finishedId = `${job && !isActive(job) ? job.id : ""}:${render && !isRendering(render) ? render.id : ""}:${montage && !isExporting(montage) ? montage.id : ""}`;

  useEffect(() => {
    let cancelled = false;
    Promise.all([api.projects.list(), api.models(), api.videos.list()])
      .then(([projects, models, videos]) => !cancelled && setState({ status: "ready", projects, models, videos }))
      .catch((error: unknown) => {
        if (cancelled) return;
        if (error instanceof ApiError && error.kind === "offline") setState({ status: "offline" });
        else setState({ status: "error", message: error instanceof Error ? error.message : String(error) });
      });
    return () => {
      cancelled = true;
    };
  }, [attempt, finishedId]);

  const reload = () => setAttempt((value) => value + 1);

  const duplicate = async (project: Project) => {
    setActionError(null);
    try {
      await api.projects.create({
        name: `${project.name} ${dict.common.copySuffix}`.slice(0, 120),
        universe: project.universe,
        request: project.request,
      });
      reload();
    } catch (error) {
      setActionError(format(dict.studio.saveError, { message: error instanceof Error ? error.message : String(error) }));
    }
  };

  const remove = async (project: Project) => {
    setActionError(null);
    try {
      await api.projects.remove(project.id);
      setState((previous) =>
        previous.status === "ready" ? { ...previous, projects: previous.projects.filter((item) => item.id !== project.id) } : previous,
      );
    } catch (error) {
      setActionError(format(t.deleteError, { message: error instanceof Error ? error.message : String(error) }));
    }
  };

  return (
    <div className="mx-auto flex max-w-6xl flex-col gap-6">
      <header className="amina-fade-up flex flex-wrap items-end justify-between gap-4">
        <div>
          <h1 className="text-2xl font-semibold text-white sm:text-3xl">{t.title}</h1>
          <p className="mt-1 text-sm text-zinc-400">{t.subtitle}</p>
        </div>
        <div className="flex flex-wrap gap-2">
          {(Object.keys(STUDIO_ROUTE) as Universe[]).map((universe) => (
            <Link
              key={universe}
              href={STUDIO_ROUTE[universe]}
              className="inline-flex items-center gap-1.5 rounded-lg border border-line bg-ink-900 px-3 py-2 text-sm text-zinc-200 hover:border-amina-violet/50 hover:text-white"
            >
              <Plus className="size-4" aria-hidden="true" />
              {t.universeLabels[universe]}
            </Link>
          ))}
        </div>
      </header>

      {actionError ? <ErrorPanel message={actionError} /> : null}
      {state.status === "loading" ? <LoadingPanel label={dict.common.loading} /> : null}
      {state.status === "offline" ? <OfflineNotice onRetry={reload} /> : null}
      {state.status === "error" ? <ErrorPanel message={state.message} /> : null}

      {state.status === "ready" ? (
        state.projects.length === 0 ? (
          <div className="rounded-2xl border border-dashed border-white/15 bg-ink-900/40 p-10 text-center text-sm text-zinc-400">{t.empty}</div>
        ) : (
          <>
            <p className="text-xs text-zinc-500">{format(t.count, { count: state.projects.length })}</p>
            <ul className="grid grid-cols-1 gap-4 md:grid-cols-2 xl:grid-cols-3">
              {state.projects.map((project) => (
                <ProjectCard
                  key={project.id}
                  project={project}
                  modelName={state.models.find((model) => model.id === project.request.model_id)?.name ?? project.request.model_id}
                  videoCount={state.videos.filter((video) => video.project_id === project.id).length}
                  onDuplicate={() => duplicate(project)}
                  onDelete={() => remove(project)}
                />
              ))}
            </ul>
          </>
        )
      ) : null}

      {state.status === "ready" && state.videos.length > 0 ? (
        <section className="flex flex-col gap-4">
          <h2 className="text-lg font-semibold text-white">{t.videosTitle}</h2>
          <ul className="grid grid-cols-1 gap-4 md:grid-cols-2 xl:grid-cols-3">
            {state.videos.map((video) => (
              <li key={video.id} className="rounded-2xl border border-line bg-ink-900/70 p-4">
                <VideoResult video={video} onDeleted={reload} showPrompt />
              </li>
            ))}
          </ul>
        </section>
      ) : null}
    </div>
  );
}
