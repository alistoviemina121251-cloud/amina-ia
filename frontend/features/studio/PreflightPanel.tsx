"use client";

import { useState } from "react";
import { Check, Copy, Info, OctagonExclamationPoint, TriangleExclamationPoint, type LucideIcon } from "lucide-react";
import { useParamFormatter } from "@/features/dashboard/HardwarePanel";
import { format, useI18n } from "@/lib/i18n";
import type { PreflightResponse, Severity } from "@/lib/types";

const SEVERITY: Record<Severity, { icon: LucideIcon; className: string }> = {
  critical: { icon: OctagonExclamationPoint, className: "text-rose-300" },
  warning: { icon: TriangleExclamationPoint, className: "text-amber-200" },
  info: { icon: Info, className: "text-sky-200" },
};

function CopyButton({ text }: { text: string }) {
  const { dict } = useI18n();
  const [copied, setCopied] = useState(false);
  return (
    <button
      type="button"
      onClick={() => {
        void navigator.clipboard.writeText(text).then(() => {
          setCopied(true);
          window.setTimeout(() => setCopied(false), 1500);
        });
      }}
      className="inline-flex items-center gap-1 rounded-md px-2 py-1 text-xs text-zinc-400 hover:bg-white/5 hover:text-white"
    >
      {copied ? <Check className="size-3" aria-hidden="true" /> : <Copy className="size-3" aria-hidden="true" />}
      {copied ? dict.common.copied : dict.common.copy}
    </button>
  );
}

export function PreflightPanel({ data, pending, error }: { data?: PreflightResponse; pending: boolean; error?: string }) {
  const { dict, formatNumber } = useI18n();
  const t = dict.studio;
  const formatParams = useParamFormatter();

  return (
    <section className="rounded-2xl border border-line bg-ink-900/70 p-5" aria-live="polite" aria-busy={pending}>
      <div className="flex items-start justify-between gap-3">
        <div>
          <h2 className="text-sm font-semibold text-white">{t.summary}</h2>
          <p className="mt-0.5 text-xs text-zinc-500">{t.summaryHint}</p>
        </div>
        {pending ? (
          <span className="shrink-0 text-xs text-zinc-400">{t.checking}</span>
        ) : data ? (
          <span
            className={`shrink-0 rounded-full border px-2.5 py-1 text-xs font-semibold ${
              data.valid ? "border-emerald-400/40 bg-emerald-400/10 text-emerald-200" : "border-rose-500/40 bg-rose-500/10 text-rose-200"
            }`}
          >
            {data.valid ? t.valid : t.invalid}
          </span>
        ) : null}
      </div>

      {error ? <p className="mt-3 text-sm text-rose-300">{error}</p> : null}

      {data ? (
        <div className={`mt-4 flex flex-col gap-3 transition-opacity ${pending ? "opacity-60" : ""}`}>
          <dl className="grid grid-cols-1 gap-2 text-sm sm:grid-cols-2">
            <div className="rounded-lg bg-white/5 px-3 py-2">
              <dt className="text-xs text-zinc-500">{t.output}</dt>
              <dd className="text-zinc-100">
                {data.width && data.height && data.frames && data.fps
                  ? format(t.outputDetail, {
                      width: data.width,
                      height: data.height,
                      frames: data.frames,
                      fps: data.fps,
                      duration: formatNumber(data.effective_duration_s ?? 0),
                    })
                  : "—"}
              </dd>
            </div>
            <div className="rounded-lg bg-white/5 px-3 py-2">
              <dt className="text-xs text-zinc-500">{t.sampling}</dt>
              <dd className="text-zinc-100">
                {data.steps != null && data.guidance != null
                  ? format(t.samplingDetail, { steps: data.steps, guidance: formatNumber(data.guidance) })
                  : "—"}
              </dd>
            </div>
          </dl>

          <ul className="flex flex-col gap-1.5">
            {data.checks.map((check) => {
              const style = SEVERITY[check.severity];
              const Icon = style.icon;
              const template = t.checks[check.code as keyof typeof t.checks];
              return (
                <li key={check.code} className={`flex items-start gap-2 text-sm ${style.className}`}>
                  <Icon className="mt-0.5 size-4 shrink-0" aria-hidden="true" />
                  <span>{template ? format(template, formatParams(check.params)) : check.code}</span>
                </li>
              );
            })}
          </ul>

          <details className="group rounded-lg border border-line bg-ink-950/60">
            <summary className="cursor-pointer select-none px-3 py-2 text-xs font-medium text-zinc-300">{t.finalPrompt}</summary>
            <div className="border-t border-line px-3 py-2">
              <div className="flex items-start justify-between gap-2">
                <p className="break-words font-mono text-xs text-zinc-200">{data.final_prompt || "—"}</p>
                {data.final_prompt ? <CopyButton text={data.final_prompt} /> : null}
              </div>
              <p className="mt-3 text-xs text-zinc-500">{t.finalNegative}</p>
              <p className="break-words font-mono text-xs text-zinc-400">{data.final_negative_prompt}</p>
            </div>
          </details>
        </div>
      ) : null}
    </section>
  );
}
