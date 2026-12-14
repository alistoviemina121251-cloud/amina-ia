"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import { useSearchParams } from "next/navigation";
import { AudioLines, Film, Mic, type LucideIcon } from "lucide-react";
import { StudioHeader } from "@/components/library";
import { ErrorPanel, LoadingPanel, OfflineNotice } from "@/components/OfflineNotice";
import { isWorking, useAudioJob } from "@/features/audio/AudioJobContext";
import { AudioProgress } from "@/features/audio/AudioProgress";
import { ClipLibrary } from "@/features/audio/ClipLibrary";
import {
  emptyMixDraft,
  emptySoundDraft,
  emptyVoiceDraft,
  mixDraftFor,
  voiceDraftFrom,
  withClip,
  type MixDraft,
} from "@/features/audio/drafts";
import { MixPanel } from "@/features/audio/MixPanel";
import { SoundPanel } from "@/features/audio/SoundPanel";
import { VoicePanel } from "@/features/audio/VoicePanel";
import { MissingComponent } from "@/features/components/ComponentList";
import { useDocumentTitle } from "@/hooks/useDocumentTitle";
import { api, ApiError } from "@/lib/api";
import { format, useI18n } from "@/lib/i18n";
import type { AudioClip, AudioOptions, Video } from "@/lib/types";

type Tab = "voice" | "sound" | "mix";
const TABS: { id: Tab; icon: LucideIcon }[] = [
  { id: "voice", icon: Mic },
  { id: "sound", icon: AudioLines },
  { id: "mix", icon: Film },
];

type StudioData = { options: AudioOptions; clips: AudioClip[]; videos: Video[] };
type State = { status: "loading" } | { status: "offline" } | { status: "error"; message: string } | { status: "ready"; data: StudioData };

const openTab = (tab: Tab) => window.history.replaceState(null, "", `?tab=${tab}`);

/** Voix, bruitages et sons des vidéos. `?tab=mix&video=<id>` ouvre une vidéo à sonoriser. */
export function VoiceStudioView() {
  const { dict } = useI18n();
  const t = dict.audio;
  useDocumentTitle(t.title);
  const { job } = useAudioJob();
  const [state, setState] = useState<State>({ status: "loading" });
  const [version, setVersion] = useState(0);
  const reload = useCallback(() => setVersion((value) => value + 1), []);
  const finishedId = job && !isWorking(job) ? job.id : null;

  // Un nouveau résultat change la bibliothèque, les vidéos et la mémoire libre.
  useEffect(() => {
    let cancelled = false;
    Promise.all([api.audio.options(), api.audio.clips.list(), api.videos.list()])
      .then(([options, clips, videos]) => !cancelled && setState({ status: "ready", data: { options, clips, videos } }))
      .catch((error: unknown) => {
        if (cancelled) return;
        if (error instanceof ApiError && error.kind === "offline") setState({ status: "offline" });
        else setState({ status: "error", message: error instanceof Error ? error.message : String(error) });
      });
    return () => {
      cancelled = true;
    };
  }, [version, finishedId]);

  return (
    <div className="mx-auto flex max-w-7xl flex-col gap-6">
      <StudioHeader icon={Mic} title={t.title} subtitle={t.subtitle} />
      {state.status === "loading" ? <LoadingPanel label={dict.common.loading} /> : null}
      {state.status === "offline" ? <OfflineNotice onRetry={reload} /> : null}
      {state.status === "error" ? <ErrorPanel message={state.message} /> : null}
      {state.status === "ready" ? <Studio data={state.data} reload={reload} /> : null}
    </div>
  );
}

