"use client";

import { useState } from "react";
import { ArrowDown, ArrowUp, Copy, Film, Plus, Trash, type LucideIcon } from "lucide-react";
import Link from "next/link";
import { ChipGroup, fieldClass, Slider, smallButtonClass } from "@/components/form";
import { useClock } from "@/features/audio/parts";
import { videoTitle } from "@/features/generation/VideoResult";
import { moved, newClip, trimmed, type ChangeDraft, type ClipDraft, type MontageDraft } from "@/features/montage/montageState";
import type { MontagePlayer } from "@/features/montage/player";
import { Poster } from "@/features/montage/Poster";
import { effectiveFit, extractOf, type PlacedClip, videoSeconds } from "@/features/montage/timeline";
import { format, useI18n } from "@/lib/i18n";
import type { ClipFit, MontageOptions, Transition, Video } from "@/lib/types";

const FITS: ClipFit[] = ["blur", "cover", "contain"];
const TRANSITIONS: Transition[] = ["cut", "fade", "black", "white", "wipe", "slide", "circle"];
/** Au-delà, la vidéo n'a pas la forme du montage : le cadrage se choisit. */
const OTHER_SHAPE = 0.01;

function IconButton({ icon: Icon, label, onClick, disabled = false }: { icon: LucideIcon; label: string; onClick: () => void; disabled?: boolean }) {
  return (
    <button type="button" onClick={onClick} disabled={disabled} aria-label={label} title={label} className="rounded-md p-1.5 text-zinc-400 hover:bg-white/10 hover:text-white disabled:opacity-30">
      <Icon className="size-4" aria-hidden="true" />
    </button>
  );
}

function ClipSettings({
  item,
  aspect,
  fps,
  player,
  patch,
}: {
  item: PlacedClip<ClipDraft>;
  aspect: number;
  fps: number;
  player: MontagePlayer;
  patch: (changes: Partial<ClipDraft>, group?: string) => void;
}) {
  const { dict, formatNumber } = useI18n();
  const t = dict.montage.clips;
  const clock = useClock();
  const { clip, video } = item;
  const total = videoSeconds(video);
  const [start, end] = extractOf(clip, video);
  const horizontal = video.width / video.height > aspect;
  // Forme presque identique : le fond flou se réduirait à deux traits, il n'est donc pas proposé.
  const fits = FITS.filter((fit) => effectiveFit({ ...clip, fit }, video, aspect, 1) === fit);
  const otherShape = Math.abs(video.width / video.height / aspect - 1) > OTHER_SHAPE;

  const trim = (edge: "start" | "end", value: number) => {
    const changes = trimmed(clip, video, edge, value);
    patch(changes, `trim:${clip.key}`);
    // L'aperçu montre l'image qu'on est en train de choisir : la première ou la dernière de l'extrait.
    const [from, to] = extractOf({ ...clip, ...changes }, video);
    player.pause();
    player.seek(item.first / fps + (edge === "start" ? 0 : to - from - 1 / fps), clip.key);
  };

  return (
    <div className="flex flex-col gap-4 border-t border-line p-3">
      <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
        <Slider label={t.start} value={start} display={clock(start)} min={0} max={total} step={0.05} onChange={(value) => trim("start", value)} />
        <Slider label={t.end} value={end} display={clock(end)} min={0} max={total} step={0.05} onChange={(value) => trim("end", value)} />
      </div>
      {otherShape ? (
        <>
          <ChipGroup label={t.fit} value={item.fit} options={fits} labels={t.fits} onChange={(fit) => patch({ fit })} />
          {item.fit === "cover" ? (
            <Slider
              label={horizontal ? t.focusHorizontal : t.focusVertical}
              value={clip.focus}
              display={format(dict.threeD.scenes.percent, { value: formatNumber(clip.focus * 100, 0) })}
              min={0}
              max={1}
              step={0.05}
              onChange={(focus) => patch({ focus }, `focus:${clip.key}`)}
            />
          ) : null}
        </>
      ) : null}
      {video.has_audio ? (
        <Slider
          label={t.volume}
          value={clip.volume}
          display={format(dict.threeD.scenes.percent, { value: formatNumber(clip.volume * 100, 0) })}
          min={0}
          max={2}
          step={0.05}
          onChange={(volume) => patch({ volume }, `volume:${clip.key}`)}
        />
      ) : null}
    </div>
  );
}

