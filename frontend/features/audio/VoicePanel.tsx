"use client";

import { useId, useState } from "react";
import Link from "next/link";
import { LoaderCircle, Mic, Plus, ScanText, Trash } from "lucide-react";
import { ChipGroup, fieldClass, Label, primaryButtonClass, Slider, smallButtonClass } from "@/components/form";
import { isWorking, useAudioJob } from "@/features/audio/AudioJobContext";
import { emptyLine, withLanguage, type VoiceDraft, type VoiceLineDraft } from "@/features/audio/drafts";
import { Failure, LowMemory, Notice, panelClass, TitleAndSeed, useClock, useLanguageName } from "@/features/audio/parts";
import { useByteFormat, useErrorMessage } from "@/features/models/useModelManager";
import { api } from "@/lib/api";
import { format, useI18n } from "@/lib/i18n";
import type { AudioOptions, VoiceLanguage } from "@/lib/types";

/** Débit moyen mesuré sur les voix d'AMINA, seulement pour annoncer une durée approximative. */
const CHARACTERS_PER_SECOND = 17;
const NEEDED_RAM_GB = 1.2;

function Line({
  line,
  index,
  language,
  removable,
  onChange,
  onRemove,
}: {
  line: VoiceLineDraft;
  index: number;
  language: VoiceLanguage;
  removable: boolean;
  onChange: (changes: Partial<VoiceLineDraft>) => void;
  onRemove: () => void;
}) {
  const { dict } = useI18n();
  const t = dict.audio.voice;
  const languageName = useLanguageName();
  const id = useId();
  return (
    <fieldset className="rounded-xl border border-line bg-ink-950/60 p-4">
      <legend className="px-1 text-xs font-semibold text-zinc-300">{format(t.line, { n: index + 1 })}</legend>
      <div className="flex flex-wrap items-end gap-3">
        <div className="min-w-0 flex-1 basis-56">
          <Label htmlFor={`${id}-voice`}>{t.voice}</Label>
          <select id={`${id}-voice`} value={line.voice} onChange={(event) => onChange({ voice: event.target.value })} className={fieldClass}>
            {(["female", "male"] as const).map((gender) => (
              <optgroup key={gender} label={t.groups[gender]}>
                {language.voices
                  .filter((voice) => voice.gender === gender)
                  .map((voice) => (
                    <option key={voice.id} value={voice.id}>
                      {format(voice.native === language.id ? t.native : t.foreign, {
                        name: voice.name,
                        language: languageName(voice.native, true),
                      })}
                    </option>
                  ))}
              </optgroup>
            ))}
          </select>
        </div>
        {removable ? (
          <button type="button" onClick={onRemove} aria-label={format(t.removeLine, { n: index + 1 })} className={smallButtonClass}>
            <Trash className="size-4" aria-hidden="true" />
          </button>
        ) : null}
      </div>
      <div className="mt-3">
        <Label htmlFor={`${id}-text`}>{t.text}</Label>
        <textarea
          id={`${id}-text`}
          value={line.text}
          rows={4}
          lang={language.id}
          placeholder={index === 0 ? t.placeholder : undefined}
          onChange={(event) => onChange({ text: event.target.value })}
          className={`${fieldClass} resize-y`}
        />
      </div>
    </fieldset>
  );
}

