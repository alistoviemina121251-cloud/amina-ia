"use client";

import { useState } from "react";
import Link from "next/link";
import { Film, Plus } from "lucide-react";
import { primaryButtonClass } from "@/components/form";
import { LibraryCard, RemoteGate, StudioHeader, useOpenedItem, useRemote } from "@/components/library";
import { ErrorPanel } from "@/components/OfflineNotice";
import { MissingComponent } from "@/features/components/ComponentList";
import { useClock } from "@/features/audio/parts";
import { useErrorMessage } from "@/features/models/useModelManager";
import { MontageEditor } from "@/features/montage/MontageEditor";
import { emptyMontage, montageFrom } from "@/features/montage/montageState";
import { place, totalFrames } from "@/features/montage/timeline";
import { useDocumentTitle } from "@/hooks/useDocumentTitle";
import { api } from "@/lib/api";
import { format, useI18n } from "@/lib/i18n";
import type { AudioClip, Montage, MontageOptions, Video } from "@/lib/types";

export type MontageLibrary = { options: MontageOptions; montages: Montage[]; videos: Video[]; sounds: AudioClip[] };

const loadLibrary = async (): Promise<MontageLibrary> => {
  const [options, montages, videos, sounds] = await Promise.all([api.montage.options(), api.montage.list(), api.videos.list(), api.audio.clips.list()]);
  return { options, montages, videos, sounds };
};

/** Galerie des montages. `?montage=<id>` en ouvre un, `?montage=new&video=<id>` en commence un avec cette vidéo. */
export function MontagesView() {
  const { dict } = useI18n();
  const t = dict.montage;
  const opened = useOpenedItem("montage");
  const first = useOpenedItem("video").id;
  useDocumentTitle(t.title);

  return (
    <RemoteGate remote={useRemote(loadLibrary)}>
      {(library, reload) => {
        const montage = library.montages.find((item) => item.id === opened.id) ?? null;
        const video = library.videos.find((item) => item.id === first);
        return (
          <>
            {library.options.media_ready ? null : (
              <MissingComponent id="media" title={t.missingMedia.title} help={t.missingMedia.help} onInstalled={reload} />
            )}
            {opened.id === null ? (
              <Gallery library={library} reload={reload} />
            ) : !montage && !opened.isNew ? (
              <ErrorPanel message={dict.library.notFound} />
            ) : (
              <MontageEditor
                key={opened.key}
                library={library}
                reload={reload}
                montage={montage}
                initialSpec={montage?.spec ?? (video ? montageFrom(video) : emptyMontage())}
                initialName={montage?.name ?? t.defaultName}
                onCreated={opened.onCreated}
              />
            )}
          </>
        );
      }}
    </RemoteGate>
  );
}

function Gallery({ library, reload }: { library: MontageLibrary; reload: () => void }) {
  const { dict } = useI18n();
  const t = dict.montage;
  const clock = useClock();
  const errorMessage = useErrorMessage();
  const [error, setError] = useState<string | null>(null);
  const videos = new Map(library.videos.map((video) => [video.id, video]));

  const run = async (action: () => Promise<unknown>) => {
    setError(null);
    try {
      await action();
      reload();
    } catch (cause) {
      setError(errorMessage(cause));
    }
  };

  return (
    <>
      <StudioHeader icon={Film} title={t.title} subtitle={t.subtitle}>
        <Link href="/editor?montage=new" className={primaryButtonClass}>
          <Plus className="size-4" aria-hidden="true" />
          {t.create}
        </Link>
      </StudioHeader>
      {error ? <ErrorPanel message={error} /> : null}
      <section className="flex flex-col gap-4">
        <h2 className="text-lg font-semibold text-white">{t.mine}</h2>
        {library.montages.length === 0 ? (
          <p className="rounded-2xl border border-dashed border-white/15 bg-ink-900/40 p-8 text-center text-sm text-zinc-400">{library.videos.length > 0 ? t.empty : t.emptyLibrary}</p>
        ) : (
          <ul className="grid grid-cols-1 gap-4 sm:grid-cols-2 xl:grid-cols-3">
            {library.montages.map((montage) => {
              const { spec } = montage;
              const frames = totalFrames(place(spec.clips, videos, spec.fps, ...library.options.sizes[spec.resolution][spec.aspect_ratio]));
              return (
                <LibraryCard
                  key={montage.id}
                  name={montage.name}
                  detail={format(t.detail, { aspect: spec.aspect_ratio, resolution: spec.resolution, count: spec.clips.length, time: clock(frames / spec.fps) })}
                  updatedAt={montage.updated_at}
                  thumbnail={montage.thumbnail}
                  icon={Film}
                  href={`/editor?montage=${encodeURIComponent(montage.id)}`}
                  onDuplicate={() =>
                    run(() => api.montage.create({ name: `${montage.name} ${dict.common.copySuffix}`.slice(0, 120), spec, thumbnail: montage.thumbnail }))
                  }
                  onDelete={() => run(() => api.montage.remove(montage.id))}
                />
              );
            })}
          </ul>
        )}
      </section>
    </>
  );
}
