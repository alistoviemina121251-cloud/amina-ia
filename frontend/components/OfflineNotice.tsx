"use client";

import { useEffect } from "react";
import { RefreshCw, Terminal } from "lucide-react";
import { useBackendHealth } from "@/hooks/useBackendHealth";
import { API_URL } from "@/lib/api";
import { desktop } from "@/lib/desktop";
import { format, useI18n } from "@/lib/i18n";

const START_COMMAND = String.raw`cd AMINA-IA\backend; .\.venv\Scripts\python.exe -m app`;

/**
 * Affiché quand le moteur local ne répond pas : quoi faire dans l'application installée, ou la commande exacte en
 * développement. La page revient d'elle-même dès que le moteur répond.
 */
export function OfflineNotice({ onRetry }: { onRetry: () => void }) {
  const { dict } = useI18n();
  const online = useBackendHealth(3000).status === "online";
  useEffect(() => {
    if (online) onRetry();
  }, [online, onRetry]);

  return (
    <div className="rounded-2xl border border-rose-500/30 bg-rose-500/5 p-6">
      <h2 className="text-lg font-semibold text-white">{dict.backend.offlineTitle}</h2>
      {desktop ? (
        <>
          <p className="mt-2 text-sm text-zinc-300">{dict.backend.offlineDesktop}</p>
          <p className="mt-2 break-all text-xs text-zinc-500">{format(dict.backend.offlineLog, { path: desktop.log })}</p>
        </>
      ) : (
        <>
          <p className="mt-2 text-sm text-zinc-300">{dict.backend.offlineHelp}</p>
          <pre className="mt-3 flex items-center gap-2 overflow-x-auto rounded-lg border border-line bg-ink-950 px-3 py-2 font-mono text-xs text-zinc-200">
            <Terminal className="size-4 shrink-0 text-zinc-500" aria-hidden="true" />
            {START_COMMAND}
          </pre>
          <p className="mt-2 text-xs text-zinc-500">{API_URL}</p>
        </>
      )}
      <button
        type="button"
        onClick={onRetry}
        className="mt-4 inline-flex items-center gap-2 rounded-lg bg-white/10 px-4 py-2 text-sm font-medium text-white hover:bg-white/15"
      >
        <RefreshCw className="size-4" aria-hidden="true" />
        {dict.common.retry}
      </button>
    </div>
  );
}

export function LoadingPanel({ label }: { label: string }) {
  return (
    <div className="rounded-2xl border border-line bg-ink-900/70 p-6 text-sm text-zinc-400" role="status">
      {label}
    </div>
  );
}

export function ErrorPanel({ message }: { message: string }) {
  return (
    <div className="rounded-2xl border border-rose-500/30 bg-rose-500/5 p-6 text-sm text-rose-200" role="alert">
      {message}
    </div>
  );
}
