"use client";

import { useId, useState } from "react";
import Link from "next/link";
import { AudioLines, LoaderCircle } from "lucide-react";
import { Chip, fieldClass, Label, primaryButtonClass, Slider } from "@/components/form";
import { isWorking, useAudioJob } from "@/features/audio/AudioJobContext";
import type { SoundDraft } from "@/features/audio/drafts";
import { Failure, LowMemory, Notice, panelClass, TitleAndSeed, useClock } from "@/features/audio/parts";
import { useByteFormat, useErrorMessage } from "@/features/models/useModelManager";
import { format, useI18n } from "@/lib/i18n";
import type { AudioOptions, SoundPreset } from "@/lib/types";

const GROUPS = ["nature", "place", "action"] as const;
const NEEDED_RAM_GB = 2.3;

/** Bruitages et ambiances, à partir d'une description en anglais. */
export function SoundPanel({
  options,
  draft,
  onChange,
}: {
  options: AudioOptions;
  draft: SoundDraft;
  onChange: (draft: SoundDraft) => void;
}) {
  const { dict } = useI18n();
  const t = dict.audio.sound;
  const { bytes } = useByteFormat();
  const clock = useClock();
  const errorMessage = useErrorMessage();
  const { job, startSound } = useAudioJob();
  const [pending, setPending] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const id = useId();

  const names = t.presetNames as Record<string, string>;
  const prompt = draft.prompt.trim();
  const ready = options.engine_ready && options.sound_installed;
  const busy = isWorking(job);
  const matches = (preset: SoundPreset) => preset.prompt === draft.prompt;

  const start = async () => {
    setPending(true);
    setError(null);
    try {
      // Sans titre saisi, une idée prête à l'emploi garde son nom dans la langue de l'interface.
      const preset = options.sound_presets.find(matches);
      await startSound({ ...draft, prompt, title: draft.title.trim() || (preset ? names[preset.id] : "") });
    } catch (cause) {
      setError(errorMessage(cause));
    } finally {
      setPending(false);
    }
  };

  return (
    <section className={panelClass}>
      {options.sound_installed ? null : (
        <Notice>
          {format(t.notInstalled, { size: bytes(options.sound_download_bytes) })}{" "}
          <Link href="/models" className="font-medium underline">
            {dict.audio.voice.openModels}
          </Link>
        </Notice>
      )}

      <div>
        <h2 className="mb-3 text-xs font-semibold uppercase tracking-wider text-zinc-400">{t.presets}</h2>
        <div className="flex flex-col gap-3">
          {GROUPS.map((group) => (
            <div key={group} role="group" aria-label={t.groups[group]} className="flex flex-col gap-2 sm:flex-row sm:items-start">
              <span className="w-16 shrink-0 text-xs text-zinc-500 sm:pt-2">{t.groups[group]}</span>
              <div className="flex flex-wrap gap-2">
                {options.sound_presets
                  .filter((preset) => preset.group === group)
                  .map((preset) => (
                    <Chip
                      key={preset.id}
                      active={matches(preset)}
                      onClick={() => onChange({ ...draft, prompt: preset.prompt, duration_s: preset.duration_s })}
                    >
                      {names[preset.id] ?? preset.id}
                    </Chip>
                  ))}
              </div>
            </div>
          ))}
        </div>
      </div>

      <div>
        <Label htmlFor={id}>{t.prompt}</Label>
        <textarea
          id={id}
          value={draft.prompt}
          rows={3}
          lang="en"
          maxLength={options.limits.sound_prompt_max_length}
          placeholder={t.placeholder}
          onChange={(event) => onChange({ ...draft, prompt: event.target.value })}
          className={`${fieldClass} resize-y`}
        />
        <p className="mt-1 text-xs text-zinc-500">{t.hint}</p>
      </div>

      <Slider
        label={t.duration}
        value={draft.duration_s}
        display={clock(draft.duration_s)}
        min={options.limits.sound_min_s}
        max={options.limits.sound_max_s}
        step={1}
        onChange={(duration_s) => onChange({ ...draft, duration_s })}
      />

      <TitleAndSeed
        title={draft.title}
        seed={draft.seed}
        onTitle={(title) => onChange({ ...draft, title })}
        onSeed={(seed) => onChange({ ...draft, seed })}
      />

      {ready ? <LowMemory free={options.available_ram_gb} needed={NEEDED_RAM_GB} /> : null}
      <Failure message={error} />
      <div>
        <button type="button" disabled={!ready || busy || pending || prompt.length < 3} onClick={start} className={primaryButtonClass}>
          {pending ? <LoaderCircle className="size-4 animate-spin" aria-hidden="true" /> : <AudioLines className="size-4" aria-hidden="true" />}
          {t.create}
        </button>
      </div>
      {busy ? <p className="text-xs text-zinc-500">{dict.audio.busy}</p> : null}
    </section>
  );
}
