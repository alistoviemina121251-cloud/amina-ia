"use client";

import { RemoteGate, useRemote } from "@/components/library";
import { MissingComponent } from "@/features/components/ComponentList";
import { api } from "@/lib/api";
import { useI18n } from "@/lib/i18n";
import type { Character, Scene, ThreeDOptions } from "@/lib/types";

/** Bibliothèque commune aux deux studios 3D. */
export type Library = { options: ThreeDOptions; characters: Character[]; scenes: Scene[] };

const loadLibrary = async (): Promise<Library> => {
  const [options, characters, scenes] = await Promise.all([api.threeD.options(), api.threeD.characters.list(), api.threeD.scenes.list()]);
  return { options, characters, scenes };
};

/** Attend la bibliothèque, puis affiche la page. */
export function LibraryGate({ children }: { children: (library: Library, reload: () => void) => React.ReactNode }) {
  return (
    <RemoteGate remote={useRemote(loadLibrary)}>
      {(library, reload) => (
        <>
          {library.options.status.installed ? null : <MissingBlender onInstalled={reload} />}
          {children(library, reload)}
        </>
      )}
    </RemoteGate>
  );
}

function MissingBlender({ onInstalled }: { onInstalled: () => void }) {
  const t = useI18n().dict.threeD.missingBlender;
  return <MissingComponent id="blender" title={t.title} help={t.help} onInstalled={onInstalled} />;
}

/** Image fournie avec un modèle de départ, pour la vignette de sa copie. Sans image, la copie reste utilisable. */
export async function presetThumbnail(id: string): Promise<string | null> {
  try {
    const response = await fetch(`/3d/character-${id}.webp`);
    if (!response.ok) return null;
    const blob = await response.blob();
    return await new Promise((resolve) => {
      const reader = new FileReader();
      reader.onload = () => resolve(String(reader.result));
      reader.onerror = () => resolve(null);
      reader.readAsDataURL(blob);
    });
  } catch {
    return null;
  }
}
