"use client";

import { useEffect, useRef, useState } from "react";
import { AudioLines, FileText, LoaderCircle, Plus, Trash } from "lucide-react";
import { ChipGroup, fieldClass, smallButtonClass } from "@/components/form";
import { Failure } from "@/features/audio/parts";
import { useErrorMessage } from "@/features/models/useModelManager";
import { newCue, toSpec, type ChangeDraft, type CueDraft, type MontageDraft } from "@/features/montage/montageState";
import type { MontagePlayer } from "@/features/montage/player";
import { api } from "@/lib/api";
import { format, useI18n } from "@/lib/i18n";
import type { MontageOptions, Subtitles } from "@/lib/types";

const STYLES = ["outline", "box", "yellow"] as const;
const SIZES = ["small", "medium", "large"] as const;
const POSITIONS = ["bottom", "middle", "top"] as const;
const MIN_CUE_S = 0.1;
const NEW_CUE_S = 2;

const hundredths = (value: number) => Math.round(value * 100) / 100;

/** Instant en secondes. La valeur tapée est appliquée en quittant le champ ou avec Entrée. */
function TimeField({ label, value, onCommit }: { label: string; value: number; onCommit: (value: number) => void }) {
  const [text, setText] = useState<string | null>(null);
  const commit = () => {
    const typed = Number((text ?? "").replace(",", "."));
    if (text !== null && text.trim() !== "" && Number.isFinite(typed)) onCommit(hundredths(Math.max(0, typed)));
    setText(null);
  };
  return (
    <label className="flex items-center gap-1.5 text-xs text-zinc-400">
      {label}
      <input
        type="text"
        inputMode="decimal"
        value={text ?? value.toFixed(2)}
        onChange={(event) => setText(event.target.value)}
        onBlur={commit}
        onKeyDown={(event) => event.key === "Enter" && commit()}
        className={`${fieldClass} w-18! px-2 py-1 text-xs tabular-nums`}
      />
    </label>
  );
}

function Cue({
  cue,
  index,
  selected,
  maxLength,
  player,
  patch,
  onSelect,
  onRemove,
}: {
  cue: CueDraft;
  index: number;
  selected: boolean;
  maxLength: number;
  player: MontagePlayer;
  patch: (changes: Partial<CueDraft>, group?: string) => void;
  onSelect: () => void;
  onRemove: () => void;
}) {
  const { dict } = useI18n();
  const t = dict.montage.subtitles;
  const row = useRef<HTMLLIElement>(null);
  useEffect(() => {
    if (selected) row.current?.scrollIntoView({ block: "nearest" });
  }, [selected]);
  const setStart = (start_s: number) => patch({ start_s, end_s: hundredths(Math.max(cue.end_s, start_s + MIN_CUE_S)) });
  const setEnd = (end_s: number) => patch({ end_s: hundredths(Math.max(end_s, cue.start_s + MIN_CUE_S)) });
  const here = () => hundredths(player.getState().position);
  return (
    <li ref={row} className={`rounded-lg border p-2 ${selected ? "border-amina-violet/60" : "border-line"} bg-ink-950/60`}>
      <textarea
        value={cue.text}
        rows={2}
        maxLength={maxLength}
        aria-label={format(t.cueText, { n: index + 1 })}
        onFocus={() => {
          if (selected) return;
          onSelect();
          player.seek(cue.start_s);
        }}
        onChange={(event) => patch({ text: event.target.value }, `cue:${cue.key}`)}
        className={`${fieldClass} resize-y py-1.5`}
      />
      <div className="mt-2 flex flex-wrap items-center gap-2">
        <TimeField label={t.from} value={cue.start_s} onCommit={setStart} />
        <TimeField label={t.to} value={cue.end_s} onCommit={setEnd} />
        {selected ? (
          <>
            <button type="button" onClick={() => setStart(here())} className={`${smallButtonClass} px-2 py-1 text-xs`}>
              {t.startHere}
            </button>
            <button type="button" onClick={() => setEnd(here())} className={`${smallButtonClass} px-2 py-1 text-xs`}>
              {t.endHere}
            </button>
          </>
        ) : null}
        <button
          type="button"
          onClick={onRemove}
          aria-label={format(t.remove, { n: index + 1 })}
          className="ml-auto rounded-md p-1.5 text-zinc-400 hover:bg-white/10 hover:text-white"
        >
          <Trash className="size-4" aria-hidden="true" />
        </button>
      </div>
    </li>
  );
}

