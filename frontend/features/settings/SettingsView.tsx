"use client";

import { useEffect, useState } from "react";
import Link from "next/link";
import { ArrowRight, FolderCog, Save } from "lucide-react";
import { LanguageSwitcher } from "@/components/LanguageSwitcher";
import { ErrorPanel, LoadingPanel, OfflineNotice } from "@/components/OfflineNotice";
import { ComponentList } from "@/features/components/ComponentList";
import { useDocumentTitle } from "@/hooks/useDocumentTitle";
import { api, API_URL, ApiError } from "@/lib/api";
import { format, useI18n } from "@/lib/i18n";
import { useByteFormat, useReasonMessage } from "@/features/models/useModelManager";
import type { AspectRatio, CompatibilityResponse, Preferences, ResolutionPreset, StorageInfo, SystemInfo } from "@/lib/types";

const DEFAULTS: Preferences = {
  default_model: "auto",
  default_aspect_ratio: "16:9",
  default_resolution: "480p",
  default_duration_s: 3,
  default_negative_prompt: "",
};
const ASPECTS: AspectRatio[] = ["16:9", "9:16", "1:1"];
const RESOLUTIONS: ResolutionPreset[] = ["360p", "480p", "576p", "720p"];

const fieldClass =
  "w-full rounded-lg border border-line bg-ink-950 px-3 py-2 text-sm text-zinc-100 focus:border-amina-violet/60 focus:outline-none focus:ring-2 focus:ring-amina-violet/20";

type State =
  | { status: "loading" }
  | { status: "offline" }
  | { status: "error"; message: string }
  | { status: "ready"; preferences: Preferences; system: SystemInfo; compatibility: CompatibilityResponse; storage: StorageInfo };

function Card({ title, hint, id, children }: { title: string; hint?: string; id?: string; children: React.ReactNode }) {
  return (
    <section id={id} className="scroll-mt-20 rounded-2xl border border-line bg-ink-900/70 p-5">
      <h2 className="text-sm font-semibold text-white">{title}</h2>
      {hint ? <p className="mt-0.5 text-xs text-zinc-500">{hint}</p> : null}
      <div className="mt-4">{children}</div>
    </section>
  );
}

function PreferencesForm({ initial, compatibility }: { initial: Preferences; compatibility: CompatibilityResponse }) {
  const { dict, formatNumber } = useI18n();
  const t = dict.settings;
  const [form, setForm] = useState<Preferences>(initial);
  const [status, setStatus] = useState<{ state: "idle" | "saving" | "saved" | "error"; message?: string }>({ state: "idle" });

  const update = (patch: Partial<Preferences>) => {
    setForm((previous) => ({ ...previous, ...patch }));
    setStatus({ state: "idle" });
  };

  const save = async () => {
    setStatus({ state: "saving" });
    try {
      setForm(await api.settings.save(form));
      setStatus({ state: "saved" });
    } catch (error) {
      setStatus({ state: "error", message: error instanceof Error ? error.message : String(error) });
    }
  };

  return (
    <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
      <div className="sm:col-span-2">
        <label htmlFor="default-model" className="mb-2 block text-xs font-semibold uppercase tracking-wider text-zinc-400">
          {t.defaultModel}
        </label>
        <select id="default-model" value={form.default_model} onChange={(event) => update({ default_model: event.target.value })} className={fieldClass}>
          <option value="auto">{t.autoModel}</option>
          {compatibility.items.map((item) => (
            <option key={item.model.id} value={item.model.id}>
              {item.model.name} — {dict.dashboard.statuses[item.status]}
            </option>
          ))}
        </select>
      </div>
      <div>
        <label htmlFor="default-aspect" className="mb-2 block text-xs font-semibold uppercase tracking-wider text-zinc-400">
          {dict.studio.format}
        </label>
        <select
          id="default-aspect"
          value={form.default_aspect_ratio}
          onChange={(event) => update({ default_aspect_ratio: event.target.value as AspectRatio })}
          className={fieldClass}
        >
          {ASPECTS.map((aspect) => (
            <option key={aspect} value={aspect}>
              {aspect} · {dict.studio.formats[aspect]}
            </option>
          ))}
        </select>
      </div>
      <div>
        <label htmlFor="default-resolution" className="mb-2 block text-xs font-semibold uppercase tracking-wider text-zinc-400">
          {dict.studio.resolution}
        </label>
        <select
          id="default-resolution"
          value={form.default_resolution}
          onChange={(event) => update({ default_resolution: event.target.value as ResolutionPreset })}
          className={fieldClass}
        >
          {RESOLUTIONS.map((preset) => (
            <option key={preset} value={preset}>
              {preset}
            </option>
          ))}
        </select>
      </div>
      <div className="sm:col-span-2">
        <label htmlFor="default-duration" className="mb-2 block text-xs font-semibold uppercase tracking-wider text-zinc-400">
          {dict.studio.duration} · {format(dict.common.seconds, { value: formatNumber(form.default_duration_s) })}
        </label>
        <input
          id="default-duration"
          type="range"
          min={0.5}
          max={10}
          step={0.5}
          value={form.default_duration_s}
          onChange={(event) => update({ default_duration_s: Number(event.target.value) })}
          className="w-full accent-amina-violet"
        />
      </div>
      <div className="sm:col-span-2">
        <label htmlFor="default-negative" className="mb-2 block text-xs font-semibold uppercase tracking-wider text-zinc-400">
          {dict.studio.negativePrompt}
        </label>
        <textarea
          id="default-negative"
          rows={2}
          maxLength={1000}
          value={form.default_negative_prompt}
          onChange={(event) => update({ default_negative_prompt: event.target.value })}
          className={`${fieldClass} resize-y`}
        />
      </div>
      <div className="flex flex-wrap items-center gap-3 sm:col-span-2">
        <button
          type="button"
          onClick={save}
          disabled={status.state === "saving"}
          className="inline-flex items-center gap-2 rounded-lg bg-linear-to-r from-amina-violet to-amina-indigo px-4 py-2 text-sm font-semibold text-white hover:opacity-90 disabled:opacity-60"
        >
          <Save className="size-4" aria-hidden="true" />
          {status.state === "saving" ? dict.common.saving : dict.common.save}
        </button>
        <button type="button" onClick={() => update(DEFAULTS)} className="rounded-lg px-3 py-2 text-sm text-zinc-400 hover:text-white">
          {t.reset}
        </button>
        <span className="text-xs" role="status">
          {status.state === "saved" ? <span className="text-emerald-300">{t.saved}</span> : null}
          {status.state === "error" ? <span className="text-rose-300">{format(t.saveError, { message: status.message ?? "" })}</span> : null}
        </span>
      </div>
    </div>
  );
}