/** Passage d'un clip au suivant. */
function TransitionRow({ item, fps, options, patch }: { item: PlacedClip<ClipDraft>; fps: number; options: MontageOptions; patch: (changes: Partial<ClipDraft>, group?: string) => void }) {
  const { dict } = useI18n();
  const t = dict.montage.clips;
  const clock = useClock();
  const { clip } = item;
  const { transition_min_s: min, transition_max_s: max } = options.limits;
  const actual = item.shared / fps;
  return (
    <div className="mx-3 my-1 flex flex-col gap-2 rounded-lg border border-dashed border-line px-3 py-2">
      <div className="flex flex-wrap items-center gap-3">
        <label className="flex max-w-full flex-wrap items-center gap-2 text-xs text-zinc-400">
          <span className="whitespace-nowrap">{t.transition}</span>
          <select value={clip.transition} onChange={(event) => patch({ transition: event.target.value as Transition })} className={`${fieldClass} w-auto! py-1 text-xs`}>
            {TRANSITIONS.map((kind) => (
              <option key={kind} value={kind}>
                {t.transitions[kind]}
              </option>
            ))}
          </select>
        </label>
        {clip.transition !== "cut" ? (
          <label className="flex min-w-40 flex-1 items-center gap-2 text-xs text-zinc-400">
            <span className="sr-only">{t.transitionLength}</span>
            <input
              type="range"
              min={min}
              max={max}
              step={0.1}
              value={clip.transition_s}
              aria-valuetext={clock(clip.transition_s)}
              onChange={(event) => patch({ transition_s: Number(event.target.value) }, `transition:${clip.key}`)}
              className="min-w-0 flex-1 accent-amina-violet"
            />
            <span className="whitespace-nowrap tabular-nums text-zinc-200">{clock(clip.transition_s)}</span>
          </label>
        ) : null}
      </div>
      {clip.transition !== "cut" && actual < clip.transition_s - 0.06 ? <p className="text-xs text-amber-100">{format(t.transitionLimited, { time: clock(actual) })}</p> : null}
    </div>
  );
}

function VideoPicker({ videos, disabled, onPick }: { videos: Video[]; disabled: boolean; onPick: (video: Video) => void }) {
  const { dict } = useI18n();
  const t = dict.montage.clips;
  const clock = useClock();
  if (videos.length === 0) {
    return (
      <p className="text-sm text-zinc-400">
        {t.noVideo}{" "}
        <Link href="/studio/text-to-video" className="text-sky-300 underline-offset-2 hover:underline">
          {dict.nav.textToVideo}
        </Link>
        {" · "}
        <Link href="/scenes" className="text-sky-300 underline-offset-2 hover:underline">
          {dict.nav.sceneGenerator}
        </Link>
      </p>
    );
  }
  return (
    <ul className="grid max-h-72 grid-cols-2 gap-3 overflow-y-auto p-0.5 sm:grid-cols-3">
      {videos.map((video) => (
        <li key={video.id}>
          <button
            type="button"
            disabled={disabled}
            onClick={() => onPick(video)}
            aria-label={format(t.addVideo, { title: videoTitle(video) })}
            className="w-full overflow-hidden rounded-xl border border-line bg-ink-950 text-left hover:border-amina-violet/60 disabled:opacity-50"
          >
            <Poster video={video} fit="contain" className="aspect-video w-full" />
            <span className="block truncate px-2 pt-1.5 text-xs text-zinc-200" title={videoTitle(video)}>
              {videoTitle(video)}
            </span>
            <span className="block px-2 pb-2 text-xs text-zinc-500">
              {clock(videoSeconds(video))}
              {video.has_audio ? ` · ${t.withSound}` : ""}
            </span>
          </button>
        </li>
      ))}
    </ul>
  );
}

