"use client";

import { useState } from "react";
import { AudioLines, Film, FolderOpen, Mic, RotateCcw, Trash, type LucideIcon } from "lucide-react";
import { smallButtonClass } from "@/components/form";
import { useClock } from "@/features/audio/parts";
import { Player } from "@/features/audio/Player";
import { useByteFormat, useErrorMessage } from "@/features/models/useModelManager";
import { api } from "@/lib/api";
import { format, useI18n } from "@/lib/i18n";
import type { AudioClip } from "@/lib/types";

type ClipActions = {
  onAddToVideo: (clip: AudioClip) => void;
  onReuse: (clip: AudioClip) => void;
  onDeleted: () => void;
};

function IconButton({
  icon: Icon,
  label,
  disabled = false,
  onClick,
}: {
  icon: LucideIcon;
  label: string;
  disabled?: boolean;
  onClick: () => void;
}) {
  return (
    <button type="button" disabled={disabled} onClick={onClick} aria-label={label} title={label} className={smallButtonClass}>
      <Icon className="size-4" aria-hidden="true" />
    </button>
  );
}

function ClipCard({ clip, onAddToVideo, onReuse, onDeleted }: { clip: AudioClip } & ClipActions) {
  const { dict, formatDate } = useI18n();
  const t = dict.audio.library;
  const { bytes } = useByteFormat();
  const clock = useClock();
  const errorMessage = useErrorMessage();
  const [confirming, setConfirming] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const Icon = clip.kind === "voice" ? Mic : AudioLines;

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
    <li className="rounded-xl border border-line bg-ink-950/60 p-4">
      <h3 className="mb-3 flex items-center gap-2 text-sm font-medium text-white">
        <Icon className="size-4 shrink-0 text-amina-violet" aria-hidden="true" />
        <span className="truncate" title={clip.title}>
          {clip.title}
        </span>
      </h3>
      <Player clip={clip} />
      <p className="mt-3 text-xs text-zinc-500">
        {format(t.detail, {
          model: clip.model_name,
          size: bytes(clip.size_bytes),
          time: clock(clip.compute_s),
          date: formatDate(clip.created_at),
        })}
      </p>
      <div className="mt-3 flex flex-wrap gap-2">
        <button type="button" onClick={() => onAddToVideo(clip)} className={smallButtonClass}>
          <Film className="size-4" aria-hidden="true" />
          {t.addToVideo}
        </button>
        <IconButton icon={RotateCcw} label={t.reuse} onClick={() => onReuse(clip)} />
        <IconButton
          icon={FolderOpen}
          label={dict.generation.reveal}
          disabled={busy}
          onClick={() => run(() => api.audio.clips.reveal(clip.id))}
        />
        {confirming ? (
          <>
            <button
              type="button"
              disabled={busy}
              onClick={() =>
                run(async () => {
                  await api.audio.clips.remove(clip.id);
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
          <IconButton icon={Trash} label={dict.common.delete} disabled={busy} onClick={() => setConfirming(true)} />
        )}
      </div>
      {error ? <p className="mt-2 text-xs text-rose-300">{error}</p> : null}
    </li>
  );
}

export function ClipLibrary({ clips, ...actions }: { clips: AudioClip[] } & ClipActions) {
  const { dict } = useI18n();
  const t = dict.audio.library;
  return (
    <section className="rounded-2xl border border-line bg-ink-900/70 p-5">
      <h2 className="mb-4 text-sm font-semibold text-white">{t.title}</h2>
      {clips.length === 0 ? (
        <p className="rounded-xl border border-dashed border-white/15 p-6 text-center text-sm text-zinc-400">{t.empty}</p>
      ) : (
        <ul className="flex flex-col gap-3">
          {clips.map((clip) => (
            <ClipCard key={clip.id} clip={clip} {...actions} />
          ))}
        </ul>
      )}
    </section>
  );
}