/** Lecture d'un texte par une ou plusieurs voix. */
export function VoicePanel({ options, draft, onChange }: { options: AudioOptions; draft: VoiceDraft; onChange: (draft: VoiceDraft) => void }) {
  const { dict, formatNumber } = useI18n();
  const t = dict.audio.voice;
  const { bytes } = useByteFormat();
  const clock = useClock();
  const languageName = useLanguageName();
  const errorMessage = useErrorMessage();
  const { job, startVoice } = useAudioJob();
  const [pending, setPending] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [spoken, setSpoken] = useState<string[] | null>(null);

  const language = options.languages.find((item) => item.id === draft.language) ?? options.languages[0];
  const written = draft.lines.filter((line) => line.text.trim());
  const characters = written.reduce((sum, line) => sum + line.text.trim().length, 0);
  const tooLong = draft.lines.some((line) => line.text.length > options.limits.text_max_length);
  const ready = options.voice_program !== null && language.installed;
  const busy = isWorking(job);

  const update = (changes: Partial<VoiceDraft>) => {
    setSpoken(null);
    onChange({ ...draft, ...changes });
  };

  const run = async (action: () => Promise<void>) => {
    setPending(true);
    setError(null);
    try {
      await action();
    } catch (cause) {
      setError(errorMessage(cause));
    } finally {
      setPending(false);
    }
  };

  return (
    <section className={panelClass}>
      <ChipGroup
        label={t.language}
        value={draft.language}
        options={options.languages.map((item) => item.id)}
        labels={Object.fromEntries(options.languages.map((item) => [item.id, languageName(item.id)]))}
        onChange={(value) => update(withLanguage(draft, options, value))}
      />
      {language.installed ? null : (
        <Notice>
          {format(t.notInstalled, { language: languageName(language.id, true), size: bytes(language.download_bytes) })}{" "}
          <Link href="/models" className="font-medium underline">
            {t.openModels}
          </Link>
        </Notice>
      )}
      {language.tested ? null : <Notice>{t.untested}</Notice>}
      {language.converts_numbers ? null : <Notice>{t.writeNumbers}</Notice>}

      <div className="flex flex-col gap-4">
        {draft.lines.map((line, index) => (
          <Line
            key={line.key}
            line={line}
            index={index}
            language={language}
            removable={draft.lines.length > 1}
            onChange={(changes) => update({ lines: draft.lines.map((item) => (item.key === line.key ? { ...item, ...changes } : item)) })}
            onRemove={() => update({ lines: draft.lines.filter((item) => item.key !== line.key) })}
          />
        ))}
        <div className="flex flex-wrap items-center gap-x-4 gap-y-2">
          <button
            type="button"
            disabled={draft.lines.length >= options.limits.lines_max}
            onClick={() => update({ lines: [...draft.lines, emptyLine(options, draft.language, draft.lines.at(-1)?.voice)] })}
            className={smallButtonClass}
          >
            <Plus className="size-4" aria-hidden="true" />
            {t.addLine}
          </button>
          <span className="text-xs text-zinc-500">{t.blankLineHint}</span>
        </div>
      </div>

      <div className="grid grid-cols-1 gap-5 sm:grid-cols-2">
        <Slider
          label={t.pause}
          value={draft.pause_s}
          display={clock(draft.pause_s)}
          min={0}
          max={3}
          step={0.1}
          onChange={(pause_s) => update({ pause_s })}
        />
        {options.media_ready ? (
          <Slider
            label={t.speed}
            value={draft.speed}
            display={`× ${formatNumber(draft.speed, 2)}`}
            min={0.75}
            max={1.35}
            step={0.05}
            onChange={(speed) => update({ speed })}
          />
        ) : (
          <p className="text-xs text-zinc-500">{t.speedNeedsEngine}</p>
        )}
      </div>

      <TitleAndSeed title={draft.title} seed={draft.seed} onTitle={(title) => update({ title })} onSeed={(seed) => update({ seed })} />

      {spoken ? (
        <div className="rounded-lg border border-line bg-ink-950/60 px-3 py-2">
          <h3 className="text-xs font-semibold text-zinc-300">{t.spokenTitle}</h3>
          {spoken.map((text, index) => (
            <p key={index} className="mt-1 whitespace-pre-line text-sm text-zinc-400">
              {text}
            </p>
          ))}
        </div>
      ) : null}

      {tooLong ? <Failure message={format(t.tooLong, { max: formatNumber(options.limits.text_max_length, 0) })} /> : null}
      {ready ? <LowMemory free={options.available_ram_gb} needed={NEEDED_RAM_GB} /> : null}
      <Failure message={error} />

      <div className="flex flex-wrap items-center gap-3">
        <button
          type="button"
          disabled={!ready || busy || pending || tooLong || written.length === 0}
          onClick={() =>
            run(() => startVoice({ ...draft, title: draft.title.trim(), lines: written.map(({ voice, text }) => ({ voice, text })) }))
          }
          className={primaryButtonClass}
        >
          {pending ? <LoaderCircle className="size-4 animate-spin" aria-hidden="true" /> : <Mic className="size-4" aria-hidden="true" />}
          {t.create}
        </button>
        {language.converts_numbers ? (
          <button
            type="button"
            disabled={pending || tooLong || written.length === 0}
            onClick={() =>
              run(async () => setSpoken(await Promise.all(written.map(async (line) => (await api.audio.spokenText(draft.language, line.text)).text))))
            }
            className={smallButtonClass}
          >
            <ScanText className="size-4" aria-hidden="true" />
            {t.checkText}
          </button>
        ) : null}
        {characters > 0 ? (
          <span className="text-xs text-zinc-500">
            {format(t.estimate, {
              count: formatNumber(characters, 0),
              time: clock(Math.max(1, Math.round(characters / CHARACTERS_PER_SECOND / draft.speed))),
            })}
          </span>
        ) : null}
      </div>
      {busy ? <p className="text-xs text-zinc-500">{dict.audio.busy}</p> : null}
    </section>
  );
}
