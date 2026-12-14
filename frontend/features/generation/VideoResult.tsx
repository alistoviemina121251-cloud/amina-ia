"use client";

import { useState } from "react";
import Link from "next/link";
import { Film, FolderOpen, Mountain, Music, Trash } from "lucide-react";
import { useByteFormat, useErrorMessage } from "@/features/models/useModelManager";
import { api } from "@/lib/api";
import { format, useI18n } from "@/lib/i18n";
import type { Video } from "@/lib/types";

const buttonClass =
  "inline-flex items-center gap-1.5 rounded-lg border border-line px-3 py-1.5 text-sm text-zinc-300 hover:text-white disabled:opacity-50";

export const videoTitle = (video: Video) => video.title || video.request?.prompt || video.model_name;

/** Lecteur, paramètres exacts et actions d'une vidéo produite. */
export function VideoResult({ video, onDeleted, showPrompt = false }: { video: Video; onDeleted: () => void; showPrompt?: boolean }) {
  const { dict, formatNumber, formatDate } = useI18n();
  const t = dict.generation;
  const { bytes, duration } = useByteFormat();
  const errorMessage = useErrorMessage();
  const title = videoTitle(video);
  const origin = video.montage ? dict.montage.videoCard.origin : video.source === "blender" ? dict.threeD.render.origin : t.videoOrigin;
  const [confirming, setConfirming] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const run = async (action: () => Promise<void>) => {
    setBusy(true);
    setError(null);
    try {
      await action();
    } catch (cause) {
      setError(errorMessage(cause));
    } finally {
      setBusy(false);
      setConfirming(false);
    }
  };

  return (
    <div className="flex w-full flex-col gap-3">
      <video
        key={video.id}
        src={api.videos.fileUrl(video.id)}
        controls
        loop
        playsInline
        preload="metadata"
        aria-label={title}
        className="mx-auto max-h-[26rem] w-full rounded-xl bg-black object-contain"
        style={{ aspectRatio: `${video.width} / ${video.height}`, maxWidth: video.height > video.width ? "14.6rem" : undefined }}
      />
      {showPrompt ? <p className="line-clamp-2 text-sm text-zinc-300">{title}</p> : null}
      <p className="text-xs text-zinc-400">
        {format(t.videoDetail, {
          width: video.width,
          height: video.height,
          duration: formatNumber(video.frames / video.fps),
          size: bytes(video.size_bytes),
        })}
      </p>
      <p className="text-xs text-zinc-500">
        {format(video.sound ? dict.audio.videoCard.origin : origin, {
          model: video.model_name,
          steps: video.steps,
          clips: video.montage?.clips ?? 0,
          seed: video.seed ?? "—",
          quality: video.quality ? dict.threeD.scenes.qualities[video.quality].toLowerCase() : "—",
          time: duration(video.generation_s),
          date: formatDate(video.created_at),
        })}
      </p>
      {video.sound ? (
        <p className="text-xs text-zinc-400">
          {format(dict.audio.videoCard.tracks, { titles: video.sound.tracks.map((track) => track.title).join(", ") })}
        </p>
      ) : null}
      <div className="flex flex-wrap items-center gap-2">
        {video.sound || !video.has_audio ? (
          <Link href={`/voice?tab=mix&video=${encodeURIComponent(video.id)}`} className={buttonClass}>
            <Music className="size-4" aria-hidden="true" />
            {video.sound ? dict.audio.videoCard.edit : dict.audio.videoCard.add}
          </Link>
        ) : null}
        {showPrompt || !video.montage ? (
          <Link
            href={video.montage ? `/editor?montage=${encodeURIComponent(video.montage.montage_id)}` : `/editor?montage=new&video=${encodeURIComponent(video.id)}`}
            className={buttonClass}
          >
            <Film className="size-4" aria-hidden="true" />
            {video.montage ? dict.montage.videoCard.edit : dict.montage.videoCard.use}
          </Link>
        ) : null}
        <button type="button" disabled={busy} onClick={() => run(() => api.videos.reveal(video.id))} className={buttonClass}>
          <FolderOpen className="size-4" aria-hidden="true" />
          {t.reveal}
        </button>
        {showPrompt && video.scene_id ? (
          <Link href={`/scenes?scene=${encodeURIComponent(video.scene_id)}`} className={buttonClass}>
            <Mountain className="size-4" aria-hidden="true" />
            {dict.threeD.render.openScene}
          </Link>
        ) : null}
        {confirming ? (
          <>
            <button
              type="button"
              disabled={busy}
              onClick={() =>
                run(async () => {
                  await api.videos.remove(video.id);
                  onDeleted();
                })
              }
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
          <button type="button" disabled={busy} onClick={() => setConfirming(true)} className={buttonClass}>
            <Trash className="size-4" aria-hidden="true" />
            {dict.common.delete}
          </button>
        )}
      </div>
      {error ? <p className="text-xs text-rose-300">{error}</p> : null}
    </div>
  );
}
