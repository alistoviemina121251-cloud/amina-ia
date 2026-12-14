"use client";

import { useEffect, useMemo, useRef, useState } from "react";
import { Film, LoaderCircle, Lock, Redo2, Save, Undo2 } from "lucide-react";
import { CheckList } from "@/components/CheckList";
import { fieldClass, Label, primaryButtonClass, secondaryButtonClass, smallButtonClass } from "@/components/form";
import { StudioHeader } from "@/components/library";
import { isWorking, useAudioJob } from "@/features/audio/AudioJobContext";
import { Failure, useClock } from "@/features/audio/parts";
import { isActive, useGeneration } from "@/features/generation/GenerationContext";
import { useErrorMessage } from "@/features/models/useModelManager";
import { ClipsTab } from "@/features/montage/ClipsTab";
import { FormatTab } from "@/features/montage/FormatTab";
import { isExporting, useMontageJob } from "@/features/montage/MontageJobContext";
import type { MontageLibrary } from "@/features/montage/MontagesView";
import { splitAt, toSpec, useDraft, type ClipDraft, type MontageDraft } from "@/features/montage/montageState";
import { MontagePlayer, type PlayerModel } from "@/features/montage/player";
import { ResultPanel } from "@/features/montage/ResultPanel";
import { SoundsTab } from "@/features/montage/SoundsTab";
import { SubtitlesTab } from "@/features/montage/SubtitlesTab";
import { Timeline, Transport, usePlayerState } from "@/features/montage/TimelinePanel";
import { place, totalFrames, visibleCues, type PlacedClip } from "@/features/montage/timeline";
import { isRendering, useRender } from "@/features/three-d/RenderContext";
import { usePlan } from "@/hooks/usePlan";
import { useUnsavedWarning } from "@/hooks/useUnsavedWarning";
import { api } from "@/lib/api";
import { format, useI18n } from "@/lib/i18n";
import type { AspectRatio, AudioClip, Montage, MontageSpec } from "@/lib/types";

const TABS = ["clips", "sounds", "subtitles", "format"] as const;
type Tab = (typeof TABS)[number];
const TAB_OF = { clip: "clips", sound: "sounds", cue: "subtitles" } as const;
const PREVIEW_WIDTH: Record<AspectRatio, string | undefined> = { "16:9": undefined, "9:16": "18rem", "1:1": "28rem" };
/** Éléments où le clavier sert à écrire ou à régler : les raccourcis n'y sont pas actifs. */
const TYPING = "input, textarea, select, button, a, video, summary";

function playerModel(draft: MontageDraft, placed: PlacedClip<ClipDraft>[], sounds: ReadonlyMap<string, AudioClip>, width: number, height: number): PlayerModel {
  return {
    width,
    height,
    fps: draft.fps,
    duration: totalFrames(placed) / draft.fps,
    clips: placed.map((item) => ({ ...item, key: item.clip.key, url: api.videos.fileUrl(item.video.id) })),
    sounds: draft.tracks.flatMap((track) => {
      const sound = sounds.get(track.audio_id);
      if (!sound) return [];
      return [
        {
          key: track.key,
          url: api.audio.clips.fileUrl(sound.id),
          duration: sound.duration_s,
          start: track.start_s,
          volume: track.volume,
          loop: track.loop,
          fadeIn: track.fade_in_s,
          fadeOut: track.fade_out_s,
        },
      ];
    }),
    subtitles: draft.subtitles,
    cues: visibleCues(draft.subtitles.cues),
    opening: draft.opening_s,
    closing: draft.closing_s,
  };
}