export function ClipsTab({
  draft,
  change,
  placed,
  videos,
  options,
  player,
  selected,
  onSelect,
}: {
  draft: MontageDraft;
  change: ChangeDraft;
  placed: PlacedClip<ClipDraft>[];
  videos: Video[];
  options: MontageOptions;
  player: MontagePlayer;
  selected: string | null;
  onSelect: (key: string | null) => void;
}) {
  const { dict } = useI18n();
  const t = dict.montage.clips;
  const clock = useClock();
  const [adding, setAdding] = useState(draft.clips.length === 0);
  const [width, height] = options.sizes[draft.resolution][draft.aspect_ratio];
  const full = draft.clips.length >= options.limits.clips_max;

  const patch = (key: string, changes: Partial<ClipDraft>, group?: string) =>
    change((previous) => ({ ...previous, clips: previous.clips.map((clip) => (clip.key === key ? { ...clip, ...changes } : clip)) }), group);
  const setClips = (update: (clips: ClipDraft[]) => ClipDraft[]) => change((previous) => ({ ...previous, clips: update(previous.clips) }));

  return (
    <>
      {draft.clips.length === 0 ? <p className="text-sm text-zinc-400">{t.empty}</p> : null}
      <ol className="flex flex-col">
        {draft.clips.map((clip, index) => {
          const item = placed.find((candidate) => candidate.clip.key === clip.key);
          const open = clip.key === selected;
          const name = format(t.numbered, { n: index + 1 });
          return (
            <li key={clip.key}>
              <div className={`rounded-xl border ${open ? "border-amina-violet/60" : "border-line"} ${item ? "bg-ink-950/60" : "border-rose-500/50 bg-rose-500/5"}`}>
                <div className="flex items-center gap-2 p-2">
                  <button
                    type="button"
                    aria-expanded={open}
                    disabled={!item}
                    onClick={() => {
                      onSelect(open ? null : clip.key);
                      if (item && !open) player.seek(item.first / draft.fps, clip.key);
                    }}
                    className="flex min-w-0 flex-1 items-center gap-3 text-left"
                  >
                    {item ? <Poster video={item.video} className="h-10 w-16 shrink-0 rounded-md" /> : <Film className="size-5 shrink-0 text-rose-300" aria-hidden="true" />}
                    <span className="min-w-0">
                      <span className="block truncate text-sm text-white">
                        {index + 1}. {item ? videoTitle(item.video) : t.missing}
                      </span>
                      {item ? <span className="block text-xs text-zinc-500">{clock(item.frames / draft.fps)}</span> : null}
                    </span>
                  </button>
                  <span className="flex shrink-0">
                    <IconButton icon={ArrowUp} label={`${t.up} · ${name}`} disabled={index === 0} onClick={() => setClips((clips) => moved(clips, index, -1))} />
                    <IconButton icon={ArrowDown} label={`${t.down} · ${name}`} disabled={index === draft.clips.length - 1} onClick={() => setClips((clips) => moved(clips, index, 1))} />
                    <IconButton
                      icon={Copy}
                      label={`${dict.common.duplicate} · ${name}`}
                      disabled={full || !item}
                      onClick={() => setClips((clips) => clips.flatMap((other) => (other.key === clip.key ? [other, { ...other, key: crypto.randomUUID() }] : [other])))}
                    />
                    <IconButton
                      icon={Trash}
                      label={`${t.remove} · ${name}`}
                      onClick={() => {
                        setClips((clips) => clips.filter((other) => other.key !== clip.key));
                        if (open) onSelect(null);
                      }}
                    />
                  </span>
                </div>
                {open && item ? (
                  <ClipSettings item={item} aspect={width / height} fps={draft.fps} player={player} patch={(changes, group) => patch(clip.key, changes, group)} />
                ) : null}
              </div>
              {item && index < draft.clips.length - 1 ? <TransitionRow item={item} fps={draft.fps} options={options} patch={(changes, group) => patch(clip.key, changes, group)} /> : null}
            </li>
          );
        })}
      </ol>
      <div className="flex flex-col gap-3">
        <button type="button" aria-expanded={adding} onClick={() => setAdding((value) => !value)} className={`${smallButtonClass} w-fit`}>
          <Plus className={`size-4 transition-transform ${adding ? "rotate-45" : ""}`} aria-hidden="true" />
          {adding ? t.closePicker : t.add}
        </button>
        {adding ? (
          <VideoPicker
            videos={videos}
            disabled={full}
            onPick={(video) => {
              const clip = newClip(video.id);
              setClips((clips) => [...clips, clip]);
            }}
          />
        ) : null}
        {full ? <p className="text-xs text-amber-100">{format(t.full, { max: options.limits.clips_max })}</p> : null}
      </div>
    </>
  );
}
