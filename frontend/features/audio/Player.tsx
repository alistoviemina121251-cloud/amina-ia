"use client";

import { useRef, useState } from "react";
import { Pause, Play } from "lucide-react";
import { useClock } from "@/features/audio/parts";
import { api } from "@/lib/api";
import { format, useI18n } from "@/lib/i18n";
import type { AudioClip } from "@/lib/types";

/** Forme d'onde mesurée sur le fichier. `progress` (0 à 1) colore la partie déjà lue. */
export function Waveform({ peaks, progress = 0, className = "" }: { peaks: number[]; progress?: number; className?: string }) {
  const loudest = Math.max(0.05, ...peaks);
  return (
    <svg viewBox={`0 0 ${peaks.length} 100`} preserveAspectRatio="none" className={className} aria-hidden="true">
      {peaks.map((peak, index) => {
        const height = Math.max(3, (peak / loudest) * 96);
        return (
          <rect
            key={index}
            x={index + 0.15}
            y={50 - height / 2}
            width={0.7}
            height={height}
            className={(index + 0.5) / peaks.length <= progress ? "fill-amina-violet" : "fill-zinc-600"}
          />
        );
      })}
    </svg>
  );
}

/** Phrases réellement lues, avec leur position mesurée. Un clic lit à partir de là. */
function Passages({ clip, position, onPlayFrom }: { clip: AudioClip; position: number; onPlayFrom: (seconds: number) => void }) {
  const { dict } = useI18n();
  const clock = useClock();
  return (
    <details className="mt-3">
      <summary className="cursor-pointer text-xs text-zinc-400">
        {format(dict.audio.library.passages, { count: clip.segments.length })}
      </summary>
      <ol className="mt-2 flex flex-col gap-1">
        {clip.segments.map((segment) => {
          const current = position > 0 && position >= segment.start_s && position < segment.end_s;
          return (
            <li key={segment.start_s}>
              <button
                type="button"
                onClick={() => onPlayFrom(segment.start_s)}
                className={`w-full rounded-md px-2 py-1 text-left text-xs hover:bg-white/5 ${
                  current ? "bg-amina-violet/15 text-white" : "text-zinc-400"
                }`}
              >
                <span className="mr-2 tabular-nums text-zinc-500">{clock(segment.start_s)}</span>
                <span className="font-medium text-zinc-300">{segment.voice}</span> {segment.text}
              </button>
            </li>
          );
        })}
      </ol>
    </details>
  );
}

/** Lecteur d'un son : la forme d'onde sert à avancer dans la lecture. Un seul son joue à la fois. */
export function Player({ clip }: { clip: AudioClip }) {
  const { dict } = useI18n();
  const t = dict.audio.library;
  const clock = useClock();
  const audio = useRef<HTMLAudioElement>(null);
  const [playing, setPlaying] = useState(false);
  const [position, setPosition] = useState(0);
  const [failed, setFailed] = useState(false);

  const play = () => {
    for (const other of document.querySelectorAll<HTMLMediaElement>("audio, video")) if (other !== audio.current) other.pause();
    audio.current?.play().catch((error: unknown) => {
      // Une pause demandée pendant le chargement n'est pas une panne.
      if (!(error instanceof DOMException && error.name === "AbortError")) setFailed(true);
    });
  };
  const seek = (seconds: number) => {
    if (!audio.current) return;
    audio.current.currentTime = seconds;
    setPosition(seconds);
  };
  const playFrom = (seconds: number) => {
    seek(seconds);
    play();
  };

  return (
    <>
      <div className="flex items-center gap-3">
        <button
          type="button"
          onClick={() => (playing ? audio.current?.pause() : play())}
          aria-label={format(playing ? t.pause : t.play, { title: clip.title })}
          className="grid size-10 shrink-0 place-items-center rounded-full bg-amina-violet/25 text-white ring-1 ring-amina-violet/50 hover:bg-amina-violet/40"
        >
          {playing ? <Pause className="size-4" aria-hidden="true" /> : <Play className="size-4 translate-x-px" aria-hidden="true" />}
        </button>
        <div className="relative h-10 min-w-0 flex-1 rounded-md has-focus-visible:ring-2 has-focus-visible:ring-amina-violet/60">
          <Waveform peaks={clip.peaks} progress={position / clip.duration_s} className="size-full" />
          <input
            type="range"
            min={0}
            max={clip.duration_s}
            step={0.05}
            value={Math.min(position, clip.duration_s)}
            aria-label={format(t.position, { title: clip.title })}
            aria-valuetext={clock(position)}
            onChange={(event) => seek(Number(event.target.value))}
            className="absolute inset-0 size-full cursor-pointer opacity-0"
          />
        </div>
        <span className="min-w-12 shrink-0 text-right text-xs tabular-nums text-zinc-400">
          {clock(playing || position > 0 ? position : clip.duration_s)}
        </span>
        <audio
          ref={audio}
          src={api.audio.clips.fileUrl(clip.id)}
          preload="metadata"
          onPlay={() => setPlaying(true)}
          onPause={() => setPlaying(false)}
          onTimeUpdate={(event) => setPosition(event.currentTarget.currentTime)}
          onEnded={() => setPosition(0)}
          onError={() => setFailed(true)}
        />
      </div>
      {failed ? <p className="mt-2 text-xs text-rose-300">{t.playError}</p> : null}
      {clip.segments.length > 1 ? <Passages clip={clip} position={position} onPlayFrom={playFrom} /> : null}
    </>
  );
}
