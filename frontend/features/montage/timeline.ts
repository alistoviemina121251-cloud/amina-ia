import type { ClipFit, MontageClip, SubtitleCue, Video } from "@/lib/types";

/**
 * Ligne de temps du montage, en images. Même calcul que le moteur (`backend/app/montage/timeline.py`) : l'aperçu montre
 * donc exactement ce qui sera exporté. `backend/tests/test_montage_parity.py` compare les deux. Aucune dépendance ici.
 */

const SAME_SHAPE = 0.05;

/** Mise en forme des sous-titres, en part de l'image. Mêmes valeurs que `backend/app/montage/subtitles.py`. */
export const SUBTITLE_LAYOUT = {
  sizes: { small: 0.052, medium: 0.066, large: 0.085 },
  sideMargin: 0.05,
  edgeMargin: 0.06,
  edgeMarginVertical: 0.12,
  outline: 0.07,
  boxPadding: 0.22,
  boxOpacity: 0.6,
} as const;

export type PlacedClip<Clip extends MontageClip = MontageClip> = {
  clip: Clip;
  video: Video;
  /** Position du clip dans le montage, dans sa liste d'origine. */
  index: number;
  /** Début de l'extrait dans la vidéo, en secondes. */
  sourceStart: number;
  first: number;
  frames: number;
  /** Images partagées avec le clip suivant, pendant la transition. */
  shared: number;
  fit: ClipFit;
};

export const videoSeconds = (video: Video) => video.frames / video.fps;

/** Début et fin de l'extrait, ramenés dans la vidéo. */
export function extractOf(clip: MontageClip, video: Video): [number, number] {
  const total = videoSeconds(video);
  const end = clip.end_s === null ? total : Math.min(clip.end_s, total);
  return [Math.min(clip.start_s, end), end];
}

export function effectiveFit(clip: MontageClip, video: Video, width: number, height: number): ClipFit {
  const ratio = video.width / video.height / (width / height);
  return clip.fit === "blur" && Math.abs(ratio - 1) < SAME_SHAPE ? "cover" : clip.fit;
}

/** Place les clips l'un après l'autre. Une transition prend au plus la moitié de chacun des deux clips. */
export function place<Clip extends MontageClip>(
  clips: readonly Clip[],
  videos: ReadonlyMap<string, Video>,
  fps: number,
  width: number,
  height: number,
): PlacedClip<Clip>[] {
  const found = clips.flatMap((clip, index) => {
    const video = videos.get(clip.video_id);
    if (!video) return [];
    const [start, end] = extractOf(clip, video);
    return [{ clip, video, index, sourceStart: start, frames: Math.max(1, Math.round((end - start) * fps)) }];
  });
  let first = 0;
  return found.map((item, position) => {
    const next = found[position + 1];
    const shared =
      next && item.clip.transition !== "cut"
        ? Math.min(Math.round(item.clip.transition_s * fps), Math.floor(item.frames / 2), Math.floor(next.frames / 2))
        : 0;
    const placed = { ...item, first, shared, fit: effectiveFit(item.clip, item.video, width, height) };
    first += item.frames - shared;
    return placed;
  });
}

export function totalFrames(placed: readonly PlacedClip[]): number {
  const last = placed.at(-1);
  return last ? last.first + last.frames : 0;
}

/** Un seul sous-titre à la fois : le suivant remplace le précédent. Les textes vides sont ignorés. */
export function visibleCues<Cue extends SubtitleCue>(cues: readonly Cue[]): Cue[] {
  const ordered = cues.filter((cue) => cue.text.trim()).sort((a, b) => a.start_s - b.start_s);
  return ordered
    .map((cue, index) => ({ ...cue, text: cue.text.trim(), end_s: Math.min(cue.end_s, ordered[index + 1]?.start_s ?? Infinity) }))
    .filter((cue) => cue.end_s > cue.start_s);
}
