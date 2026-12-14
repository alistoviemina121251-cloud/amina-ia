"use client";

import { useState } from "react";
import { Download, ExternalLink, FolderOpen, LoaderCircle } from "lucide-react";
import { smallButtonClass } from "@/components/form";
import { useByteFormat, useErrorMessage } from "@/features/models/useModelManager";
import { api } from "@/lib/api";
import { format, useI18n } from "@/lib/i18n";
import type { ExportRequest, ExportResult } from "@/lib/types";

type Props = {
  disabled: boolean;
  /** Enregistre d'abord l'élément et renvoie son identifiant, ou null si l'enregistrement a échoué. */
  save: () => Promise<string | null>;
  exporter: (id: string, request: ExportRequest) => Promise<ExportResult>;
};

/** Vrais fichiers 3D modifiables dans Blender ou d'autres logiciels. */
export function ExportPanel({ disabled, save, exporter }: Props) {
  const { dict } = useI18n();
  const t = dict.threeD.exports;
  const { bytes } = useByteFormat();
  const errorMessage = useErrorMessage();
  const [state, setState] = useState<{ status: "idle" | "working" | "done" | "error"; result?: ExportResult; message?: string }>({ status: "idle" });

  const run = async (request: ExportRequest) => {
    setState({ status: "working" });
    try {
      const id = await save();
      if (id === null) return setState({ status: "idle" });
      setState({ status: "done", result: await exporter(id, request) });
    } catch (error) {
      setState({ status: "error", message: errorMessage(error) });
    }
  };

  const reveal = async (filename: string) => {
    try {
      await api.threeD.revealExport(filename);
    } catch (error) {
      setState({ status: "error", message: errorMessage(error) });
    }
  };

  const blocked = disabled || state.status === "working";
  return (
    <section className="rounded-2xl border border-line bg-ink-900/70 p-5">
      <h2 className="text-sm font-semibold text-white">{t.title}</h2>
      <p className="mt-0.5 text-xs text-zinc-500">{t.hint}</p>
      <div className="mt-4 flex flex-wrap gap-2">
        <button type="button" disabled={blocked} onClick={() => run({ format: "blend", open: true })} className={smallButtonClass}>
          <ExternalLink className="size-4" aria-hidden="true" />
          {t.open}
        </button>
        <button type="button" disabled={blocked} onClick={() => run({ format: "blend", open: false })} className={smallButtonClass}>
          <Download className="size-4" aria-hidden="true" />
          {t.blend}
        </button>
        <button type="button" disabled={blocked} onClick={() => run({ format: "glb", open: false })} className={smallButtonClass}>
          <Download className="size-4" aria-hidden="true" />
          {t.glb}
        </button>
      </div>
      <div className="mt-3 text-sm empty:hidden" role="status">
        {state.status === "working" ? (
          <p className="flex items-center gap-2 text-zinc-300">
            <LoaderCircle className="size-4 animate-spin text-amina-violet" aria-hidden="true" />
            {t.working}
          </p>
        ) : null}
        {state.status === "done" && state.result ? (
          <div className="flex flex-wrap items-center gap-3">
            <p className="break-all text-emerald-200">
              {format(state.result.opened ? t.opened : t.done, { filename: state.result.filename, size: bytes(state.result.size_bytes) })}
            </p>
            <button type="button" onClick={() => reveal(state.result!.filename)} className={smallButtonClass}>
              <FolderOpen className="size-4" aria-hidden="true" />
              {t.reveal}
            </button>
          </div>
        ) : null}
        {state.status === "error" ? <p className="text-rose-300">{state.message}</p> : null}
      </div>
    </section>
  );
}
