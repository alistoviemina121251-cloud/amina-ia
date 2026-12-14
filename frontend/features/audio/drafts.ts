import type { AudioClip, AudioOptions, Fit, MixTrack, SoundRequest, Video, VoiceLanguageId, VoiceRequest } from "@/lib/types";

/** Formulaires du Voice Studio. `key` identifie une ligne à l'écran, même après un retrait. */

export type VoiceLineDraft = { key: string; voice: string; text: string };
export type VoiceDraft = Omit<VoiceRequest, "lines"> & { lines: VoiceLineDraft[] };
export type SoundDraft = SoundRequest;
export type TrackDraft = MixTrack & { key: string };
export type MixDraft = { videoId: string | null; tracks: TrackDraft[]; fit: Fit };

const newKey = () => crypto.randomUUID();

export function emptyLine(options: AudioOptions, language: VoiceLanguageId, after?: string): VoiceLineDraft {
  const voices = options.languages.find((item) => item.id === language)?.voices ?? [];
  const index = voices.findIndex((voice) => voice.id === after);
  return { key: newKey(), voice: voices[(index + 1) % voices.length]?.id ?? "", text: "" };
}

export function emptyVoiceDraft(options: AudioOptions, language: VoiceLanguageId): VoiceDraft {
  return { title: "", language, lines: [emptyLine(options, language)], pause_s: 0.5, speed: 1, seed: null };
}

export function voiceDraftFrom(request: VoiceRequest): VoiceDraft {
  return { ...request, lines: request.lines.map((line) => ({ ...line, key: newKey() })) };
}

/** Change de langue en gardant les textes. Une voix absente de la nouvelle langue est remplacée par la première. */
export function withLanguage(draft: VoiceDraft, options: AudioOptions, language: VoiceLanguageId): VoiceDraft {
  const voices = options.languages.find((item) => item.id === language)?.voices ?? [];
  const known = new Set(voices.map((voice) => voice.id));
  return {
    ...draft,
    language,
    lines: draft.lines.map((line) => (known.has(line.voice) ? line : { ...line, voice: voices[0]?.id ?? "" })),
  };
}

export const emptySoundDraft: SoundDraft = { title: "", prompt: "", duration_s: 8, seed: null };
export const emptyMixDraft: MixDraft = { videoId: null, tracks: [], fit: "video" };

/** Réglages de départ d'un son ajouté : une voix se place après la voix précédente, un bruitage au début et moins fort. */
export function newTrack(tracks: TrackDraft[], clip: AudioClip, clips: AudioClip[]): TrackDraft {
  const voiceEnds = tracks.map((track) => {
    const placed = clips.find((item) => item.id === track.audio_id);
    return placed?.kind === "voice" ? track.start_s + placed.duration_s : 0;
  });
  const start = clip.kind === "voice" ? Math.max(0, ...voiceEnds) : 0;
  return {
    key: newKey(),
    audio_id: clip.id,
    start_s: start > 0 ? Math.round((start + 0.5) * 10) / 10 : 0,
    volume: clip.kind === "voice" ? 1 : 0.5,
    loop: false,
    fade_in_s: 0,
    fade_out_s: 0,
  };
}

export const withClip = (draft: MixDraft, clip: AudioClip, clips: AudioClip[]): MixDraft => ({
  ...draft,
  tracks: [...draft.tracks, newTrack(draft.tracks, clip, clips)],
});

/** Ouvre une vidéo : telle quelle, ou avec les sons déjà ajoutés si c'est une version sonorisée. */
export function mixDraftFor(video: Video, clips: AudioClip[]): MixDraft {
  if (!video.sound) return { videoId: video.id, tracks: [], fit: "video" };
  const available = new Set(clips.map((clip) => clip.id));
  return {
    videoId: video.sound.source_video_id,
    fit: video.sound.fit,
    tracks: video.sound.tracks
      .filter((track) => available.has(track.audio_id))
      .map(({ audio_id, start_s, volume, loop, fade_in_s, fade_out_s }) => ({
        key: newKey(),
        audio_id,
        start_s,
        volume,
        loop,
        fade_in_s,
        fade_out_s,
      })),
  };
}