function StorageForm({ initial }: { initial: StorageInfo }) {
  const { dict } = useI18n();
  const t = dict.settings;
  const { bytes } = useByteFormat();
  const reasonMessage = useReasonMessage();
  const [storage, setStorage] = useState(initial);
  const [value, setValue] = useState(initial.source === "custom" ? initial.models_dir : "");
  const [status, setStatus] = useState<{ state: "idle" | "saving" | "saved" | "error"; message?: string }>({ state: "idle" });
  const locked = storage.source === "env";

  const save = async (modelsDir: string | null) => {
    setStatus({ state: "saving" });
    try {
      const next = await api.storage.save(modelsDir);
      setStorage(next);
      setValue(next.source === "custom" ? next.models_dir : "");
      setStatus({ state: "saved" });
    } catch (error) {
      const message =
        error instanceof ApiError && error.code
          ? reasonMessage({ code: error.code, params: error.params })
          : error instanceof Error
            ? error.message
            : String(error);
      setStatus({ state: "error", message });
    }
  };

  return (
    <div className="flex flex-col gap-3">
      <div>
        <p className="break-all font-mono text-xs text-zinc-200 sm:text-sm">{storage.models_dir}</p>
        <p className="mt-1 text-xs text-zinc-500">
          {dict.models.source[storage.source]} ·{" "}
          {format(dict.models.storageFree, { free: bytes(storage.free_bytes), reserve: bytes(storage.reserve_bytes) })}
        </p>
      </div>
      {locked ? (
        <p className="text-xs text-amber-200">{dict.models.errors.MODELS_DIR_LOCKED}</p>
      ) : (
        <>
          <label className="flex flex-col gap-1.5">
            <span className="text-xs font-medium uppercase tracking-wide text-zinc-400">{t.storagePath}</span>
            <input
              value={value}
              onChange={(event) => {
                setValue(event.target.value);
                setStatus({ state: "idle" });
              }}
              placeholder={storage.default_models_dir}
              spellCheck={false}
              maxLength={240}
              className={`${fieldClass} font-mono`}
            />
          </label>
          <div className="flex flex-wrap items-center gap-3">
            <button
              type="button"
              onClick={() => save(value.trim() || null)}
              disabled={status.state === "saving"}
              className="inline-flex items-center gap-2 rounded-lg bg-linear-to-r from-amina-violet to-amina-indigo px-4 py-2 text-sm font-semibold text-white hover:opacity-90 disabled:opacity-50"
            >
              <FolderCog className="size-4" aria-hidden="true" />
              {status.state === "saving" ? dict.common.saving : dict.common.save}
            </button>
            {storage.source === "custom" ? (
              <button type="button" onClick={() => save(null)} className="text-sm text-zinc-400 hover:text-white">
                {t.storageUseDefault}
              </button>
            ) : null}
            <Link href="/models" className="inline-flex items-center gap-1.5 text-sm text-amina-blue hover:underline">
              {t.storageManager}
              <ArrowRight className="size-4" aria-hidden="true" />
            </Link>
          </div>
        </>
      )}
      {status.state === "saved" ? <p className="text-xs text-emerald-300" role="status">{t.storageSaved}</p> : null}
      {status.state === "error" ? (
        <p className="text-xs text-rose-200" role="status">
          {format(t.storageError, { message: status.message ?? "" })}
        </p>
      ) : null}
    </div>
  );
}