function Preview({ player, aspect, width, height, empty }: { player: MontagePlayer; aspect: AspectRatio; width: number; height: number; empty: boolean }) {
  const { dict } = useI18n();
  const t = dict.montage.preview;
  const { waiting, failed } = usePlayerState(player);
  const canvas = useRef<HTMLCanvasElement>(null);
  useEffect(() => player.attach(canvas.current), [player]);
  return (
    <>
      <div className="relative mx-auto w-full overflow-hidden rounded-xl bg-black ring-1 ring-white/10" style={{ aspectRatio: `${width} / ${height}`, maxWidth: PREVIEW_WIDTH[aspect] }}>
        <canvas ref={canvas} onClick={player.toggle} role="img" aria-label={t.label} className="absolute inset-0 size-full" />
        {empty ? <p className="absolute inset-0 grid place-items-center p-6 text-center text-sm text-zinc-400">{t.empty}</p> : null}
        {waiting ? <LoaderCircle className="absolute right-3 top-3 size-5 animate-spin text-white" aria-hidden="true" /> : null}
      </div>
      {failed ? <p className="mt-2 text-sm text-rose-300">{t.error}</p> : null}
    </>
  );
}

export function MontageEditor({
  library,
  reload,
  montage,
  initialSpec,
  initialName,
  onCreated,
}: {
  library: MontageLibrary;
  reload: () => void;
  montage: Montage | null;
  initialSpec: MontageSpec;
  initialName: string;
  onCreated: (id: string) => void;
}) {
  const { dict, locale } = useI18n();
  const t = dict.montage;
  const errorMessage = useErrorMessage();
  const clock = useClock();
  const { options } = library;

  const [player] = useState(() => new MontagePlayer());
  const [id, setId] = useState(montage?.id ?? null);
  const [name, setName] = useState(initialName);
  const { draft, change, undo, redo, canUndo, canRedo } = useDraft(initialSpec);
  const [tab, setTab] = useState<Tab>("clips");
  const [selected, setSelected] = useState<string | null>(null);
  const [save, setSave] = useState<{ state: "idle" | "saving" | "saved" | "error"; message?: string; at?: Date }>({ state: "idle" });
  const [launch, setLaunch] = useState<{ state: "idle" | "starting" | "error"; message?: string }>({ state: "idle" });

  const montageExport = useMontageJob();
  const exporting = isExporting(montageExport.job);
  const render = useRender();
  const generation = useGeneration();
  const audio = useAudioJob();
  const busy = exporting || isRendering(render.job) || isActive(generation.job) || isWorking(audio.job);
  // Une vidéo vient d'être exportée : relire la bibliothèque pour l'afficher.
  const finishedId = montageExport.job?.state === "completed" ? montageExport.job.id : null;
  useEffect(() => {
    if (finishedId) reload();
  }, [finishedId, reload]);

  const [width, height] = options.sizes[draft.resolution][draft.aspect_ratio];
  const videos = useMemo(() => new Map(library.videos.map((video) => [video.id, video])), [library.videos]);
  const sounds = useMemo(() => new Map(library.sounds.map((sound) => [sound.id, sound])), [library.sounds]);
  const placed = useMemo(() => place(draft.clips, videos, draft.fps, width, height), [draft.clips, draft.fps, videos, width, height]);
  const duration = totalFrames(placed) / draft.fps;
  const model = useMemo(() => playerModel(draft, placed, sounds, width, height), [draft, placed, sounds, width, height]);
  useEffect(() => player.setModel(model), [player, model]);

  const spec = useMemo(() => toSpec(draft), [draft]);
  const { plan, error: planError, pending } = usePlan(spec, api.montage.plan);

  // Comparé au dernier enregistrement : annuler une modification suffit à revenir à « enregistré ».
  const contents = JSON.stringify([name.trim(), spec]);
  const [savedContents, setSavedContents] = useState(montage ? contents : null);
  const dirty = contents !== savedContents && (id !== null || draft.clips.length > 0);
  useUnsavedWarning(dirty, t.leave);

  useEffect(() => {
    const onKey = (event: KeyboardEvent) => {
      const target = event.target instanceof Element ? event.target : null;
      const key = event.key.toLowerCase();
      if ((event.ctrlKey || event.metaKey) && (key === "z" || key === "y")) {
        if (target?.matches("input[type=text], input:not([type]), textarea")) return;
        event.preventDefault();
        if (key === "y" || event.shiftKey) redo();
        else undo();
      } else if (event.key === " " && !target?.closest(TYPING)) {
        event.preventDefault();
        player.toggle();
      }
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [player, undo, redo]);

  async function handleSave(): Promise<string | null> {
    setSave({ state: "saving" });
    const body = { name: name.trim() || t.defaultName, spec, thumbnail: player.snapshot(480) ?? montage?.thumbnail ?? null };
    try {
      const stored = id ? await api.montage.update(id, body) : await api.montage.create(body);
      if (!id) onCreated(stored.id);
      setId(stored.id);
      setName((current) => (current.trim() ? current : stored.name));
      setSavedContents(JSON.stringify([body.name, spec]));
      setSave({ state: "saved", at: new Date() });
      reload();
      return stored.id;
    } catch (error) {
      setSave({ state: "error", message: format(dict.studio.saveError, { message: errorMessage(error) }) });
      return null;
    }
  }

  /** Le montage est enregistré d'abord : la vidéo y reste rattachée. */
  async function handleExport() {
    player.pause();
    setLaunch({ state: "starting" });
    try {
      const stored = await handleSave();
      if (stored !== null) await montageExport.start(stored);
      setLaunch({ state: "idle" });
    } catch (error) {
      setLaunch({ state: "error", message: errorMessage(error) });
    }
  }

  const split = () => {
    player.pause();
    const { position } = player.getState();
    const next = splitAt(draft, placed, position);
    if (!next) return;
    change(() => next);
    const index = next.clips.findIndex((clip, at) => clip.key !== draft.clips[at]?.key);
    if (index >= 0) setSelected(next.clips[index].key);
    setTab("clips");
  };
  const selectInTimeline = (key: string, kind: keyof typeof TAB_OF) => {
    setSelected(key);
    setTab(TAB_OF[kind]);
  };

  const canExport = Boolean(plan?.ready) && !pending && !busy && launch.state !== "starting" && save.state !== "saving";
  const timeFormatter = new Intl.DateTimeFormat(locale === "fr" ? "fr-FR" : "en-US", { timeStyle: "short" });
  const counts: Record<Tab, number> = { clips: draft.clips.length, sounds: draft.tracks.length, subtitles: draft.subtitles.cues.length, format: 0 };

  return (
    <>
      <StudioHeader icon={Film} title={t.title} subtitle={t.subtitle} back="/editor">
        <button type="button" disabled={!canUndo} onClick={undo} title="Ctrl+Z" className={smallButtonClass}>
          <Undo2 className="size-4" aria-hidden="true" />
          {t.undo}
        </button>
        <button type="button" disabled={!canRedo} onClick={redo} title="Ctrl+Y" className={smallButtonClass}>
          <Redo2 className="size-4" aria-hidden="true" />
          {t.redo}
        </button>
      </StudioHeader>
      <div className="grid grid-cols-1 gap-6 xl:grid-cols-[minmax(0,1.35fr)_minmax(0,1fr)]">
        <div className="flex min-w-0 flex-col gap-5">
          <section className="rounded-2xl border border-line bg-ink-900/70 p-5">
            <Preview player={player} aspect={draft.aspect_ratio} width={width} height={height} empty={placed.length === 0} />
            <Transport player={player} duration={duration} fps={draft.fps} onSplit={split} />
            <Timeline draft={draft} placed={placed} sounds={sounds} player={player} duration={duration} selected={selected} onSelect={selectInTimeline} />
            <p className="mt-3 text-xs text-zinc-500">{t.preview.hint}</p>
          </section>
          <ResultPanel montageId={id} videos={library.videos} onDeleted={reload} />
        </div>

        <div className="flex min-w-0 flex-col gap-5">
          <div className="flex flex-col gap-5 rounded-2xl border border-line bg-ink-900/70 p-5">
            <div>
              <Label htmlFor="montage-name">{t.name}</Label>
              <input id="montage-name" value={name} maxLength={120} onChange={(event) => setName(event.target.value)} className={fieldClass} />
            </div>
            <div role="tablist" aria-label={t.title} className="flex flex-wrap border-b border-line">
              {TABS.map((key) => (
                <button
                  key={key}
                  type="button"
                  role="tab"
                  id={`tab-${key}`}
                  aria-selected={tab === key}
                  aria-controls="montage-tab"
                  onClick={() => setTab(key)}
                  className={`-mb-px border-b-2 px-2.5 py-2 text-sm transition-colors ${
                    tab === key ? "border-amina-violet text-white" : "border-transparent text-zinc-400 hover:text-white"
                  }`}
                >
                  {t.tabs[key]}
                  {counts[key] > 0 ? ` (${counts[key]})` : ""}
                </button>
              ))}
            </div>
            <div id="montage-tab" role="tabpanel" aria-labelledby={`tab-${tab}`} className="flex flex-col gap-5">
              {tab === "clips" ? (
                <ClipsTab
                  draft={draft}
                  change={change}
                  placed={placed}
                  videos={library.videos}
                  options={options}
                  player={player}
                  selected={selected}
                  onSelect={setSelected}
                />
              ) : null}
              {tab === "sounds" ? (
                <SoundsTab draft={draft} change={change} sounds={library.sounds} duration={duration} options={options} selected={selected} onSelect={setSelected} />
              ) : null}
              {tab === "subtitles" ? (
                <SubtitlesTab
                  draft={draft}
                  change={change}
                  options={options}
                  duration={duration}
                  player={player}
                  selected={selected}
                  onSelect={setSelected}
                  save={handleSave}
                />
              ) : null}
              {tab === "format" ? <FormatTab draft={draft} change={change} options={options} /> : null}
            </div>
          </div>

          <section className="flex flex-col gap-4 rounded-2xl border border-line bg-ink-900/70 p-5">
            {plan ? (
              <div className={`flex flex-col gap-2 text-sm transition-opacity ${pending ? "opacity-60" : ""}`} aria-live="polite">
                {plan.frames > 0 ? (
                  <p className="text-zinc-200">
                    {format(t.output, { width: plan.width, height: plan.height, time: clock(plan.duration_s), fps: plan.fps })}
                  </p>
                ) : null}
                {draft.clips.length > 0 ? <CheckList checks={plan.checks} texts={t.checks} /> : <p className="text-zinc-400">{t.checks.NO_CLIP}</p>}
              </div>
            ) : (
              <p className="text-sm text-zinc-400">{planError ? errorMessage(planError) : t.checking}</p>
            )}
            <div className="flex flex-wrap items-center gap-3">
              <button type="button" onClick={() => void handleSave()} disabled={save.state === "saving"} className={secondaryButtonClass}>
                <Save className="size-4" aria-hidden="true" />
                {save.state === "saving" ? dict.common.saving : dict.common.save}
              </button>
              <button type="button" onClick={handleExport} disabled={!canExport} aria-describedby="export-help" className={primaryButtonClass}>
                {canExport ? <Film className="size-4" aria-hidden="true" /> : <Lock className="size-4" aria-hidden="true" />}
                {t.export}
              </button>
              <span className="text-xs" role="status">
                {save.state === "error" ? (
                  <span className="text-rose-300">{save.message}</span>
                ) : dirty ? (
                  <span className="text-amber-100">{t.unsaved}</span>
                ) : save.at ? (
                  <span className="text-emerald-300">{format(dict.common.savedAt, { time: timeFormatter.format(save.at) })}</span>
                ) : null}
              </span>
            </div>
            <p id="export-help" className="text-xs text-zinc-500">
              {busy ? t.exportBusy : plan && !plan.ready && draft.clips.length > 0 ? t.exportBlocked : t.exportHelp}
            </p>
            <Failure message={launch.state === "error" ? (launch.message ?? null) : null} />
          </section>
        </div>
      </div>
    </>
  );
}
