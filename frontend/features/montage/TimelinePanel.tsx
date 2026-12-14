"use client";

import { useCallback, useState, useSyncExternalStore } from "react";
import { ChevronLeft, ChevronRight, Pause, Play, Scissors } from "lucide-react";
import { smallButtonClass } from "@/components/form";
import { Waveform } from "@/features/audio/Player";
import { videoTitle } from "@/features/generation/VideoResult";
import type { ClipDraft, MontageDraft } from "@/features/montage/montageState";
import type { MontagePlayer } from "@/features/montage/player";
import { Poster } from "@/features/montage/Poster";
import type { PlacedClip } from "@/features/montage/timeline";
import { format, useI18n } from "@/lib/i18n";
import type { AudioClip } from "@/lib/types";

/** Largeur minimale d'une seconde : un long montage défile au lieu de devenir illisible. */
const PIXELS_PER_SECOND = 14;
const TICKS = [0.5, 1, 2, 5, 10, 30, 60];

export function usePlayerState(player: MontagePlayer) {
  return useSyncExternalStore(player.subscribe, player.getState, player.getState);
}

/** « 1:07,4 » */
export function useTimecode() {
  const { formatNumber } = useI18n();
  return useCallback(
    (seconds: number) => {
      const tenths = Math.round(Math.max(0, seconds) * 10);
      const whole = String(Math.floor((tenths % 600) / 10)).padStart(2, "0");
      const separator = formatNumber(0.5).charAt(1);
      return `${Math.floor(tenths / 600)}:${whole}${separator}${tenths % 10}`;
    },
    [formatNumber],
  );
}

export function Transport({ player, duration, fps, onSplit }: { player: MontagePlayer; duration: number; fps: number; onSplit: () => void }) {
  const { dict } = useI18n();
  const t = dict.montage.preview;
  const timecode = useTimecode();
  const { position, playing } = usePlayerState(player);
  const empty = duration === 0;
  const step = (frames: number) => {
    player.pause();
    player.seek((Math.floor(position * fps + 1e-6) + frames) / fps);
  };
  return (
    <div className="mt-3 flex flex-wrap items-center gap-2">
      <button
        type="button"
        disabled={empty}
        onClick={player.toggle}
        aria-label={playing ? t.pause : t.play}
        className="grid size-10 shrink-0 place-items-center rounded-full bg-amina-violet/25 text-white ring-1 ring-amina-violet/50 hover:bg-amina-violet/40 disabled:opacity-50"
      >
        {playing ? <Pause className="size-4" aria-hidden="true" /> : <Play className="size-4 translate-x-px" aria-hidden="true" />}
      </button>
      <button type="button" disabled={empty} onClick={() => step(-1)} aria-label={t.previousFrame} title={t.previousFrame} className={`${smallButtonClass} px-2`}>
        <ChevronLeft className="size-4" aria-hidden="true" />
      </button>
      <button type="button" disabled={empty} onClick={() => step(1)} aria-label={t.nextFrame} title={t.nextFrame} className={`${smallButtonClass} px-2`}>
        <ChevronRight className="size-4" aria-hidden="true" />
      </button>
      <input
        type="range"
        min={0}
        max={duration || 1}
        step={1 / fps}
        value={Math.min(position, duration)}
        disabled={empty}
        aria-label={t.position}
        aria-valuetext={timecode(position)}
        onChange={(event) => player.seek(Number(event.target.value))}
        className="min-w-32 flex-1 accent-amina-violet"
      />
      <span className="text-xs tabular-nums text-zinc-300">
        {timecode(position)} <span className="text-zinc-500">/ {timecode(duration)}</span>
      </span>
      <button type="button" disabled={empty} onClick={onSplit} className={smallButtonClass}>
        <Scissors className="size-4" aria-hidden="true" />
        {t.split}
      </button>
    </div>
  );
}

function Playhead({ player, duration }: { player: MontagePlayer; duration: number }) {
  const { position } = usePlayerState(player);
  return <div aria-hidden="true" className="pointer-events-none absolute inset-y-0 z-10 w-0.5 bg-white shadow-[0_0_6px_white]" style={{ left: `${(position / duration) * 100}%` }} />;
}