export function SubtitlesTab({
  draft,
  change,
  options,
  duration,
  player,
  selected,
  onSelect,
  save,
}: {
  draft: MontageDraft;
  change: ChangeDraft;
  options: MontageOptions;
  duration: number;
  player: MontagePlayer;
  selected: string | null;
  onSelect: (key: string | null) => void;
  /** Enregistre le montage et renvoie son identifiant, ou null en cas d'échec. */
  save: () => Promise<string | null>;
}) {
  const { dict } = useI18n();
  const t = dict.montage.subtitles;
  const errorMessage = useErrorMessage();
  const [busy, setBusy] = useState<"voices" | "srt" | null>(null);
  const [confirming, setConfirming] = useState(false);
  const [message, setMessage] = useState<{ kind: "done" | "none" | "error"; text: string } | null>(null);
  const { subtitles } = draft;
  const full = subtitles.cues.length >= options.limits.cues_max;

  const set = (changes: Partial<Omit<Subtitles, "cues">>) => change((previous) => ({ ...previous, subtitles: { ...previous.subtitles, ...changes } }));
  const setCues = (update: (cues: CueDraft[]) => CueDraft[], group?: string) =>
    change((previous) => ({ ...previous, subtitles: { ...previous.subtitles, cues: update(previous.subtitles.cues) } }), group);

  const run = async (kind: "voices" | "srt", action: () => Promise<{ kind: "done" | "none"; text: string } | null>) => {
    setBusy(kind);
    setMessage(null);
    setConfirming(false);
    try {
      setMessage(await action());
    } catch (cause) {
      setMessage({ kind: "error", text: errorMessage(cause) });
    } finally {
      setBusy(null);
    }
  };
  const fromVoices = () =>
    run("voices", async () => {
      const { cues } = await api.montage.suggestSubtitles(toSpec(draft));
      if (cues.length === 0) return { kind: "none", text: t.noVoice };
      setCues(() => cues.map((cue) => newCue(cue.start_s, cue.end_s, cue.text)));
      return { kind: "done", text: format(t.created, { count: cues.length }) };
    });
  const exportSrt = () =>
    run("srt", async () => {
      const id = await save();
      if (id === null) return null;
      return { kind: "done", text: format(t.exported, { filename: (await api.montage.exportSrt(id)).filename }) };
    });
  const add = () => {
    const start = hundredths(Math.min(player.getState().position, Math.max(0, duration - MIN_CUE_S)));
    const cue = newCue(start, hundredths(Math.max(start + MIN_CUE_S, Math.min(start + NEW_CUE_S, duration))), "");
    setCues((cues) => [...cues, cue].sort((a, b) => a.start_s - b.start_s));
    onSelect(cue.key);
  };

  return (
    <>
      <div className="flex flex-wrap items-center gap-2">
        <button
          type="button"
          disabled={busy !== null || duration === 0}
          onClick={() => (subtitles.cues.length > 0 ? setConfirming(true) : void fromVoices())}
          className={smallButtonClass}
        >
          {busy === "voices" ? <LoaderCircle className="size-4 animate-spin" aria-hidden="true" /> : <AudioLines className="size-4" aria-hidden="true" />}
          {t.fromVoices}
        </button>
        <button type="button" disabled={full || duration === 0} onClick={add} className={smallButtonClass}>
          <Plus className="size-4" aria-hidden="true" />
          {t.add}
        </button>
      </div>
      {confirming ? (
        <div className="flex flex-wrap items-center gap-2 rounded-lg border border-amber-400/30 bg-amber-400/10 px-3 py-2 text-sm text-amber-100">
          <span>{format(t.replace, { count: subtitles.cues.length })}</span>
          <button type="button" onClick={() => void fromVoices()} className={`${smallButtonClass} text-amber-50`}>
            {t.replaceConfirm}
          </button>
          <button type="button" onClick={() => setConfirming(false)} className="px-2 text-sm text-zinc-300 hover:text-white">
            {dict.common.cancel}
          </button>
        </div>
      ) : null}
      {message?.kind === "error" ? (
        <Failure message={message.text} />
      ) : message ? (
        <p role="status" className={`text-sm ${message.kind === "done" ? "break-words text-emerald-200" : "text-zinc-400"}`}>
          {message.text}
        </p>
      ) : null}

      {subtitles.cues.length === 0 ? (
        <p className="text-sm text-zinc-400">{t.empty}</p>
      ) : (
        <ol className="flex max-h-96 flex-col gap-2 overflow-y-auto pr-1">
          {subtitles.cues.map((cue, index) => (
            <Cue
              key={cue.key}
              cue={cue}
              index={index}
              selected={cue.key === selected}
              maxLength={options.limits.cue_text_max}
              player={player}
              patch={(changes, group) => setCues((cues) => cues.map((item) => (item.key === cue.key ? { ...item, ...changes } : item)), group)}
              onSelect={() => onSelect(cue.key)}
              onRemove={() => setCues((cues) => cues.filter((item) => item.key !== cue.key))}
            />
          ))}
        </ol>
      )}

      <label className="flex w-fit items-center gap-2 text-sm text-zinc-300">
        <input type="checkbox" checked={subtitles.burned} onChange={(event) => set({ burned: event.target.checked })} className="accent-amina-violet" />
        {t.burned}
      </label>
      {subtitles.burned ? (
        <>
          <ChipGroup label={t.style} value={subtitles.style} options={STYLES} labels={t.styles} onChange={(style) => set({ style })} />
          <ChipGroup label={t.size} value={subtitles.size} options={SIZES} labels={t.sizes} onChange={(size) => set({ size })} />
          <ChipGroup label={t.position} value={subtitles.position} options={POSITIONS} labels={t.positions} onChange={(position) => set({ position })} />
        </>
      ) : null}
      <div>
        <button type="button" disabled={busy !== null || !subtitles.cues.some((cue) => cue.text.trim())} onClick={exportSrt} className={smallButtonClass}>
          {busy === "srt" ? <LoaderCircle className="size-4 animate-spin" aria-hidden="true" /> : <FileText className="size-4" aria-hidden="true" />}
          {t.exportSrt}
        </button>
        <p className="mt-2 text-xs text-zinc-500">{t.srtHint}</p>
      </div>
    </>
  );
}
