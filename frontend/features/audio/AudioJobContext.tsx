"use client";

import { createContext, useCallback, useContext, useMemo } from "react";
import { useJob } from "@/hooks/useJob";
import { api } from "@/lib/api";
import type { AudioJob, MixRequest, SoundRequest, VoiceRequest } from "@/lib/types";

export const isWorking = (job: AudioJob | null): boolean => job !== null && job.finished_at === null;

type AudioTasks = {
  job: AudioJob | null;
  startVoice: (request: VoiceRequest) => Promise<void>;
  startSound: (request: SoundRequest) => Promise<void>;
  startMix: (request: MixRequest) => Promise<void>;
  cancel: () => Promise<void>;
};

const AudioJobContext = createContext<AudioTasks | null>(null);

/** Tâche audio en cours, partagée par toutes les pages. Pendant le calcul, l'état réel est relu souvent : une voix est rapide. */
export function AudioJobProvider({ children }: { children: React.ReactNode }) {
  const [job, setJob] = useJob(api.audio.job, 500);
  const startVoice = useCallback(async (request: VoiceRequest) => setJob(await api.audio.voice(request)), [setJob]);
  const startSound = useCallback(async (request: SoundRequest) => setJob(await api.audio.sound(request)), [setJob]);
  const startMix = useCallback(async (request: MixRequest) => setJob(await api.audio.mix(request)), [setJob]);
  const cancel = useCallback(async () => setJob(await api.audio.cancel()), [setJob]);

  const value = useMemo(() => ({ job, startVoice, startSound, startMix, cancel }), [job, startVoice, startSound, startMix, cancel]);
  return <AudioJobContext value={value}>{children}</AudioJobContext>;
}

export function useAudioJob(): AudioTasks {
  const value = useContext(AudioJobContext);
  if (!value) throw new Error("useAudioJob doit être utilisé dans AudioJobProvider");
  return value;
}
