"use client";

import { useCallback, useEffect, useState } from "react";
import Link from "next/link";
import { useSearchParams } from "next/navigation";
import { ArrowLeft, Copy, FolderOpen, Trash, type LucideIcon } from "lucide-react";
import { smallButtonClass } from "@/components/form";
import { ErrorPanel, LoadingPanel, OfflineNotice } from "@/components/OfflineNotice";
import { ApiError } from "@/lib/api";
import { format, useI18n } from "@/lib/i18n";

/** Éléments communs aux pages qui enregistrent des créations modifiables : personnages, scènes et montages. */

type RemoteState<Data> = { status: "loading" } | { status: "offline" } | { status: "error"; message: string } | { status: "ready"; data: Data };

/** Données du moteur, relues sur demande sans faire disparaître la page. `load` doit être une fonction stable. */
export function useRemote<Data>(load: () => Promise<Data>) {
  const [state, setState] = useState<RemoteState<Data>>({ status: "loading" });
  const [version, setVersion] = useState(0);
  const reload = useCallback(() => setVersion((value) => value + 1), []);

  useEffect(() => {
    let cancelled = false;
    load()
      .then((data) => !cancelled && setState({ status: "ready", data }))
      .catch((error: unknown) => {
        if (cancelled) return;
        if (error instanceof ApiError && error.kind === "offline") setState({ status: "offline" });
        else setState({ status: "error", message: error instanceof Error ? error.message : String(error) });
      });
    return () => {
      cancelled = true;
    };
  }, [load, version]);

  return { state, reload };
}

/** Attend les données, puis affiche la page. */
export function RemoteGate<Data>({
  remote: { state, reload },
  children,
}: {
  remote: ReturnType<typeof useRemote<Data>>;
  children: (data: Data, reload: () => void) => React.ReactNode;
}) {
  const { dict } = useI18n();
  if (state.status === "loading") return <LoadingPanel label={dict.common.loading} />;
  if (state.status === "offline") return <OfflineNotice onRetry={reload} />;
  if (state.status === "error") return <ErrorPanel message={state.message} />;
  return <div className="mx-auto flex max-w-7xl flex-col gap-6">{children(state.data, reload)}</div>;
}

/**
 * Élément ouvert, d'après l'adresse (`?scene=<id>` ou `?scene=new`). `key` change à chaque nouvelle adresse, donc
 * l'éditeur repart de zéro, sauf au premier enregistrement : l'adresse passe alors de « new » à l'identifiant réel et
 * l'éditeur reste en place. `isNew` : rien à trouver dans la bibliothèque, ou pas encore.
 */
export function useOpenedItem(param: string) {
  const params = useSearchParams();
  const id = params.get(param);
  const address = params.toString();
  const [visit, setVisit] = useState({ address, key: 0 });
  const [created, setCreated] = useState<{ id: string; pending: boolean } | null>(null);
  if (address !== visit.address) {
    const justCreated = created !== null && created.pending && id === created.id;
    setVisit({ address, key: justCreated ? visit.key : visit.key + 1 });
    if (justCreated) setCreated({ id: created.id, pending: false });
  }
  const onCreated = useCallback(
    (newId: string) => {
      setCreated({ id: newId, pending: true });
      window.history.replaceState(null, "", `?${param}=${encodeURIComponent(newId)}`);
    },
    [param],
  );
  return { id, key: visit.key, isNew: id === "new" || id === created?.id, onCreated };
}

export function StudioHeader({ icon: Icon, title, subtitle, back, children }: { icon: LucideIcon; title: string; subtitle: string; back?: string; children?: React.ReactNode }) {
  const { dict } = useI18n();
  return (
    <header className="amina-fade-up flex flex-wrap items-start justify-between gap-4">
      <div className="flex items-start gap-4">
        <span className="grid size-11 shrink-0 place-items-center rounded-xl bg-linear-to-br from-amina-violet/40 to-amina-blue/30 ring-1 ring-white/10">
          <Icon className="size-5 text-white" aria-hidden="true" />
        </span>
        <div>
          <h1 className="text-2xl font-semibold text-white sm:text-3xl">{title}</h1>
          <p className="mt-1 max-w-2xl text-sm text-zinc-400">{subtitle}</p>
        </div>
      </div>
      <div className="flex flex-wrap gap-2">
        {back ? (
          <Link href={back} className={smallButtonClass}>
            <ArrowLeft className="size-4" aria-hidden="true" />
            {dict.library.back}
          </Link>
        ) : null}
        {children}
      </div>
    </header>
  );
}

