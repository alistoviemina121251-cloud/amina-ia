"use client";

import { useState } from "react";
import Image from "next/image";
import Link from "next/link";
import { Plus, UserRound } from "lucide-react";
import { LibraryCard, StudioHeader, useOpenedItem } from "@/components/library";
import { primaryButtonClass } from "@/components/form";
import { ErrorPanel } from "@/components/OfflineNotice";
import { CharacterEditor } from "@/features/characters/CharacterEditor";
import { useErrorMessage } from "@/features/models/useModelManager";
import { LibraryGate, type Library } from "@/features/three-d/library";
import { useDocumentTitle } from "@/hooks/useDocumentTitle";
import { api } from "@/lib/api";
import { useI18n } from "@/lib/i18n";

const NEW = "/characters?character=new";

/** Galerie des personnages. `?character=<id>` en ouvre un, `?character=new&preset=<id>` part d'un modèle. */
export function CharactersView() {
  const { dict } = useI18n();
  const opened = useOpenedItem("character");
  const preset = useOpenedItem("preset").id;
  useDocumentTitle(dict.threeD.characters.title);

  return (
    <LibraryGate>
      {(library, reload) => {
        if (opened.id === null) return <Gallery library={library} reload={reload} />;
        const character = library.characters.find((item) => item.id === opened.id) ?? null;
        const model = library.options.character_presets.find((item) => item.id === preset) ?? library.options.character_presets[0];
        if (!character && !opened.isNew) return <ErrorPanel message={dict.library.notFound} />;
        return (
          <CharacterEditor
            key={opened.key}
            options={library.options}
            character={character}
            initialSpec={character?.spec ?? model.spec}
            initialName={character?.name ?? (preset ? model.name : dict.threeD.characters.defaultName)}
            onSaved={(saved, created) => {
              if (created) opened.onCreated(saved.id);
              reload();
            }}
          />
        );
      }}
    </LibraryGate>
  );
}

function Gallery({ library, reload }: { library: Library; reload: () => void }) {
  const { dict } = useI18n();
  const t = dict.threeD.characters;
  const errorMessage = useErrorMessage();
  const [error, setError] = useState<string | null>(null);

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
      <StudioHeader icon={UserRound} title={t.title} subtitle={t.subtitle}>
        <Link href={NEW} className={primaryButtonClass}>
          <Plus className="size-4" aria-hidden="true" />
          {t.create}
        </Link>
      </StudioHeader>
      {error ? <ErrorPanel message={error} /> : null}

      <section className="flex flex-col gap-4">
        <h2 className="text-lg font-semibold text-white">{t.mine}</h2>
        {library.characters.length === 0 ? (
          <p className="rounded-2xl border border-dashed border-white/15 bg-ink-900/40 p-8 text-center text-sm text-zinc-400">{t.empty}</p>
        ) : (
          <ul className="grid grid-cols-1 gap-4 sm:grid-cols-2 xl:grid-cols-3">
            {library.characters.map((character) => (
              <LibraryCard
                key={character.id}
                name={character.name}
                detail={t.speciesLabels[character.spec.species]}
                updatedAt={character.updated_at}
                thumbnail={character.thumbnail}
                icon={UserRound}
                href={`/characters?character=${encodeURIComponent(character.id)}`}
                onDuplicate={() =>
                  run(() =>
                    api.threeD.characters.create({
                      name: `${character.name} ${dict.common.copySuffix}`.slice(0, 60),
                      spec: character.spec,
                      thumbnail: character.thumbnail,
                    }),
                  )
                }
                onDelete={() => run(() => api.threeD.characters.remove(character.id))}
              />
            ))}
          </ul>
        )}
      </section>

      <section className="flex flex-col gap-4">
        <div>
          <h2 className="text-lg font-semibold text-white">{t.presets}</h2>
          <p className="text-xs text-zinc-500">{t.presetsHint}</p>
        </div>
        <ul className="grid grid-cols-2 gap-4 sm:grid-cols-3 xl:grid-cols-6">
          {library.options.character_presets.map((preset) => (
            <li key={preset.id}>
              <Link
                href={`${NEW}&preset=${encodeURIComponent(preset.id)}`}
                className="block overflow-hidden rounded-2xl border border-line bg-ink-900/70 transition-colors hover:border-amina-violet/50"
              >
                <Image src={`/3d/character-${preset.id}.webp`} alt="" width={320} height={320} unoptimized className="aspect-square w-full object-cover" />
                <span className="block px-3 py-2 text-sm text-zinc-200">
                  {preset.name}
                  <span className="block text-xs text-zinc-500">{t.speciesLabels[preset.spec.species]}</span>
                </span>
              </Link>
            </li>
          ))}
        </ul>
      </section>
    </>
  );
}
