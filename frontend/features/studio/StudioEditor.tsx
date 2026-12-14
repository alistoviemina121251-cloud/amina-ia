"use client";

import { useCallback, useState } from "react";
import Link from "next/link";
import { Box, Clapperboard, Info, Lock, Save, Sparkles, Type, WandSparkles, type LucideIcon } from "lucide-react";
import { Chip, fieldClass, Label } from "@/components/form";
import { MissingComponent } from "@/features/components/ComponentList";
import { isActive, useGeneration } from "@/features/generation/GenerationContext";
import { PreviewPanel } from "@/features/generation/PreviewPanel";
import { useErrorMessage } from "@/features/models/useModelManager";
import { isRendering, useRender } from "@/features/three-d/RenderContext";
import { PreflightPanel } from "@/features/studio/PreflightPanel";
import { DURATION_STEP, durationBounds, normalizeRequest, stylesFor } from "@/features/studio/studioState";
import type { StudioData } from "@/features/studio/useStudioData";
import { usePreflight } from "@/features/studio/usePreflight";
import { api } from "@/lib/api";
import { format, useI18n } from "@/lib/i18n";
import type { AspectRatio, GenerationRequest, Universe } from "@/lib/types";

const UNIVERSE_ICON: Record<Universe, LucideIcon> = { realistic: Clapperboard, animation3d: Box, free: Type };
const ASPECT_BOX: Record<AspectRatio, string> = { "16:9": "h-4 w-7", "9:16": "h-7 w-4", "1:1": "h-5 w-5" };

function parseOptionalNumber(value: string): number | null {
  if (value.trim() === "") return null;
  const parsed = Number(value);
  return Number.isFinite(parsed) ? parsed : null;
}

type EditorProps = { universe: Universe; data: StudioData; initialRequest: GenerationRequest };

