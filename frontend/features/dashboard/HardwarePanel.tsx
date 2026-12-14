"use client";

import {
  Cpu,
  Gauge,
  Gpu,
  HardDrive,
  Info,
  MemoryStick,
  MonitorCog,
  OctagonExclamationPoint,
  TriangleExclamationPoint,
  Zap,
  type LucideIcon,
} from "lucide-react";
import { format, useI18n } from "@/lib/i18n";
import type { HardwareReport, Params, Severity } from "@/lib/types";

function StatCard({ icon: Icon, label, value, detail, tone = "default" }: {
  icon: LucideIcon;
  label: string;
  value: string;
  detail?: string;
  tone?: "default" | "warning" | "critical";
}) {
  const toneClass =
    tone === "critical" ? "border-rose-500/40" : tone === "warning" ? "border-amber-400/30" : "border-line";
  return (
    <div className={`rounded-2xl border ${toneClass} bg-ink-900/70 p-4`}>
      <div className="flex items-center gap-2 text-xs font-medium uppercase tracking-wider text-zinc-500">
        <Icon className="size-4" aria-hidden="true" />
        {label}
      </div>
      <p className="mt-2 truncate text-lg font-semibold text-white" title={value}>
        {value}
      </p>
      {detail ? <p className="mt-1 text-xs text-zinc-400">{detail}</p> : null}
    </div>
  );
}

export function useParamFormatter() {
  const { formatNumber } = useI18n();
  return (params: Params) =>
    Object.fromEntries(Object.entries(params).map(([key, value]) => [key, typeof value === "number" ? formatNumber(value) : value]));
}

const SEVERITY_STYLE: Record<Severity, { icon: LucideIcon; className: string }> = {
  critical: { icon: OctagonExclamationPoint, className: "border-rose-500/40 bg-rose-500/10 text-rose-200" },
  warning: { icon: TriangleExclamationPoint, className: "border-amber-400/30 bg-amber-400/10 text-amber-100" },
  info: { icon: Info, className: "border-sky-400/25 bg-sky-400/10 text-sky-100" },
};

export function HardwarePanel({ hardware }: { hardware: HardwareReport }) {
  const { dict, formatNumber } = useI18n();
  const cards = dict.dashboard.cards;
  const formatParams = useParamFormatter();
  const gpu = hardware.primary_gpu;
  const otherGpus = hardware.gpus.filter((item) => item !== gpu && item.name !== gpu?.name).map((item) => item.name);
  const gb = (value: number) => format(dict.common.gb, { value: formatNumber(value) });
  const codes = new Set(hardware.warnings.map((warning) => warning.code));

  return (
    <section className="flex flex-col gap-4">
      <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 xl:grid-cols-4">
        <StatCard
          icon={Gpu}
          label={cards.gpu}
          value={gpu?.name ?? cards.gpuNone}
          detail={otherGpus.length ? format(cards.otherGpus, { names: otherGpus.join(", ") }) : undefined}
          tone={gpu ? "default" : "critical"}
        />
        <StatCard
          icon={Gauge}
          label={cards.vram}
          value={gpu?.vram_gb != null ? gb(gpu.vram_gb) : "—"}
          detail={gpu?.compute_capability ? format(cards.compute, { value: gpu.compute_capability }) : undefined}
          tone={codes.has("LOW_VRAM") ? "warning" : "default"}
        />
        <StatCard
          icon={MemoryStick}
          label={cards.ram}
          value={gb(hardware.memory.total_gb)}
          detail={format(cards.ramDetail, { available: formatNumber(hardware.memory.available_gb) })}
          tone={codes.has("LOW_RAM") || codes.has("LOW_AVAILABLE_RAM") ? "warning" : "default"}
        />
        <StatCard
          icon={HardDrive}
          label={cards.disk}
          value={gb(hardware.disk.free_gb)}
          detail={format(cards.diskDetail, { total: formatNumber(hardware.disk.total_gb, 0) })}
          tone={codes.has("DISK_CRITICAL") ? "critical" : codes.has("DISK_LOW") ? "warning" : "default"}
        />
        <StatCard
          icon={Cpu}
          label={cards.cpu}
          value={hardware.cpu.name}
          detail={format(cards.cpuCores, {
            physical: hardware.cpu.physical_cores ?? "?",
            logical: hardware.cpu.logical_cores ?? "?",
          })}
        />
        <StatCard
          icon={MonitorCog}
          label={cards.os}
          value={hardware.os.name}
          detail={[hardware.os.edition, hardware.os.version, hardware.os.machine].filter(Boolean).join(" · ")}
        />
        <StatCard
          icon={Zap}
          label={cards.cuda}
          value={hardware.cuda.driver_cuda_version ? `CUDA ${hardware.cuda.driver_cuda_version}` : "—"}
          detail={
            hardware.cuda.nvidia_driver_version
              ? format(cards.cudaDetail, {
                  driver: hardware.cuda.nvidia_driver_version,
                  cuda: hardware.cuda.driver_cuda_version ?? "?",
                })
              : undefined
          }
        />
        <StatCard
          icon={Cpu}
          label={cards.torch}
          value={hardware.cuda.torch_installed ? "PyTorch" : "—"}
          detail={
            hardware.cuda.torch_installed
              ? format(cards.torchInstalled, { version: hardware.cuda.torch_version ?? "?" })
              : cards.torchMissing
          }
        />
      </div>

      {hardware.warnings.length ? (
        <div className="rounded-2xl border border-line bg-ink-900/70 p-5">
          <h2 className="text-sm font-semibold text-white">{dict.dashboard.warningsTitle}</h2>
          <ul className="mt-3 flex flex-col gap-2">
            {hardware.warnings.map((warning) => {
              const style = SEVERITY_STYLE[warning.severity];
              const Icon = style.icon;
              const template = dict.dashboard.warnings[warning.code as keyof typeof dict.dashboard.warnings];
              return (
                <li key={warning.code} className={`flex items-start gap-3 rounded-xl border px-3 py-2 text-sm ${style.className}`}>
                  <Icon className="mt-0.5 size-4 shrink-0" aria-hidden="true" />
                  <span>{template ? format(template, formatParams(warning.params)) : warning.code}</span>
                </li>
              );
            })}
          </ul>
        </div>
      ) : null}
    </section>
  );
}