/** Carte d'un élément enregistré (personnage, scène, montage), avec son image. */
export function LibraryCard({
  name,
  detail,
  updatedAt,
  thumbnail,
  icon: Icon,
  href,
  onDuplicate,
  onDelete,
}: {
  name: string;
  detail: string;
  updatedAt: string;
  thumbnail: string | null;
  icon: LucideIcon;
  href: string;
  onDuplicate: () => Promise<void>;
  onDelete: () => Promise<void>;
}) {
  const { dict, formatDate } = useI18n();
  const [confirming, setConfirming] = useState(false);
  const [busy, setBusy] = useState(false);

  const run = async (action: () => Promise<void>) => {
    setBusy(true);
    try {
      await action();
    } finally {
      setBusy(false);
      setConfirming(false);
    }
  };

  return (
    <li className="flex flex-col overflow-hidden rounded-2xl border border-line bg-ink-900/70">
      <Link href={href} className="relative block aspect-video shrink-0 bg-ink-950" aria-label={`${dict.common.open} : ${name}`}>
        {thumbnail ? (
          // Image locale minuscule (data:), déjà à la bonne taille : l'optimiseur d'images n'apporterait rien.
          // eslint-disable-next-line @next/next/no-img-element
          <img src={thumbnail} alt="" className="absolute inset-0 size-full object-cover" />
        ) : (
          <span className="grid size-full place-items-center">
            <Icon className="size-8 text-zinc-600" aria-hidden="true" />
          </span>
        )}
      </Link>
      <div className="flex flex-1 flex-col gap-2 p-4">
        <h3 className="truncate font-semibold text-white" title={name}>
          {name}
        </h3>
        <p className="text-xs text-zinc-400">{detail}</p>
        <p className="text-xs text-zinc-500">{format(dict.library.updatedAt, { date: formatDate(updatedAt) })}</p>
        <div className="mt-auto flex flex-wrap items-center gap-2 pt-2">
          <Link
            href={href}
            className="inline-flex items-center gap-1.5 rounded-lg bg-amina-violet/20 px-3 py-1.5 text-sm font-medium text-white ring-1 ring-amina-violet/40 hover:bg-amina-violet/30"
          >
            <FolderOpen className="size-4" aria-hidden="true" />
            {dict.common.open}
          </Link>
          <button type="button" disabled={busy} onClick={() => run(onDuplicate)} className={smallButtonClass}>
            <Copy className="size-4" aria-hidden="true" />
            {dict.common.duplicate}
          </button>
          {confirming ? (
            <>
              <button
                type="button"
                disabled={busy}
                onClick={() => run(onDelete)}
                className="inline-flex items-center gap-1.5 rounded-lg bg-rose-500/20 px-3 py-1.5 text-sm font-medium text-rose-100 ring-1 ring-rose-500/40 hover:bg-rose-500/30 disabled:opacity-50"
              >
                <Trash className="size-4" aria-hidden="true" />
                {dict.common.confirmDelete}
              </button>
              <button type="button" onClick={() => setConfirming(false)} className="px-2 py-1.5 text-sm text-zinc-400 hover:text-white">
                {dict.common.cancel}
              </button>
            </>
          ) : (
            <button
              type="button"
              onClick={() => setConfirming(true)}
              className="inline-flex items-center gap-1.5 rounded-lg px-3 py-1.5 text-sm text-zinc-400 hover:text-rose-200"
            >
              <Trash className="size-4" aria-hidden="true" />
              {dict.common.delete}
            </button>
          )}
        </div>
      </div>
    </li>
  );
}
