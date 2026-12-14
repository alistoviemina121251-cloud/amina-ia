"use client";

import { useEffect, useState } from "react";
import { CircleCheck, CircleDashed, ExternalLink } from "lucide-react";
import { Logo } from "@/components/Logo";
import { useBackendHealth } from "@/hooks/useBackendHealth";
import { useDocumentTitle } from "@/hooks/useDocumentTitle";
import { api } from "@/lib/api";
import { format, useI18n } from "@/lib/i18n";
import type { ModelSpec } from "@/lib/types";

export const INTERFACE_VERSION = "0.8.0";

/** Composants réellement utilisés par AMINA IA aujourd'hui (voir package.json, requirements.txt et Cargo.toml). */
const OPEN_SOURCE: { name: string; license: string; url: string }[] = [
  { name: "Next.js", license: "MIT", url: "https://github.com/vercel/next.js" },
  { name: "React", license: "MIT", url: "https://github.com/facebook/react" },
  { name: "Tailwind CSS", license: "MIT", url: "https://github.com/tailwindlabs/tailwindcss" },
  { name: "Lucide", license: "ISC", url: "https://github.com/lucide-icons/lucide" },
  { name: "Tauri", license: "Apache-2.0 / MIT", url: "https://github.com/tauri-apps/tauri" },
  { name: "Blender", license: "GPL-3.0", url: "https://projects.blender.org/blender/blender" },
  { name: "three.js", license: "MIT", url: "https://github.com/mrdoob/three.js" },
  { name: "ComfyUI", license: "GPL-3.0", url: "https://github.com/Comfy-Org/ComfyUI" },
  { name: "Pocket TTS", license: "MIT", url: "https://github.com/kyutai-labs/pocket-tts" },
  { name: "PyTorch", license: "BSD-3-Clause", url: "https://github.com/pytorch/pytorch" },
  { name: "PyAV", license: "BSD-3-Clause", url: "https://github.com/PyAV-Org/PyAV" },
  { name: "FastAPI", license: "MIT", url: "https://github.com/fastapi/fastapi" },
  { name: "Pydantic", license: "MIT", url: "https://github.com/pydantic/pydantic" },
  { name: "Uvicorn", license: "BSD-3-Clause", url: "https://github.com/encode/uvicorn" },
  { name: "websockets", license: "BSD-3-Clause", url: "https://github.com/python-websockets/websockets" },
  { name: "psutil", license: "BSD-3-Clause", url: "https://github.com/giampaolo/psutil" },
  { name: "SQLite", license: "Domaine public / Public domain", url: "https://sqlite.org/copyright.html" },
];

export function AboutView() {
  const { dict } = useI18n();
  const t = dict.about;
  useDocumentTitle(dict.nav.about);
  const health = useBackendHealth(30000);
  const [models, setModels] = useState<ModelSpec[] | null>(null);

  useEffect(() => {
    let cancelled = false;
    api
      .models()
      .then((result) => !cancelled && setModels(result))
      .catch(() => !cancelled && setModels([]));
    return () => {
      cancelled = true;
    };
  }, []);

  return (
    <div className="mx-auto flex max-w-4xl flex-col gap-6">
      <header className="amina-fade-up flex flex-col gap-4 rounded-2xl border border-line bg-linear-to-br from-amina-violet/20 to-amina-blue/10 p-6">
        <Logo withSlogan slogan={dict.common.slogan} />
        <h1 className="text-2xl font-semibold text-white sm:text-3xl">{t.title}</h1>
        <p className="max-w-3xl text-sm leading-relaxed text-zinc-200">{t.mission}</p>
        <div className="flex flex-wrap gap-2 text-xs">
          <span className="rounded-full border border-white/15 px-2.5 py-1 text-zinc-200">
            {format(t.interfaceVersion, { version: INTERFACE_VERSION })}
          </span>
          <span className="rounded-full border border-white/15 px-2.5 py-1 text-zinc-200">
            {health.status === "online" ? format(t.engineVersion, { version: health.health.version }) : t.engineOffline}
          </span>
        </div>
      </header>

      <div className="grid grid-cols-1 gap-4 md:grid-cols-2">
        <section className="rounded-2xl border border-line bg-ink-900/70 p-5">
          <h2 className="text-sm font-semibold text-white">{t.statusTitle}</h2>
          <ul className="mt-3 flex flex-col gap-2 text-sm text-zinc-300">
            {Object.values(t.statusItems).map((item) => (
              <li key={item} className="flex items-start gap-2">
                <CircleCheck className="mt-0.5 size-4 shrink-0 text-emerald-300" aria-hidden="true" />
                {item}
              </li>
            ))}
          </ul>
        </section>
        <section className="rounded-2xl border border-line bg-ink-900/70 p-5">
          <h2 className="text-sm font-semibold text-white">{t.notYetTitle}</h2>
          <ul className="mt-3 flex flex-col gap-2 text-sm text-zinc-400">
            {Object.values(t.notYetItems).map((item) => (
              <li key={item} className="flex items-start gap-2">
                <CircleDashed className="mt-0.5 size-4 shrink-0 text-zinc-500" aria-hidden="true" />
                {item}
              </li>
            ))}
          </ul>
        </section>
      </div>

      <section className="rounded-2xl border border-line bg-ink-900/70 p-5">
        <h2 className="text-sm font-semibold text-white">{t.openSourceTitle}</h2>
        <ul className="mt-3 grid grid-cols-1 gap-2 sm:grid-cols-2 lg:grid-cols-3">
          {OPEN_SOURCE.map((item) => (
            <li key={item.name}>
              <a
                href={item.url}
                target="_blank"
                rel="noopener noreferrer"
                className="flex items-center justify-between gap-2 rounded-lg border border-line bg-ink-950/60 px-3 py-2 text-sm text-zinc-200 hover:border-amina-violet/40"
              >
                <span>{item.name}</span>
                <span className="flex items-center gap-1 text-xs text-zinc-500">
                  {item.license}
                  <ExternalLink className="size-3" aria-hidden="true" />
                </span>
              </a>
            </li>
          ))}
        </ul>
      </section>

      <section className="rounded-2xl border border-line bg-ink-900/70 p-5">
        <h2 className="text-sm font-semibold text-white">{t.audioTitle}</h2>
        <ul className="mt-3 flex flex-col gap-2 text-sm text-zinc-300">
          {Object.values(t.audioCredits).map((credit) => (
            <li key={credit}>{credit}</li>
          ))}
        </ul>
      </section>

      <section className="rounded-2xl border border-line bg-ink-900/70 p-5">
        <h2 className="text-sm font-semibold text-white">{t.modelsTitle}</h2>
        {models === null ? (
          <p className="mt-3 text-sm text-zinc-500">{dict.common.loading}</p>
        ) : models.length === 0 ? (
          <p className="mt-3 text-sm text-zinc-500">{dict.backend.offline}</p>
        ) : (
          <ul className="mt-3 flex flex-col gap-2">
            {models.map((model) => (
              <li key={model.id} className="flex flex-wrap items-center justify-between gap-2 rounded-lg bg-white/5 px-3 py-2 text-sm">
                <span className="text-zinc-200">{model.name}</span>
                <span className="text-xs text-zinc-400">
                  {model.license} · {dict.dashboard.licenseStatus[model.license_status]}
                </span>
              </li>
            ))}
          </ul>
        )}
      </section>

      <p className="text-xs text-zinc-500">{t.license}</p>
    </div>
  );
}
