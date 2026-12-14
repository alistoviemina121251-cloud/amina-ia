"use client";

import { useId } from "react";
import Link from "next/link";
import { fieldClass, Label } from "@/components/form";
import { newTrack, type TrackDraft } from "@/features/audio/drafts";
import { useClock } from "@/features/audio/parts";
import { SoundTrack } from "@/features/audio/SoundTrack";
import type { ChangeDraft, MontageDraft } from "@/features/montage/montageState";
import { useI18n } from "@/lib/i18n";
import type { AudioClip, MontageOptions } from "@/lib/types";

export function SoundsTab({
  draft,
  change,
  sounds,
  duration,
  options,
  selected,
  onSelect,
}: {
  draft: MontageDraft;
  change: ChangeDraft;
  sounds: AudioClip[];
  duration: number;
  options: MontageOptions;
  selected: string | null;
  onSelect: (key: string | null) => void;
}) {
  const { dict } = useI18n();
  const t = dict.montage.sounds;
  const clock = useClock();
  const id = useId();
  const setTracks = (update: (tracks: TrackDraft[]) => TrackDraft[], group?: string) =>
    change((previous) => ({ ...previous, tracks: update(previous.tracks) }), group);
  const missing = draft.tracks.filter((track) => !sounds.some((sound) => sound.id === track.audio_id));

  return (
    <>
      <p className="text-xs text-zinc-500">{t.hint}</p>
      {sounds.length === 0 ? (
        <p className="text-sm text-zinc-400">
          {t.noSound}{" "}
          <Link href="/voice" className="text-sky-300 underline-offset-2 hover:underline">
            {dict.nav.voiceStudio}
          </Link>
        </p>
      ) : null}
      {missing.length > 0 ? (
        <button type="button" onClick={() => setTracks((tracks) => tracks.filter((track) => !missing.includes(track)))} className="w-fit text-sm text-rose-300 underline">
          {t.removeMissing}
        </button>
      ) : null}
      <ul className="flex flex-col gap-3">
        {draft.tracks.map((track) => {
          const clip = sounds.find((sound) => sound.id === track.audio_id);
          return clip ? (
            <SoundTrack
              key={track.key}
              track={track}
              clip={clip}
              videoS={duration}
              totalS={Math.max(duration, track.start_s + clip.duration_s)}
              maxStart={duration}
              onChange={(changes) =>
                setTracks((tracks) => tracks.map((item) => (item.key === track.key ? { ...item, ...changes } : item)), `sound:${track.key}:${Object.keys(changes).join()}`)
              }
              onRemove={() => setTracks((tracks) => tracks.filter((item) => item.key !== track.key))}
              highlighted={track.key === selected}
            />
          ) : null;
        })}
      </ul>
      {sounds.length > 0 && draft.tracks.length < options.limits.tracks_max ? (
        <div>
          <Label htmlFor={id}>{dict.audio.mix.add}</Label>
          <select
            id={id}
            value=""
            onChange={(event) => {
              const clip = sounds.find((sound) => sound.id === event.target.value);
              if (!clip) return;
              const track = newTrack(draft.tracks, clip, sounds);
              setTracks((tracks) => [...tracks, track]);
              onSelect(track.key);
            }}
            className={fieldClass}
          >
            <option value="">{dict.audio.mix.choose}</option>
            {sounds.map((sound) => (
              <option key={sound.id} value={sound.id}>
                {sound.title} · {clock(sound.duration_s)}
              </option>
            ))}
          </select>
        </div>
      ) : null}
    </>
  );
}
