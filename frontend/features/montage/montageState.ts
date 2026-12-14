"use client";

import { useCallback, useState } from "react";
import type { TrackDraft } from "@/features/audio/drafts";
import { extractOf, videoSeconds, type PlacedClip } from "@/features/montage/timeline";
import type { MontageClip, MontageSpec, SubtitleCue, Subtitles, Video } from "@/lib/types";

/** Montage en cours de modification. `key` identifie une ligne à l'écran, même après un déplacement ou un retrait. */
export type ClipDraft = MontageClip & { key: string };
export type CueDraft = SubtitleCue & { key: string };
export type MontageDraft = Omit<MontageSpec, "clips" | "tracks" | "subtitles"> & {
  clips: ClipDraft[];
  tracks: TrackDraft[];
  subtitles: Omit<Subtitles, "cues"> & { cues: CueDraft[] };
};

/** Plus court extrait qu'on peut garder. */
export const MIN_EXTRACT_S = 0.1;

const withKey = <T extends object>(item: T): T & { key: string } => ({ ...item, key: crypto.randomUUID() });
const withoutKey = <T extends { key: string }>(item: T): Omit<T, "key"> =>
  Object.fromEntries(Object.entries(item).filter(([name]) => name !== "key")) as Omit<T, "key">;

export const toDraft = (spec: MontageSpec): MontageDraft => ({
  ...spec,
  clips: spec.clips.map(withKey),
  tracks: spec.tracks.map(withKey),
  subtitles: { ...spec.subtitles, cues: spec.subtitles.cues.map(withKey) },
});

export const toSpec = (draft: MontageDraft): MontageSpec => ({
  ...draft,
  clips: draft.clips.map(withoutKey),
  tracks: draft.tracks.map(withoutKey),
  subtitles: { ...draft.subtitles, cues: draft.subtitles.cues.map(withoutKey) },
});

export const newClip = (videoId: string): ClipDraft =>
  withKey({ video_id: videoId, start_s: 0, end_s: null, fit: "blur", focus: 0.5, volume: 1, transition: "cut", transition_s: 0.5 });

export const newCue = (start_s: number, end_s: number, text: string): CueDraft => withKey({ start_s, end_s, text });

export const emptyMontage = (): MontageSpec => ({
  aspect_ratio: "16:9",
  resolution: "720p",
  fps: 24,
  clips: [],
  tracks: [],
  subtitles: { burned: true, style: "outline", size: "medium", position: "bottom", cues: [] },
  opening_s: 0,
  closing_s: 0,
});

/** Montage commencé à partir d'une vidéo : il prend son format et sa taille. */
export function montageFrom(video: Video): MontageSpec {
  const ratio = video.width / video.height;
  const side = Math.min(video.width, video.height);
  return {
    ...emptyMontage(),
    aspect_ratio: ratio > 1.2 ? "16:9" : ratio < 0.8 ? "9:16" : "1:1",
    resolution: side >= 1000 ? "1080p" : side >= 700 ? "720p" : "480p",
    clips: [withoutKey(newClip(video.id))],
  };
}

/** Clip affiché à cet instant : pendant une transition, celui qui arrive. */
export const clipAt = (placed: PlacedClip<ClipDraft>[], position: number, fps: number): PlacedClip<ClipDraft> | null =>
  placed.findLast((item) => position >= item.first / fps) ?? null;

/** Coupe un clip en deux à cet instant du montage. Null si l'une des deux parties serait trop courte. */
export function splitAt(draft: MontageDraft, placed: PlacedClip<ClipDraft>[], position: number): MontageDraft | null {
  const target = clipAt(placed, position, draft.fps);
  if (!target) return null;
  const [start, end] = extractOf(target.clip, target.video);
  const at = Math.round((start + position - target.first / draft.fps) * 100) / 100;
  if (at - start < MIN_EXTRACT_S || end - at < MIN_EXTRACT_S) return null;
  const before: ClipDraft = { ...target.clip, end_s: at, transition: "cut" };
  const after = withKey({ ...withoutKey(target.clip), start_s: at });
  return { ...draft, clips: draft.clips.flatMap((clip) => (clip.key === target.clip.key ? [before, after] : [clip])) };
}

/** Change l'extrait d'un clip en gardant un début avant la fin. Une fin au bout de la vidéo redevient « jusqu'à la fin ». */
export function trimmed(clip: ClipDraft, video: Video, edge: "start" | "end", value: number): Partial<ClipDraft> {
  const total = videoSeconds(video);
  const [start, end] = extractOf(clip, video);
  if (edge === "start") return { start_s: Math.max(0, Math.min(value, end - MIN_EXTRACT_S)) };
  const next = Math.max(start + MIN_EXTRACT_S, value);
  return { end_s: next >= total - 0.005 ? null : next };
}

export function moved<T>(items: T[], index: number, offset: number): T[] {
  const next = [...items];
  next.splice(index + offset, 0, ...next.splice(index, 1));
  return next;
}

type History = { past: MontageDraft[]; present: MontageDraft; future: MontageDraft[]; group: string; at: number };
const HISTORY_MAX = 100;
const GROUP_MS = 800;

/**
 * Montage avec annulation. Les modifications rapprochées du même réglage (`group`, un curseur qu'on fait glisser ou un
 * texte qu'on tape) ne font qu'une étape.
 */
export function useDraft(initial: MontageSpec) {
  const [history, setHistory] = useState<History>(() => ({ past: [], present: toDraft(initial), future: [], group: "", at: 0 }));

  const change = useCallback((update: (draft: MontageDraft) => MontageDraft, group = "") => {
    const at = performance.now();
    setHistory((previous) => {
      const present = update(previous.present);
      if (present === previous.present) return previous;
      const joined = group !== "" && group === previous.group && at - previous.at < GROUP_MS;
      const past = joined ? previous.past : [...previous.past, previous.present].slice(-HISTORY_MAX);
      return { past, present, future: [], group, at };
    });
  }, []);
  const undo = useCallback(
    () =>
      setHistory((previous) => {
        const present = previous.past.at(-1);
        if (!present) return previous;
        return { past: previous.past.slice(0, -1), present, future: [previous.present, ...previous.future], group: "", at: 0 };
      }),
    [],
  );
  const redo = useCallback(
    () =>
      setHistory((previous) => {
        const [present, ...future] = previous.future;
        if (!present) return previous;
        return { past: [...previous.past, previous.present], present, future, group: "", at: 0 };
      }),
    [],
  );
  return { draft: history.present, change, undo, redo, canUndo: history.past.length > 0, canRedo: history.future.length > 0 };
}

export type ChangeDraft = ReturnType<typeof useDraft>["change"];
