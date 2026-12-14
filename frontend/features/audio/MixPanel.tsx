"use client";

import { useId, useState } from "react";
import { Film, LoaderCircle, Music } from "lucide-react";
import { ChipGroup, fieldClass, Label, primaryButtonClass } from "@/components/form";
import { isWorking, useAudioJob } from "@/features/audio/AudioJobContext";
import { withClip, type MixDraft, type TrackDraft } from "@/features/audio/drafts";
import { Failure, Notice, panelClass, useClock } from "@/features/audio/parts";
import { SoundTrack } from "@/features/audio/SoundTrack";
import { videoTitle } from "@/features/generation/VideoResult";
import { useErrorMessage } from "@/features/models/useModelManager";
import { videoSeconds } from "@/features/montage/timeline";
import { api } from "@/lib/api";
import { format, useI18n } from "@/lib/i18n";
import type { AudioClip, AudioOptions, Video } from "@/lib/types";

const FITS = ["video", "freeze", "loop"] as const;

function VideoPicker({ videos, selected, onSelect }: { videos: Video[]; selected: string | null; onSelect: (id: string) => void }) {
  const { dict } = useI18n();
  const t = dict.audio.mix;
  const clock = useClock();
  const name = useId();
  return (
    <fieldset className="min-w-0">
      <legend className="mb-2 text-xs font-semibold uppercase tracking-wider text-zinc-400">{t.video}</legend>
      {videos.length === 0 ? (
        <p className="text-sm text-zinc-400">{t.noVideo}</p>
      ) : (
        <div className="grid max-h-80 grid-cols-2 gap-3 overflow-y-auto p-0.5 sm:grid-cols-3">
          {videos.map((video) => (
            <label
              key={video.id}
              className="relative cursor-pointer overflow-hidden rounded-xl border border-line bg-ink-950 has-checked:border-amina-violet has-checked:ring-1 has-checked:ring-amina-violet has-focus-visible:ring-2 has-focus-visible:ring-amina-violet/60"
            >
              <input type="radio" name={name} checked={video.id === selected} onChange={() => onSelect(video.id)} className="sr-only" />
              <video
                src={api.videos.fileUrl(video.id)}
                preload="metadata"
                muted
                playsInline
                aria-hidden="true"
                className="aspect-video w-full bg-black object-contain"
              />
              <span className="block truncate px-2 pt-1.5 text-xs text-zinc-200" title={videoTitle(video)}>
                {videoTitle(video)}
              </span>
              <span className="block px-2 pb-2 text-xs text-zinc-500">{clock(videoSeconds(video))}</span>
            </label>
          ))}
        </div>
      )}
    </fieldset>
  );
}