/** Clips, transitions, sons et sous-titres à leur place réelle. Un clic déplace la lecture et ouvre l'élément touché. */
export function Timeline({
  draft,
  placed,
  sounds,
  player,
  duration,
  selected,
  onSelect,
}: {
  draft: MontageDraft;
  placed: PlacedClip<ClipDraft>[];
  sounds: ReadonlyMap<string, AudioClip>;
  player: MontagePlayer;
  duration: number;
  selected: string | null;
  onSelect: (key: string, kind: "clip" | "sound" | "cue") => void;
}) {
  const { dict } = useI18n();
  const t = dict.montage.timeline;
  const timecode = useTimecode();
  const [scrubbing, setScrubbing] = useState(false);
  if (duration === 0) return null;

  const { fps } = draft;
  const share = (seconds: number) => `${(Math.max(0, Math.min(seconds, duration)) / duration) * 100}%`;
  const tick = TICKS.find((value) => duration / value <= 12) ?? 120;
  const seekTo = (event: React.PointerEvent<HTMLDivElement>) => {
    const box = event.currentTarget.getBoundingClientRect();
    player.seek(((event.clientX - box.left) / box.width) * duration);
  };
  const ring = (key: string) => (key === selected ? "ring-2 ring-white" : "ring-1 ring-black/40");

  return (
    <div className="mt-4 overflow-x-auto pb-2">
      <div
        role="group"
        aria-label={t.label}
        className="relative cursor-pointer touch-pan-x select-none"
        style={{ minWidth: `${duration * PIXELS_PER_SECOND}px` }}
        onPointerDown={(event) => {
          if (event.button !== 0) return;
          seekTo(event);
          setScrubbing(true);
        }}
        onPointerMove={(event) => {
          if (!scrubbing || event.buttons !== 1) return;
          // Capture au premier mouvement seulement : un simple clic doit encore atteindre le bloc visé.
          event.currentTarget.setPointerCapture(event.pointerId);
          seekTo(event);
        }}
        onPointerUp={() => setScrubbing(false)}
        onPointerCancel={() => setScrubbing(false)}
      >
        <div className="relative h-5 overflow-hidden whitespace-nowrap border-b border-line text-[10px] tabular-nums text-zinc-500" aria-hidden="true">
          {Array.from({ length: Math.ceil(duration / tick) }, (_, index) => (
            <span key={index} className="absolute top-0 border-l border-line pl-1" style={{ left: share(index * tick) }}>
              {timecode(index * tick)}
            </span>
          ))}
        </div>

        <div className="relative mt-1.5 h-14">
          {placed.map((item, position) => {
            const before = placed[position - 1];
            return (
              <button
                key={item.clip.key}
                type="button"
                onClick={() => onSelect(item.clip.key, "clip")}
                aria-pressed={item.clip.key === selected}
                aria-label={format(t.clip, { n: item.index + 1, title: videoTitle(item.video) })}
                className={`absolute inset-y-0 overflow-hidden rounded-md bg-amina-blue/30 text-left ${ring(item.clip.key)}`}
                style={{ left: share(item.first / fps), width: share(item.frames / fps) }}
              >
                <Poster video={item.video} className="absolute inset-y-0 left-0 h-full w-24 opacity-80" />
                <span className="absolute inset-0 bg-linear-to-r from-transparent via-amina-blue/30 to-amina-blue/40" />
                {before?.shared ? (
                  <span
                    className="absolute inset-y-0 left-0 bg-[repeating-linear-gradient(135deg,rgba(255,255,255,0.45)_0_2px,transparent_2px_7px)]"
                    style={{ width: `${(before.shared / item.frames) * 100}%` }}
                  />
                ) : null}
                <span className="absolute inset-x-0 bottom-0 truncate bg-black/60 px-1.5 py-0.5 text-[11px] text-white">
                  {item.index + 1}. {videoTitle(item.video)}
                </span>
              </button>
            );
          })}
        </div>

        {draft.tracks.map((track) => {
          const sound = sounds.get(track.audio_id);
          if (!sound || track.start_s >= duration) return null;
          return (
            <div key={track.key} className="relative mt-1.5 h-7">
              <button
                type="button"
                onClick={() => onSelect(track.key, "sound")}
                aria-pressed={track.key === selected}
                aria-label={format(t.sound, { title: sound.title })}
                className={`absolute inset-y-0 overflow-hidden rounded-md bg-amina-violet/35 text-left ${ring(track.key)}`}
                style={{ left: share(track.start_s), width: share(Math.min(track.loop ? duration : sound.duration_s, duration - track.start_s)) }}
              >
                <Waveform peaks={sound.peaks} progress={1} className="absolute inset-0 size-full opacity-60" />
                <span className="absolute inset-x-0 bottom-0 truncate px-1.5 py-0.5 text-[11px] text-white [text-shadow:0_1px_2px_black]">{sound.title}</span>
              </button>
            </div>
          );
        })}

        {draft.subtitles.cues.length > 0 ? (
          <div className="relative mt-1.5 h-6">
            {draft.subtitles.cues.map((cue) =>
              cue.start_s < duration ? (
                <button
                  key={cue.key}
                  type="button"
                  onClick={() => onSelect(cue.key, "cue")}
                  aria-pressed={cue.key === selected}
                  aria-label={format(t.cue, { text: cue.text })}
                  className={`absolute inset-y-0 truncate rounded-md bg-amber-400/30 px-1.5 text-left text-[11px] text-amber-50 ${ring(cue.key)}`}
                  style={{ left: share(cue.start_s), width: share(Math.min(cue.end_s, duration) - cue.start_s) }}
                >
                  {cue.text}
                </button>
              ) : null,
            )}
          </div>
        ) : null}
        <Playhead player={player} duration={duration} />
      </div>
    </div>
  );
}
