"use client";

import { Trash } from "lucide-react";
import { Slider, smallButtonClass } from "@/components/form";
import type { TrackDraft } from "@/features/audio/drafts";
import { useClock } from "@/features/audio/parts";
import { Waveform } from "@/features/audio/Player";
import { format, useI18n } from "@/lib/i18n";
import type { AudioClip } from "@/lib/types";

/** Réglages d'un son posé sur une vidéo ou dans un montage. */
export function SoundTrack({
  track,
  clip,
  videoS,
  totalS,
  maxStart,
  onChange,
  onRemove,
  highlighted = false,
}: {
  track: TrackDraft;
  clip: AudioClip;
  videoS: number;
  totalS: number;
  maxStart: number;
  onChange: (changes: Partial<TrackDraft>) => void;
  onRemove: () => void;
  highlighted?: boolean;
}) {
  const { dict, formatNumber } = useI18n();
  const t = dict.audio.mix;
  const clock = useClock();
  const length = track.loop ? totalS - track.start_s : clip.duration_s;
  const share = (seconds: number) => `${(Math.max(0, Math.min(seconds, totalS)) / totalS) * 100}%`;
  return (
    <li className={`rounded-xl border bg-ink-950/60 p-4 ${highlighted ? "border-amina-violet/60" : "border-line"}`}>
      <div className="flex items-center justify-between gap-3">
        <h3 className="min-w-0 truncate text-sm font-medium text-white" title={clip.title}>
          {clip.title} <span className="font-normal text-zinc-500">· {clock(clip.duration_s)}</span>
        </h3>
        <button type="button" onClick={onRemove} aria-label={format(t.remove, { title: clip.title })} className={smallButtonClass}>
          <Trash className="size-4" aria-hidden="true" />
        </button>
      </div>
      {/* Bande bleue : la vidéo. Bloc violet : le son, à sa place. */}
      <div className="relative mt-3 h-10 overflow-hidden rounded-md bg-white/5" aria-hidden="true">
        <div className="absolute inset-y-0 left-0 bg-amina-blue/15" style={{ width: share(videoS) }} />
        <div
          className={`absolute inset-y-1 overflow-hidden rounded border border-amina-violet/60 bg-amina-violet/20 ${track.loop ? "border-dashed" : ""}`}
          style={{
            left: share(track.start_s),
            width: share(Math.min(length, totalS - track.start_s)),
            opacity: 0.35 + Math.min(track.volume, 1) * 0.65,
          }}
        >
          {track.loop ? null : <Waveform peaks={clip.peaks} progress={1} className="size-full" />}
        </div>
      </div>
      <div className="mt-4 grid grid-cols-1 gap-4 sm:grid-cols-2">
        <Slider
          label={t.start}
          value={track.start_s}
          display={clock(track.start_s)}
          min={0}
          max={Math.max(maxStart, track.start_s)}
          step={0.1}
          onChange={(start_s) => onChange({ start_s })}
        />
        <Slider
          label={t.volume}
          value={track.volume}
          display={format(dict.threeD.scenes.percent, { value: formatNumber(track.volume * 100, 0) })}
          min={0}
          max={2}
          step={0.05}
          onChange={(volume) => onChange({ volume })}
        />
        <Slider
          label={t.fadeIn}
          value={track.fade_in_s}
          display={clock(track.fade_in_s)}
          min={0}
          max={5}
          step={0.5}
          onChange={(fade_in_s) => onChange({ fade_in_s })}
        />
        <Slider
          label={t.fadeOut}
          value={track.fade_out_s}
          display={clock(track.fade_out_s)}
          min={0}
          max={5}
          step={0.5}
          onChange={(fade_out_s) => onChange({ fade_out_s })}
        />
      </div>
      <label className="mt-3 flex w-fit items-center gap-2 text-sm text-zinc-300">
        <input
          type="checkbox"
          checked={track.loop}
          onChange={(event) => onChange({ loop: event.target.checked })}
          className="accent-amina-violet"
        />
        {t.loop}
      </label>
    </li>
  );
}