function Studio({ data, reload }: { data: StudioData; reload: () => void }) {
  const { dict, locale } = useI18n();
  const t = dict.audio;
  const { options, clips, videos } = data;
  const params = useSearchParams();
  const requestedTab = params.get("tab");
  const requestedVideo = params.get("video");
  const tab: Tab = requestedTab === "sound" || requestedTab === "mix" ? requestedTab : "voice";
  const top = useRef<HTMLDivElement>(null);

  const [voice, setVoice] = useState(() => emptyVoiceDraft(options, locale));
  const [sound, setSound] = useState(emptySoundDraft);
  const [mix, setMix] = useState(emptyMixDraft);
  const [mixWarning, setMixWarning] = useState<string | null>(null);

  // Vidéo demandée par l'adresse (bouton « Ajouter du son » d'une carte) : appliquée une seule fois.
  const [applied, setApplied] = useState<string | null>(null);
  if (requestedVideo !== applied) {
    const video = videos.find((item) => item.id === requestedVideo);
    if (requestedVideo === null || video) setApplied(requestedVideo);
    if (video) {
      const draft = mixDraftFor(video, clips);
      const lost = (video.sound?.tracks.length ?? 0) - draft.tracks.length;
      const sourceLost = !videos.some((item) => item.id === draft.videoId);
      setMix(draft);
      setMixWarning(sourceLost ? t.mix.sourceMissing : lost > 0 ? format(t.mix.clipsMissing, { count: lost }) : null);
    }
  }

  const changeMix = (draft: MixDraft) => {
    setMix(draft);
    if (draft.videoId !== mix.videoId) {
      setMixWarning(null);
      openTab("mix");
    }
  };

  const showForm = (next: Tab) => {
    openTab(next);
    top.current?.scrollIntoView({ behavior: "smooth", block: "start" });
  };

  const reuse = (clip: AudioClip) => {
    if (clip.voice_request) setVoice(voiceDraftFrom(clip.voice_request));
    if (clip.sound_request) setSound(clip.sound_request);
    showForm(clip.kind);
  };

  const addToVideo = (clip: AudioClip) => {
    setMix((draft) => (draft.tracks.length < options.limits.tracks_max ? withClip(draft, clip, clips) : draft));
    showForm("mix");
  };

  return (
    <>
      {options.voice_program === null ? (
        <MissingComponent id="voice" title={t.missingVoice.title} help={t.missingVoice.help} onInstalled={reload} />
      ) : null}
      {tab === "mix" && !options.media_ready ? (
        <MissingComponent id="media" title={t.missingMedia.title} help={t.missingMedia.help} onInstalled={reload} />
      ) : null}
      {tab === "sound" && !options.engine_ready ? (
        <MissingComponent id="engine" title={t.missingEngine.title} help={t.missingEngine.help} onInstalled={reload} />
      ) : null}
      <div ref={top} role="tablist" aria-label={t.title} className="flex scroll-mt-20 flex-wrap gap-2">
        {TABS.map(({ id, icon: Icon }) => (
          <button
            key={id}
            type="button"
            role="tab"
            id={`audio-tab-${id}`}
            aria-selected={tab === id}
            aria-controls={`audio-panel-${id}`}
            onClick={() => openTab(id)}
            className={`inline-flex items-center gap-2 rounded-lg border px-4 py-2 text-sm font-medium transition-colors ${
              tab === id
                ? "border-amina-violet/60 bg-amina-violet/15 text-white"
                : "border-line bg-ink-900 text-zinc-300 hover:border-white/20 hover:text-white"
            }`}
          >
            <Icon className="size-4" aria-hidden="true" />
            {t.tabs[id]}
          </button>
        ))}
      </div>
      <div className="grid grid-cols-1 items-start gap-6 xl:grid-cols-[minmax(0,1fr)_minmax(0,26rem)]">
        {/* Les trois formulaires restent montés : changer d'onglet ne perd rien. */}
        <div className="flex min-w-0 flex-col gap-6">
          <div role="tabpanel" id="audio-panel-voice" aria-labelledby="audio-tab-voice" hidden={tab !== "voice"}>
            <VoicePanel options={options} draft={voice} onChange={setVoice} />
          </div>
          <div role="tabpanel" id="audio-panel-sound" aria-labelledby="audio-tab-sound" hidden={tab !== "sound"}>
            <SoundPanel options={options} draft={sound} onChange={setSound} />
          </div>
          <div role="tabpanel" id="audio-panel-mix" aria-labelledby="audio-tab-mix" hidden={tab !== "mix"}>
            <MixPanel options={options} videos={videos} clips={clips} draft={mix} warning={mixWarning} onChange={changeMix} />
          </div>
          <AudioProgress videos={videos} onVideoDeleted={reload} />
        </div>
        <ClipLibrary clips={clips} onAddToVideo={addToVideo} onReuse={reuse} onDeleted={reload} />
      </div>
    </>
  );
}
