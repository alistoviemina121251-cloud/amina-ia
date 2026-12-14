"use client";

import { useState } from "react";
import Image from "next/image";
import Link from "next/link";
import { Mountain } from "lucide-react";
import { LibraryCard, StudioHeader, useOpenedItem } from "@/components/library";
import { ErrorPanel } from "@/components/OfflineNotice";
import { useErrorMessage } from "@/features/models/useModelManager";
import { SceneEditor } from "@/features/scenes/SceneEditor";
import { newScene } from "@/features/scenes/sceneState";
import { LibraryGate, type Library } from "@/features/three-d/library";
import { useDocumentTitle } from "@/hooks/useDocumentTitle";
import { api } from "@/lib/api";
import { format, useI18n } from "@/lib/i18n";

/** Galerie des scènes. `?scene=<id>` en ouvre une, `?scene=new&set=<décor>` en commence une. */
export function ScenesView() {
  const { dict } = useI18n();
  const opened = useOpenedItem("scene");
  const set = useOpenedItem("set").id;
  useDocumentTitle(dict.threeD.scenes.title);

  return (
    <LibraryGate>
      {(library, reload) => {
        if (opened.id === null) return <Gallery library={library} reload={reload} />;
        const scene = library.scenes.find((item) => item.id === opened.id) ?? null;
        if (!scene && !opened.isNew) return <ErrorPanel message={dict.library.notFound} />;
        const preset = library.options.environments.find((item) => item === set) ?? library.options.environments[0];
        return (
          <SceneEditor
            key={opened.key}
            library={library}
            reload={reload}
            scene={scene}
            initialSpec={scene?.spec ?? newScene(preset)}
            initialName={scene?.name ?? dict.threeD.scenes.defaultName}
            onCreated={opened.onCreated}
          />
        );
      }}
    </LibraryGate>
  );
}

function Gallery({ library, reload }: { library: Library; reload: () => void }) {
  const { dict, formatNumber } = useI18n();
  const t = dict.threeD.scenes;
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
      <StudioHeader icon={Mountain} title={t.title} subtitle={t.subtitle} />
      {error ? <ErrorPanel message={error} /> : null}

      <section className="flex flex-col gap-4">
        <h2 className="text-lg font-semibold text-white">{t.start}</h2>
        <ul className="grid grid-cols-2 gap-4 md:grid-cols-3">
          {library.options.environments.map((environment) => (
            <li key={environment}>
              <Link
                href={`/scenes?scene=new&set=${environment}`}
                className="block overflow-hidden rounded-2xl border border-line bg-ink-900/70 transition-colors hover:border-amina-violet/50"
              >
                <Image src={`/3d/set-${environment}.webp`} alt="" width={640} height={360} unoptimized className="aspect-video w-full object-cover" />
                <span className="block px-3 py-2 text-sm text-zinc-200">{t.environments[environment]}</span>
              </Link>
            </li>
          ))}
        </ul>
      </section>

      <section className="flex flex-col gap-4">
        <h2 className="text-lg font-semibold text-white">{t.mine}</h2>
        {library.scenes.length === 0 ? (
          <p className="rounded-2xl border border-dashed border-white/15 bg-ink-900/40 p-8 text-center text-sm text-zinc-400">{t.empty}</p>
        ) : (
          <ul className="grid grid-cols-1 gap-4 sm:grid-cols-2 xl:grid-cols-3">
            {library.scenes.map((scene) => (
              <LibraryCard
                key={scene.id}
                name={scene.name}
                detail={format(t.detail, {
                  environment: t.environments[scene.spec.environment.preset],
                  characters: scene.spec.characters.length,
                  duration: format(dict.common.seconds, { value: formatNumber(scene.spec.duration_s) }),
                })}
                updatedAt={scene.updated_at}
                thumbnail={scene.thumbnail}
                icon={Mountain}
                href={`/scenes?scene=${encodeURIComponent(scene.id)}`}
                onDuplicate={() =>
                  run(() =>
                    api.threeD.scenes.create({
                      name: `${scene.name} ${dict.common.copySuffix}`.slice(0, 120),
                      spec: scene.spec,
                      thumbnail: scene.thumbnail,
                    }),
                  )
                }
                onDelete={() => run(() => api.threeD.scenes.remove(scene.id))}
              />
            ))}
          </ul>
        )}
      </section>
    </>
  );
}