export function StudioEditor({ universe, data, initialRequest }: EditorProps) {
  const { dict, formatNumber, locale } = useI18n();
  const t = dict.studio;
  const meta = t.universes[universe];
  const { options, compatibility } = data;

  const [request, setRequest] = useState<GenerationRequest>(initialRequest);
  const [projectId, setProjectId] = useState<string | null>(data.project?.id ?? null);
  const [name, setName] = useState(data.project?.name ?? meta.defaultName);
  const [save, setSave] = useState<{ state: "idle" | "saving" | "saved" | "error"; message?: string; at?: Date }>({ state: "idle" });
  const [recheck, setRecheck] = useState(0);
  const preflight = usePreflight(request, recheck);
  const onEngineInstalled = useCallback(() => setRecheck((value) => value + 1), []);
  const engineMissing = preflight.data?.checks.some((check) => check.code === "ENGINE_NOT_INSTALLED") ?? false;
  const { job, start } = useGeneration();
  const errorMessage = useErrorMessage();
  const rendering = isRendering(useRender().job);
  const [launch, setLaunch] = useState<{ state: "idle" | "starting" | "error"; message?: string }>({ state: "idle" });
  const generating = isActive(job) || rendering;
  const canGenerate = Boolean(preflight.data?.can_generate) && !preflight.pending && !generating && launch.state !== "starting";

  const update = (patch: Partial<GenerationRequest>) => {
    setRequest((previous) => normalizeRequest({ ...previous, ...patch }, options));
    if (save.state === "saved" || save.state === "error") setSave({ state: "idle" });
  };

  const model = options.models.find((item) => item.id === request.model_id)!;
  const bounds = durationBounds(model);
  const resolutions = model.resolutions[request.aspect_ratio];
  const styles = stylesFor(options, universe);
  const Icon = UNIVERSE_ICON[universe];

  /** Enregistre le projet et renvoie son identifiant, ou null en cas d'échec (message affiché). */
  async function handleSave(): Promise<string | null> {
    setSave({ state: "saving" });
    const body = { name: name.trim() || meta.defaultName, universe, request };
    try {
      const project = projectId ? await api.projects.update(projectId, body) : await api.projects.create(body);
      if (!projectId) {
        setProjectId(project.id);
        window.history.replaceState(null, "", `?project=${encodeURIComponent(project.id)}`);
      }
      setName(project.name);
      setSave({ state: "saved", at: new Date() });
      return project.id;
    } catch (error) {
      setSave({ state: "error", message: error instanceof Error ? error.message : String(error) });
      return null;
    }
  }

  /** Le projet est enregistré d'abord : la vidéo y reste rattachée, avec ses réglages exacts. */
  async function handleGenerate() {
    setLaunch({ state: "starting" });
    const id = await handleSave();
    if (id === null) {
      setLaunch({ state: "idle" });
      return;
    }
    try {
      await start(request, id);
      setLaunch({ state: "idle" });
    } catch (error) {
      setLaunch({ state: "error", message: errorMessage(error) });
    }
  }

  const timeFormatter = new Intl.DateTimeFormat(locale === "fr" ? "fr-FR" : "en-US", { timeStyle: "short" });

  return (
    <div className="mx-auto flex max-w-7xl flex-col gap-6">
      <header className="amina-fade-up flex flex-wrap items-start justify-between gap-4">
        <div className="flex items-start gap-4">
          <span className="grid size-11 shrink-0 place-items-center rounded-xl bg-linear-to-br from-amina-violet/40 to-amina-blue/30 ring-1 ring-white/10">
            <Icon className="size-5 text-white" aria-hidden="true" />
          </span>
          <div>
            <h1 className="text-2xl font-semibold text-white sm:text-3xl">{meta.title}</h1>
            <p className="mt-1 max-w-2xl text-sm text-zinc-400">{meta.subtitle}</p>
          </div>
        </div>
      </header>

      {universe === "animation3d" ? (
        <p className="flex items-start gap-2 rounded-xl border border-sky-400/20 bg-sky-400/5 px-4 py-3 text-sm text-sky-100">
          <Info className="mt-0.5 size-4 shrink-0" aria-hidden="true" />
          <span>
            {t.notice3d}{" "}
            <Link href="/scenes" className="font-medium text-white underline underline-offset-2">
              {dict.threeD.scenes.title}
            </Link>
            .
          </span>
        </p>
      ) : null}
      {data.projectMissing ? (
        <p className="rounded-xl border border-amber-400/30 bg-amber-400/10 px-4 py-3 text-sm text-amber-100" role="status">
          {t.projectNotFound}
        </p>
      ) : null}

      <div className="grid grid-cols-1 gap-6 xl:grid-cols-[minmax(0,1.15fr)_minmax(0,1fr)]">
        {/* ---------- Formulaire ---------- */}
        <div className="flex flex-col gap-5 rounded-2xl border border-line bg-ink-900/70 p-5">
          <div>
            <Label htmlFor="project-name">{t.projectName}</Label>
            <input
              id="project-name"
              value={name}
              maxLength={120}
              onChange={(event) => {
                setName(event.target.value);
                if (save.state === "saved") setSave({ state: "idle" });
              }}
              className={fieldClass}
            />
            <p className="mt-1 text-xs text-zinc-500">{projectId ? t.savedProject : t.unsavedProject}</p>
          </div>

          <div>
            <div className="flex items-end justify-between gap-2">
              <Label htmlFor="prompt">{t.prompt}</Label>
              <button
                type="button"
                onClick={() => update({ prompt: meta.example })}
                className="mb-2 inline-flex items-center gap-1 text-xs text-amina-blue hover:underline"
              >
                <WandSparkles className="size-3" aria-hidden="true" />
                {t.insertExample}
              </button>
            </div>
            <textarea
              id="prompt"
              rows={5}
              value={request.prompt}
              maxLength={options.prompt_max_length}
              placeholder={t.promptPlaceholder}
              onChange={(event) => update({ prompt: event.target.value })}
              className={`${fieldClass} resize-y leading-relaxed`}
            />
            <div className="mt-1 flex justify-between gap-3 text-xs text-zinc-500">
              <span>{t.promptTip}</span>
              <span className="shrink-0 tabular-nums">
                {format(t.characters, { count: request.prompt.length, max: options.prompt_max_length })}
              </span>
            </div>
          </div>

          <div>
            <Label htmlFor="engine">{t.engine}</Label>
            <select
              id="engine"
              value={request.model_id}
              onChange={(event) => update({ model_id: event.target.value })}
              className={fieldClass}
            >
              {compatibility.items.map((item) => (
                <option key={item.model.id} value={item.model.id}>
                  {item.model.name} — {dict.dashboard.statuses[item.status]}
                  {item.recommended ? ` · ${t.recommendedTag}` : ""}
                </option>
              ))}
            </select>
          </div>

          <div>
            <Label>{t.style}</Label>
            <div className="flex flex-wrap gap-2">
              {universe === "free" ? (
                <Chip active={request.style === null} onClick={() => update({ style: null })}>
                  {t.noStyle}
                </Chip>
              ) : null}
              {styles.map((style) => (
                <Chip key={style} active={request.style === style} onClick={() => update({ style })}>
                  {t.styles[style as keyof typeof t.styles] ?? style}
                </Chip>
              ))}
            </div>
          </div>

          <div>
            <Label>{t.camera}</Label>
            <div className="flex flex-wrap gap-2">
              {options.camera_moves.map((camera) => (
                <Chip key={camera} active={request.camera === camera} onClick={() => update({ camera })}>
                  {t.cameras[camera as keyof typeof t.cameras] ?? camera}
                </Chip>
              ))}
            </div>
          </div>

          <div className="grid grid-cols-1 gap-5 sm:grid-cols-2">
            <div>
              <Label htmlFor="duration">
                {t.duration} · {format(dict.common.seconds, { value: formatNumber(request.duration_s) })}
              </Label>
              <input
                id="duration"
                type="range"
                min={bounds.min}
                max={bounds.max}
                step={DURATION_STEP}
                value={request.duration_s}
                onChange={(event) => update({ duration_s: Number(event.target.value) })}
                className="w-full accent-amina-violet"
              />
              <p className="mt-1 text-xs text-zinc-500">
                {format(t.durationRange, { min: formatNumber(bounds.min), max: formatNumber(bounds.max) })}
              </p>
            </div>

            <div>
              <Label htmlFor="resolution">{t.resolution}</Label>
              <select
                id="resolution"
                value={request.resolution}
                onChange={(event) => update({ resolution: event.target.value as GenerationRequest["resolution"] })}
                className={fieldClass}
              >
                {resolutions.map((size) => (
                  <option key={size.preset} value={size.preset}>
                    {size.preset} · {size.width}×{size.height}
                  </option>
                ))}
              </select>
            </div>
          </div>

          <div>
            <Label>{t.format}</Label>
            <div className="grid grid-cols-3 gap-2">
              {options.aspect_ratios.map((aspect) => (
                <button
                  key={aspect}
                  type="button"
                  aria-pressed={request.aspect_ratio === aspect}
                  onClick={() => update({ aspect_ratio: aspect })}
                  className={`flex flex-col items-center gap-2 rounded-xl border px-3 py-3 text-xs transition-colors ${
                    request.aspect_ratio === aspect
                      ? "border-amina-violet/60 bg-amina-violet/15 text-white"
                      : "border-line bg-ink-950 text-zinc-400 hover:text-white"
                  }`}
                >
                  <span className={`rounded-sm border-2 border-current ${ASPECT_BOX[aspect]}`} aria-hidden="true" />
                  <span className="font-semibold">{aspect}</span>
                  <span>{t.formats[aspect]}</span>
                </button>
              ))}
            </div>
          </div>

          <details className="rounded-xl border border-line bg-ink-950/50">
            <summary className="cursor-pointer select-none px-4 py-3 text-sm font-medium text-zinc-200">{t.advanced}</summary>
            <div className="grid grid-cols-1 gap-4 border-t border-line p-4 sm:grid-cols-3">
              <div>
                <Label htmlFor="steps">{t.steps}</Label>
                <input
                  id="steps"
                  type="number"
                  min={1}
                  max={100}
                  value={request.steps ?? ""}
                  placeholder={String(model.default_steps)}
                  onChange={(event) => update({ steps: parseOptionalNumber(event.target.value) })}
                  className={fieldClass}
                />
                <p className="mt-1 text-xs text-zinc-500">{format(t.modelDefault, { value: model.default_steps })}</p>
              </div>
              <div>
                <Label htmlFor="guidance">{t.guidance}</Label>
                <input
                  id="guidance"
                  type="number"
                  min={0}
                  max={20}
                  step={0.5}
                  value={request.guidance ?? ""}
                  placeholder={String(model.default_guidance)}
                  onChange={(event) => update({ guidance: parseOptionalNumber(event.target.value) })}
                  className={fieldClass}
                />
                <p className="mt-1 text-xs text-zinc-500">
                  {format(t.modelDefault, { value: formatNumber(model.default_guidance) })}
                </p>
              </div>
              <div>
                <Label htmlFor="seed">{t.seed}</Label>
                <input
                  id="seed"
                  type="number"
                  min={0}
                  value={request.seed ?? ""}
                  disabled={request.seed === null}
                  onChange={(event) => update({ seed: parseOptionalNumber(event.target.value) })}
                  className={`${fieldClass} disabled:opacity-50`}
                />
                <label className="mt-2 flex items-center gap-2 text-xs text-zinc-300">
                  <input
                    type="checkbox"
                    checked={request.seed === null}
                    onChange={(event) =>
                      update({ seed: event.target.checked ? null : Math.floor(Math.random() * 2 ** 32) })
                    }
                    className="accent-amina-violet"
                  />
                  {t.randomSeed}
                </label>
              </div>
              <div className="sm:col-span-3">
                <Label htmlFor="negative">{t.negativePrompt}</Label>
                <textarea
                  id="negative"
                  rows={2}
                  value={request.negative_prompt}
                  maxLength={options.negative_prompt_max_length}
                  placeholder={model.default_negative_prompt}
                  onChange={(event) => update({ negative_prompt: event.target.value })}
                  className={`${fieldClass} resize-y`}
                />
              </div>
            </div>
          </details>
        </div>

        {/* ---------- Aperçu, vérification, actions ---------- */}
        <div className="flex flex-col gap-5">
          <PreviewPanel aspectRatio={request.aspect_ratio} projectId={projectId} />

          {engineMissing ? (
            <MissingComponent id="engine" title={t.missingEngine.title} help={t.missingEngine.help} onInstalled={onEngineInstalled} />
          ) : null}
          <PreflightPanel data={preflight.data} pending={preflight.pending} error={preflight.error} />

          <section className="flex flex-col gap-3 rounded-2xl border border-line bg-ink-900/70 p-5">
            <div className="flex flex-wrap items-center gap-3">
              <button
                type="button"
                onClick={() => void handleSave()}
                disabled={save.state === "saving"}
                className="inline-flex items-center gap-2 rounded-lg border border-line bg-white/10 px-4 py-2 text-sm font-semibold text-white transition-colors hover:bg-white/15 disabled:opacity-60"
              >
                <Save className="size-4" aria-hidden="true" />
                {save.state === "saving" ? dict.common.saving : dict.common.save}
              </button>
              <button
                type="button"
                onClick={handleGenerate}
                disabled={!canGenerate}
                aria-describedby="generate-help"
                className="inline-flex items-center gap-2 rounded-lg bg-linear-to-r from-amina-violet via-amina-indigo to-amina-blue px-4 py-2 text-sm font-semibold text-white shadow-lg shadow-amina-violet/20 transition-opacity hover:opacity-90 disabled:cursor-not-allowed disabled:opacity-50 disabled:shadow-none"
              >
                {canGenerate ? <Sparkles className="size-4" aria-hidden="true" /> : <Lock className="size-4" aria-hidden="true" />}
                {t.generate}
              </button>
              <span className="text-xs" role="status">
                {save.state === "saved" && save.at ? (
                  <span className="text-emerald-300">{format(dict.common.savedAt, { time: timeFormatter.format(save.at) })}</span>
                ) : save.state === "error" ? (
                  <span className="text-rose-300">{format(t.saveError, { message: save.message ?? "" })}</span>
                ) : null}
              </span>
            </div>
            <p id="generate-help" className="text-xs text-zinc-500">
              {rendering ? dict.threeD.errors.RENDER_RUNNING : generating ? t.generateRunning : preflight.data?.can_generate ? t.generateHelp : t.generateBlocked}
            </p>
            {launch.state === "error" ? (
              <p className="text-sm text-rose-300" role="alert">
                {launch.message}
              </p>
            ) : null}
          </section>
        </div>
      </div>
    </div>
  );
}