/** Ajout de voix et de bruitages à une vidéo. L'originale n'est jamais modifiée. */
export function MixPanel({
  options,
  videos,
  clips,
  draft,
  warning,
  onChange,
}: {
  options: AudioOptions;
  videos: Video[];
  clips: AudioClip[];
  draft: MixDraft;
  warning: string | null;
  onChange: (draft: MixDraft) => void;
}) {
  const { dict, formatNumber } = useI18n();
  const t = dict.audio.mix;
  const clock = useClock();
  const errorMessage = useErrorMessage();
  const { job, startMix } = useAudioJob();
  const [pending, setPending] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const pickerId = useId();

  const silent = videos.filter((video) => !video.has_audio);
  const video = silent.find((item) => item.id === draft.videoId) ?? null;
  // Un son supprimé de la bibliothèque disparaît aussi du mélange.
  const placed = draft.tracks.flatMap((track) => {
    const clip = clips.find((item) => item.id === track.audio_id);
    return clip ? [{ track, clip }] : [];
  });
  const videoS = video ? videoSeconds(video) : 0;
  const neededS = Math.max(0, ...placed.filter(({ track }) => !track.loop).map(({ track, clip }) => track.start_s + clip.duration_s));
  const totalS = Math.max(videoS, neededS);
  const overflowS = neededS - videoS;
  const maxStart = draft.fit === "video" ? videoS : videoS + placed.reduce((sum, { clip }) => sum + clip.duration_s, 0);
  const tooLong = draft.fit !== "video" && neededS > options.limits.mix_max_s;
  const busy = isWorking(job);

  const changeTrack = (key: string, changes: Partial<TrackDraft>) =>
    onChange({ ...draft, tracks: draft.tracks.map((item) => (item.key === key ? { ...item, ...changes } : item)) });

  const start = async () => {
    if (!video) return;
    setPending(true);
    setError(null);
    try {
      await startMix({
        video_id: video.id,
        fit: draft.fit,
        tracks: placed.map(({ track: { audio_id, start_s, volume, loop, fade_in_s, fade_out_s } }) => ({
          audio_id,
          start_s,
          volume,
          loop,
          fade_in_s,
          fade_out_s,
        })),
      });
    } catch (cause) {
      setError(errorMessage(cause));
    } finally {
      setPending(false);
    }
  };

  return (
    <section className={panelClass}>
      {warning ? <Notice>{warning}</Notice> : null}
      <VideoPicker videos={silent} selected={draft.videoId} onSelect={(videoId) => onChange({ ...draft, videoId })} />

      <div>
        <h2 className="mb-3 flex flex-wrap items-center justify-between gap-2 text-xs font-semibold uppercase tracking-wider text-zinc-400">
          <span className="flex items-center gap-2">
            <Music className="size-4" aria-hidden="true" />
            {t.tracks}
          </span>
          {video ? (
            <span className="font-normal normal-case tracking-normal text-zinc-500">{format(t.timeline, { time: clock(videoS) })}</span>
          ) : null}
        </h2>
        {placed.length === 0 ? <p className="mb-3 text-sm text-zinc-400">{clips.length === 0 ? t.noClip : t.empty}</p> : null}
        <ul className="flex flex-col gap-3">
          {placed.map(({ track, clip }) => (
            <SoundTrack
              key={track.key}
              track={track}
              clip={clip}
              videoS={videoS}
              totalS={Math.max(totalS, clip.duration_s)}
              maxStart={maxStart}
              onChange={(changes) => changeTrack(track.key, changes)}
              onRemove={() => onChange({ ...draft, tracks: draft.tracks.filter((item) => item.key !== track.key) })}
            />
          ))}
        </ul>
        {clips.length > 0 && placed.length < options.limits.tracks_max ? (
          <div className="mt-3">
            <Label htmlFor={pickerId}>{t.add}</Label>
            <select
              id={pickerId}
              value=""
              onChange={(event) => {
                const clip = clips.find((item) => item.id === event.target.value);
                if (clip) onChange(withClip(draft, clip, clips));
              }}
              className={fieldClass}
            >
              <option value="">{t.choose}</option>
              {clips.map((clip) => (
                <option key={clip.id} value={clip.id}>
                  {clip.title} · {clock(clip.duration_s)}
                </option>
              ))}
            </select>
          </div>
        ) : null}
      </div>

      <div>
        <ChipGroup label={t.fit} value={draft.fit} options={FITS} labels={t.fits} onChange={(fit) => onChange({ ...draft, fit })} />
        <p className="mt-2 text-xs text-zinc-500">{t.fitHints[draft.fit]}</p>
        {video && overflowS > 0.05 ? <p className="mt-1 text-xs text-amber-100">{format(t.overflow, { time: clock(overflowS) })}</p> : null}
      </div>

      {tooLong ? <Failure message={format(t.tooLong, { max: formatNumber(options.limits.mix_max_s / 60, 0) })} /> : null}
      <Failure message={error} />
      <div className="flex flex-wrap items-center gap-3">
        <button
          type="button"
          disabled={!options.media_ready || !video || placed.length === 0 || tooLong || busy || pending}
          onClick={start}
          className={primaryButtonClass}
        >
          {pending ? <LoaderCircle className="size-4 animate-spin" aria-hidden="true" /> : <Film className="size-4" aria-hidden="true" />}
          {t.create}
        </button>
        <span className="text-xs text-zinc-500">{t.keepsOriginal}</span>
      </div>
      {busy ? <p className="text-xs text-zinc-500">{dict.audio.busy}</p> : null}
    </section>
  );
}