export function SettingsView() {
  const { dict } = useI18n();
  const t = dict.settings;
  useDocumentTitle(t.title);
  const [state, setState] = useState<State>({ status: "loading" });
  const [attempt, setAttempt] = useState(0);

  useEffect(() => {
    let cancelled = false;
    Promise.all([api.settings.get(), api.system(), api.compatibility(), api.storage.get()])
      .then(
        ([preferences, system, compatibility, storage]) =>
          !cancelled && setState({ status: "ready", preferences, system, compatibility, storage }),
      )
      .catch((error: unknown) => {
        if (cancelled) return;
        if (error instanceof ApiError && error.kind === "offline") setState({ status: "offline" });
        else setState({ status: "error", message: error instanceof Error ? error.message : String(error) });
      });
    return () => {
      cancelled = true;
    };
  }, [attempt]);

  // Lien direct vers une carte (`/settings#components`) : elle n'existe qu'une fois les réglages lus.
  const ready = state.status === "ready";
  useEffect(() => {
    if (ready && window.location.hash) document.getElementById(window.location.hash.slice(1))?.scrollIntoView({ block: "start" });
  }, [ready]);

  return (
    <div className="mx-auto flex max-w-4xl flex-col gap-6">
      <header className="amina-fade-up">
        <h1 className="text-2xl font-semibold text-white sm:text-3xl">{t.title}</h1>
        <p className="mt-1 text-sm text-zinc-400">{t.subtitle}</p>
      </header>

      <Card title={t.languageTitle}>
        <LanguageSwitcher />
      </Card>

      {state.status === "loading" ? <LoadingPanel label={dict.common.loading} /> : null}
      {state.status === "offline" ? <OfflineNotice onRetry={() => setAttempt((value) => value + 1)} /> : null}
      {state.status === "error" ? <ErrorPanel message={state.message} /> : null}

      {state.status === "ready" ? (
        <>
          <Card title={t.componentsTitle} hint={t.componentsHint} id="components">
            <ComponentList />
          </Card>

          <Card title={t.defaultsTitle} hint={t.defaultsHint}>
            <PreferencesForm initial={state.preferences} compatibility={state.compatibility} />
          </Card>

          <Card title={t.storageTitle} hint={t.storageHint} id="models-dir">
            <StorageForm initial={state.storage} />
          </Card>

          <Card title={t.engineTitle}>
            <dl className="grid gap-3 text-sm">
              {[
                [t.apiUrl, API_URL],
                ["Version", state.system.app_version],
                [t.python, state.system.python_version],
                [t.dataDir, state.system.data_dir],
                [t.database, state.system.database_path],
                [t.modelsDir, state.system.models_dir],
              ].map(([label, value]) => (
                <div key={label} className="grid grid-cols-1 gap-1 sm:grid-cols-[12rem_1fr]">
                  <dt className="text-zinc-500">{label}</dt>
                  <dd className="break-all font-mono text-xs text-zinc-200 sm:text-sm">{value}</dd>
                </div>
              ))}
            </dl>
          </Card>

          <Card title={t.hardwareTitle}>
            <Link href="/dashboard" className="inline-flex items-center gap-2 text-sm text-amina-blue hover:underline">
              {t.hardwareLink}
              <ArrowRight className="size-4" aria-hidden="true" />
            </Link>
          </Card>
        </>
      ) : null}
    </div>
  );
}
