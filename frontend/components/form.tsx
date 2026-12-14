"use client";

import { useId } from "react";

/** Champs partagés par les studios. */

export const fieldClass =
  "w-full rounded-lg border border-line bg-ink-950 px-3 py-2 text-sm text-zinc-100 placeholder:text-zinc-600 focus:border-amina-violet/60 focus:outline-none focus:ring-2 focus:ring-amina-violet/20";

export const primaryButtonClass =
  "inline-flex items-center gap-2 rounded-lg bg-linear-to-r from-amina-violet via-amina-indigo to-amina-blue px-4 py-2 text-sm font-semibold text-white shadow-lg shadow-amina-violet/20 transition-opacity hover:opacity-90 disabled:cursor-not-allowed disabled:opacity-50 disabled:shadow-none";

export const secondaryButtonClass =
  "inline-flex items-center gap-2 rounded-lg border border-line bg-white/10 px-4 py-2 text-sm font-semibold text-white transition-colors hover:bg-white/15 disabled:opacity-60";

export const smallButtonClass =
  "inline-flex items-center gap-1.5 rounded-lg border border-line px-3 py-1.5 text-sm text-zinc-300 transition-colors hover:border-white/20 hover:text-white disabled:opacity-50";

export function Label({ htmlFor, children }: { htmlFor?: string; children: React.ReactNode }) {
  return (
    <label htmlFor={htmlFor} className="mb-2 block text-xs font-semibold uppercase tracking-wider text-zinc-400">
      {children}
    </label>
  );
}

export function Chip({ active, onClick, children }: { active: boolean; onClick: () => void; children: React.ReactNode }) {
  return (
    <button
      type="button"
      onClick={onClick}
      aria-pressed={active}
      className={`rounded-lg border px-3 py-1.5 text-sm transition-colors ${
        active
          ? "border-amina-violet/60 bg-amina-violet/15 text-white"
          : "border-line bg-ink-950 text-zinc-300 hover:border-white/20 hover:text-white"
      }`}
    >
      {children}
    </button>
  );
}

/** Choix unique sous forme de boutons, avec son titre. */
export function ChipGroup<T extends string>({
  label,
  value,
  options,
  labels,
  onChange,
}: {
  label: string;
  value: T;
  options: readonly T[];
  labels: Record<string, string>;
  onChange: (value: T) => void;
}) {
  const id = useId();
  return (
    <div role="group" aria-labelledby={id}>
      <p id={id} className="mb-2 text-xs font-semibold uppercase tracking-wider text-zinc-400">
        {label}
      </p>
      <div className="flex flex-wrap gap-2">
        {options.map((option) => (
          <Chip key={option} active={option === value} onClick={() => onChange(option)}>
            {labels[option] ?? option}
          </Chip>
        ))}
      </div>
    </div>
  );
}

export function Slider({
  label,
  value,
  display,
  min,
  max,
  step,
  onChange,
}: {
  label: string;
  value: number;
  display: string;
  min: number;
  max: number;
  step: number;
  onChange: (value: number) => void;
}) {
  const id = useId();
  return (
    <div>
      <div className="mb-1 flex items-center justify-between gap-2 text-xs">
        <label htmlFor={id} className="font-medium text-zinc-400">
          {label}
        </label>
        <span className="whitespace-nowrap tabular-nums text-zinc-200">{display}</span>
      </div>
      <input
        id={id}
        type="range"
        min={min}
        max={max}
        step={step}
        value={value}
        aria-valuetext={display}
        onChange={(event) => onChange(Number(event.target.value))}
        className="w-full accent-amina-violet"
      />
    </div>
  );
}

export function ColorField({ label, value, onChange }: { label: string; value: string; onChange: (value: string) => void }) {
  const id = useId();
  return (
    <div className="flex items-center gap-2 rounded-lg border border-line bg-ink-950 px-2 py-1.5">
      <input
        id={id}
        type="color"
        value={value}
        onChange={(event) => onChange(event.target.value)}
        className="size-7 shrink-0 cursor-pointer rounded border-0 bg-transparent p-0"
      />
      <label htmlFor={id} className="truncate text-xs text-zinc-300">
        {label}
      </label>
    </div>
  );
}
