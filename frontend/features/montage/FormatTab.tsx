"use client";

import { ChipGroup, Slider } from "@/components/form";
import { useClock } from "@/features/audio/parts";
import type { ChangeDraft, MontageDraft } from "@/features/montage/montageState";
import { format, useI18n } from "@/lib/i18n";
import type { AspectRatio, MontageOptions, MontageResolution } from "@/lib/types";

const ASPECTS: AspectRatio[] = ["16:9", "9:16", "1:1"];
const RATES = ["24", "30"] as const;

export function FormatTab({ draft, change, options }: { draft: MontageDraft; change: ChangeDraft; options: MontageOptions }) {
  const { dict } = useI18n();
  const t = dict.montage.format;
  const clock = useClock();
  const patch = (changes: Partial<MontageDraft>, group?: string) => change((previous) => ({ ...previous, ...changes }), group);
  const [width, height] = options.sizes[draft.resolution][draft.aspect_ratio];
  const length = (seconds: number) => (seconds === 0 ? t.none : clock(seconds));
  return (
    <>
      <ChipGroup label={t.aspect} value={draft.aspect_ratio} options={ASPECTS} labels={t.aspects} onChange={(aspect_ratio) => patch({ aspect_ratio })} />
      <div>
        <ChipGroup
          label={t.resolution}
          value={draft.resolution}
          options={Object.keys(options.sizes) as MontageResolution[]}
          labels={{}}
          onChange={(resolution) => patch({ resolution })}
        />
        <p className="mt-2 text-xs text-zinc-500">{format(t.size, { width, height })}</p>
      </div>
      <div>
        <ChipGroup label={t.rate} value={String(draft.fps) as (typeof RATES)[number]} options={RATES} labels={t.rates} onChange={(fps) => patch({ fps: Number(fps) as 24 | 30 })} />
        <p className="mt-2 text-xs text-zinc-500">{t.rateHint}</p>
      </div>
      <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
        <Slider
          label={t.opening}
          value={draft.opening_s}
          display={length(draft.opening_s)}
          min={0}
          max={options.limits.opening_max_s}
          step={0.25}
          onChange={(opening_s) => patch({ opening_s }, "opening")}
        />
        <Slider
          label={t.closing}
          value={draft.closing_s}
          display={length(draft.closing_s)}
          min={0}
          max={options.limits.opening_max_s}
          step={0.25}
          onChange={(closing_s) => patch({ closing_s }, "closing")}
        />
      </div>
    </>
  );
}
