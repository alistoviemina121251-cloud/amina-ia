"use client";

import { useCallback, useEffect, useState } from "react";
import { ErrorPanel } from "@/components/OfflineNotice";
import { ComponentCard } from "@/features/components/ComponentCard";
import { useByteFormat } from "@/features/models/useModelManager";
import { api } from "@/lib/api";
import { format, useI18n } from "@/lib/i18n";
import type { ComponentId, ComponentsResponse } from "@/lib/types";

/** Programmes d'AMINA et leur état. `reload` relit la liste sans la faire disparaître. */
function useComponents() {
  const [data, setData] = useState<ComponentsResponse | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [version, setVersion] = useState(0);
  const reload = useCallback(() => setVersion((value) => value + 1), []);

  useEffect(() => {
    let cancelled = false;
    api.components
      .list()
      .then((next) => {
        if (cancelled) return;
        setData(next);
        setError(null);
      })
      .catch((cause: unknown) => !cancelled && setError(cause instanceof Error ? cause.message : String(cause)));
    return () => {
      cancelled = true;
    };
  }, [version]);

  return { data, error, reload };
}

/** Tous les programmes, dans les paramètres. */
export function ComponentList() {
  const { dict } = useI18n();
  const { bytes } = useByteFormat();
  const { data, error, reload } = useComponents();
  if (error) return <ErrorPanel message={error} />;
  if (!data) return <p className="text-sm text-zinc-500">{dict.common.loading}</p>;
  return (
    <div className="flex flex-col gap-3">
      {data.items.map((item) => (
        <ComponentCard key={item.id} item={item} onChanged={reload} />
      ))}
      <p className="break-all text-xs text-zinc-500">{format(dict.components.folder, { folder: data.folder, free: bytes(data.free_bytes) })}</p>
    </div>
  );
}

/** Dans une page qui a besoin d'un programme absent : pourquoi, et le bouton pour l'installer tout de suite. */
export function MissingComponent({ id, title, help, onInstalled }: { id: ComponentId; title: string; help: string; onInstalled?: () => void }) {
  const { data, error, reload } = useComponents();
  const changed = useCallback(() => {
    reload();
    onInstalled?.();
  }, [reload, onInstalled]);
  const item = data?.items.find((component) => component.id === id);
  if (item?.status === "installed" || item?.status === "included") return null;
  return (
    <section className="rounded-2xl border border-amber-400/30 bg-amber-400/5 p-5">
      <h2 className="font-semibold text-white">{title}</h2>
      <p className="mt-1 mb-4 text-sm text-zinc-300">{help}</p>
      {error ? <ErrorPanel message={error} /> : null}
      {item ? <ComponentCard item={item} onChanged={changed} /> : null}
    </section>
  );
}
