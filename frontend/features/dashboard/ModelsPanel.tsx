"use client";

import { Check, ExternalLink, Star } from "lucide-react";
import { useParamFormatter } from "@/features/dashboard/HardwarePanel";
import { format, useI18n } from "@/lib/i18n";
import type { CompatibilityResponse, CompatibilityStatus } from "@/lib/types";

const STATUS_STYLE: Record<CompatibilityStatus, string> = {
  compatible: "border-emerald-400/40 bg-emerald-400/10 text-emerald-200",
  limited: "border-amber-400/40 bg-amber-400/10 text-amber-100",
  disk_space_needed: "border-sky-400/40 bg-sky-400/10 text-sky-100",
  incompatible: "border-rose-500/40 bg-rose-500/10 text-rose-200",
};

export function ModelsPanel({ compatibility }: { compatibility: CompatibilityResponse }) {
  const { dict, locale, formatNumber } = useI18n();
  const t = dict.dashboard;
  const formatParams = useParamFormatter();

  return (
    <section className="rounded-2xl border border-line bg-ink-900/70 p-5">
      <h2 className="text-lg font-semibold text-white">{t.modelsTitle}</h2>
      <p className="mt-1 text-sm text-zinc-400">
        {format(t.modelsSubtitle, { overhead: formatNumber(compatibility.runtime_overhead_gb) })}
      </p>

      <ul className="mt-5 flex flex-col gap-3">
        {compatibility.items.map(({ model, status, reasons, installed, recommended }) => (
          <li
            key={model.id}
            className={`rounded-xl border p-4 transition-colors ${
              recommended ? "border-amina-violet/50 bg-amina-violet/10" : "border-line bg-ink-800/50"
            }`}
          >
            <div className="flex flex-wrap items-start justify-between gap-3">
              <div className="min-w-0">
                <div className="flex flex-wrap items-center gap-2">
                  <h3 className="font-semibold text-white">{model.name}</h3>
                  {recommended ? (
                    <span className="inline-flex items-center gap-1 rounded-full bg-linear-to-r from-amina-violet to-amina-blue px-2 py-0.5 text-[11px] font-semibold text-white">
                      <Star className="size-3" aria-hidden="true" />
                      {t.recommended}
                    </span>
                  ) : null}
                  {installed ? (
                    <span className="inline-flex items-center gap-1 rounded-full border border-emerald-400/40 px-2 py-0.5 text-[11px] font-semibold text-emerald-200">
                      <Check className="size-3" aria-hidden="true" />
                      {dict.models.status.installed}
                    </span>
                  ) : null}
                </div>
                <p className="mt-0.5 text-xs text-zinc-500">
                  {model.publisher} · {model.license}
                </p>
              </div>
              <span className={`shrink-0 rounded-full border px-2.5 py-1 text-xs font-semibold ${STATUS_STYLE[status]}`}>
                {t.statuses[status]}
              </span>
            </div>

            <div className="mt-3 flex flex-wrap gap-2 text-xs">
              {model.tasks.map((task) => (
                <span key={task} className="rounded-md bg-white/5 px-2 py-0.5 text-zinc-300">
                  {t.tasks[task]}
                </span>
              ))}
              <span className="rounded-md bg-white/5 px-2 py-0.5 text-zinc-300">{t.licenseStatus[model.license_status]}</span>
              <span className="rounded-md bg-white/5 px-2 py-0.5 text-zinc-400">
                {format(t.resolution, { res: model.max_resolution, seconds: formatNumber(model.typical_clip_seconds) })}
              </span>
            </div>

            <p className="mt-3 text-xs text-zinc-400">
              <span className="font-medium text-zinc-300">{t.needs} </span>
              {format(t.needsDetail, {
                vmin: formatNumber(model.min_vram_gb),
                vrec: formatNumber(model.recommended_vram_gb),
                rmin: formatNumber(model.min_ram_gb),
                rrec: formatNumber(model.recommended_ram_gb),
                disk: formatNumber(model.disk_gb),
              })}
            </p>

            {reasons.length ? (
              <ul className="mt-2 flex flex-col gap-1 text-xs text-zinc-300">
                {reasons.map((reason) => {
                  const template = t.reasons[reason.code as keyof typeof t.reasons];
                  return <li key={reason.code}>• {template ? format(template, formatParams(reason.params)) : reason.code}</li>;
                })}
              </ul>
            ) : null}

            <div className="mt-3 flex flex-wrap items-center justify-between gap-2">
              <p className="text-xs text-zinc-500">{model.notes[locale] ?? model.notes.fr}</p>
              <a
                href={model.source_url}
                target="_blank"
                rel="noopener noreferrer"
                className="inline-flex items-center gap-1 text-xs text-amina-blue hover:underline"
              >
                {t.source}
                <ExternalLink className="size-3" aria-hidden="true" />
              </a>
            </div>
          </li>
        ))}
      </ul>
    </section>
  );
}
