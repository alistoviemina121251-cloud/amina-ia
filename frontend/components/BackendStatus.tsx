"use client";

import { useBackendHealth } from "@/hooks/useBackendHealth";
import { format, useI18n } from "@/lib/i18n";

export function BackendStatus() {
  const { dict } = useI18n();
  const state = useBackendHealth();

  const { label, dot } =
    state.status === "online"
      ? { label: dict.backend.online, dot: "bg-emerald-400 shadow-[0_0_8px] shadow-emerald-400/70" }
      : state.status === "offline"
        ? { label: dict.backend.offline, dot: "bg-rose-500" }
        : { label: dict.backend.checking, dot: "bg-zinc-500 animate-pulse" };

  return (
    <div className="flex items-center gap-2 rounded-lg border border-line bg-ink-900 px-3 py-1.5 text-xs text-zinc-300" role="status">
      <span className={`size-2 rounded-full ${dot}`} aria-hidden="true" />
      <span>{label}</span>
      {state.status === "online" ? (
        <span className="text-zinc-500">· {format(dict.common.version, { version: state.health.version })}</span>
      ) : null}
    </div>
  );
}
