"use client";

import Link from "next/link";
import { ArrowRight, RefreshCw, Sparkles } from "lucide-react";
import { OfflineNotice } from "@/components/OfflineNotice";
import { HardwarePanel } from "@/features/dashboard/HardwarePanel";
import { ModelsPanel } from "@/features/dashboard/ModelsPanel";
import { useDashboardData } from "@/features/dashboard/useDashboardData";
import { useDocumentTitle } from "@/hooks/useDocumentTitle";
import { format, useI18n } from "@/lib/i18n";
import { STUDIO_ROUTE } from "@/lib/navigation";
import type { HardwareReport, Profile } from "@/lib/types";

const PROFILE_GRADIENT: Record<Profile, string> = {
  STARTER: "from-sky-500/30 to-amina-indigo/20",
  CREATOR: "from-amina-violet/35 to-amina-blue/25",
  STUDIO: "from-fuchsia-500/35 to-amina-violet/30",
};

/** Espace libre conseillé, fourni par le backend dans l'avertissement disque (40 Go par défaut). */
function recommendedDiskGb(hardware: HardwareReport): number {
  const warning = hardware.warnings.find((item) => item.code === "DISK_CRITICAL" || item.code === "DISK_LOW");
  const value = warning?.params.recommended_gb;
  return typeof value === "number" ? value : 40;
}

export function DashboardView() {
  const { dict, formatDate, formatNumber } = useI18n();
  const t = dict.dashboard;
  useDocumentTitle(t.title);
  const { data, refresh, refreshing } = useDashboardData();
  const recommended = data.status === "ready" ? data.compatibility.items.find((item) => item.recommended) : undefined;
  const engineMissing = data.status === "ready" && !data.hardware.cuda.torch_installed;
  const next =
    recommended && engineMissing
      ? { href: "/settings#components", label: dict.settings.componentsTitle, text: t.nextStepEngine }
      : recommended?.installed
        ? { href: STUDIO_ROUTE.free, label: dict.landing.openUniverse, text: t.nextStepInstalled }
        : recommended
          ? { href: "/models", label: dict.settings.storageManager, text: t.nextStepWithModel }
          : { href: "/settings#components", label: dict.settings.componentsTitle, text: t.nextStepNoModel };

  return (
    <div className="mx-auto flex max-w-6xl flex-col gap-6">
      <div className="amina-fade-up flex flex-wrap items-end justify-between gap-4">
        <div>
          <h1 className="text-2xl font-semibold text-white sm:text-3xl">{t.title}</h1>
          <p className="mt-1 text-sm text-zinc-400">{t.subtitle}</p>
        </div>
        {data.status === "ready" ? (
          <button
            type="button"
            onClick={refresh}
            disabled={refreshing}
            className="inline-flex items-center gap-2 rounded-lg border border-line bg-ink-900 px-4 py-2 text-sm font-medium text-white transition-colors hover:border-amina-violet/50 disabled:opacity-60"
          >
            <RefreshCw className={`size-4 ${refreshing ? "animate-spin" : ""}`} aria-hidden="true" />
            {t.refresh}
          </button>
        ) : null}
      </div>

      {data.status === "loading" ? (
        <div className="rounded-2xl border border-line bg-ink-900/70 p-6 text-sm text-zinc-400" role="status">
          {dict.common.loading}
        </div>
      ) : null}

      {data.status === "offline" ? <OfflineNotice onRetry={refresh} /> : null}

      {data.status === "error" ? (
        <div className="rounded-2xl border border-rose-500/30 bg-rose-500/5 p-6 text-sm text-rose-200">{data.message}</div>
      ) : null}

      {data.status === "ready" ? (
        <>
          <section
            className={`amina-fade-up relative overflow-hidden rounded-2xl border border-line bg-linear-to-br ${PROFILE_GRADIENT[data.hardware.profile]} p-6`}
          >
            <p className="text-xs font-semibold uppercase tracking-widest text-zinc-300">{t.profileLabel}</p>
            <p className="mt-1 text-4xl font-bold tracking-tight text-white">{data.hardware.profile}</p>
            <p className="mt-2 max-w-2xl text-sm text-zinc-200">{t.profiles[data.hardware.profile]}</p>
            <p className="mt-4 text-xs text-zinc-400">{format(t.detectedAt, { date: formatDate(data.hardware.detected_at) })}</p>
          </section>

          <HardwarePanel hardware={data.hardware} />

          <section className="flex items-start gap-4 rounded-2xl border border-amina-violet/30 bg-amina-violet/5 p-5">
            <Sparkles className="mt-0.5 size-5 shrink-0 text-amina-violet" aria-hidden="true" />
            <div>
              <h2 className="text-sm font-semibold text-white">{t.nextStepTitle}</h2>
              <p className="mt-1 text-sm text-zinc-300">
                {format(next.text, { model: recommended?.model.name ?? "" })}
              </p>
              {recommended?.status === "disk_space_needed" ? (
                <p className="mt-2 text-sm font-medium text-sky-200">
                  {format(t.nextStepFreeDisk, {
                    missing: formatNumber(Math.ceil(recommended.disk_required_gb - data.hardware.disk.free_gb), 0),
                    recommended: formatNumber(recommendedDiskGb(data.hardware), 0),
                  })}
                </p>
              ) : null}
              <Link href={next.href} className="mt-3 inline-flex items-center gap-1.5 text-sm font-medium text-amina-blue hover:underline">
                {next.label}
                <ArrowRight className="size-4" aria-hidden="true" />
              </Link>
            </div>
          </section>

          <ModelsPanel compatibility={data.compatibility} />
        </>
      ) : null}
    </div>
  );
}
