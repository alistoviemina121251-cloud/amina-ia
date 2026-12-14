"use client";

import { useEffect, useMemo, useState } from "react";
import { api } from "@/lib/api";
import type { Asset, AssetRequest, CharacterSpec } from "@/lib/types";

const requests = new Map<string, Promise<Asset>>();

/** Couleurs d'un personnage, par nom de champ : appliquées par la vue 3D, sans refaire le modèle. */
export const COLOR_FIELDS = ["skin", "eyes", "hair", "top", "bottom", "shoes", "accent"] as const;

export function colorsOf(spec: CharacterSpec): Record<string, string> {
  return Object.fromEntries(COLOR_FIELDS.map((field) => [field, spec[field]]));
}

/** Demande sans couleurs : deux personnages de même forme partagent le même modèle. */
export function characterRequest(spec: CharacterSpec): AssetRequest {
  const neutral = Object.fromEntries(COLOR_FIELDS.map((field) => [field, "#808080"]));
  return { character: { ...spec, ...neutral } };
}

function fetchAsset(key: string): Promise<Asset> {
  let asset = requests.get(key);
  if (!asset) {
    asset = api.threeD.buildAsset(JSON.parse(key) as AssetRequest);
    // Un échec n'est pas gardé : la demande suivante réessaie.
    asset.catch(() => requests.delete(key));
    requests.set(key, asset);
  }
  return asset;
}

export type Assets = {
  /** Adresse du fichier GLB d'un élément, ou undefined tant que Blender le construit. */
  url: (request: AssetRequest) => string | undefined;
  building: number;
  error: unknown;
};

/**
 * Éléments 3D demandés par une page. Blender ne construit chaque forme qu'une fois (environ 1 à 5 s selon la charge du PC) ; ensuite c'est immédiat.
 * Le court délai évite de construire toutes les étapes intermédiaires d'un curseur que l'on fait glisser.
 */
export function useAssets(wanted: AssetRequest[], enabled: boolean, attempt = 0): Assets {
  const list = JSON.stringify([...new Set(wanted.map((request) => JSON.stringify(request)))].sort());
  const [ready, setReady] = useState<Record<string, string>>({});
  const [failure, setFailure] = useState<{ list: string; attempt: number; error: unknown } | null>(null);

  useEffect(() => {
    if (!enabled) return;
    let cancelled = false;
    const timer = window.setTimeout(() => {
      for (const key of JSON.parse(list) as string[]) {
        fetchAsset(key)
          .then((asset) => !cancelled && setReady((previous) => (previous[key] ? previous : { ...previous, [key]: api.threeD.assetUrl(asset.id) })))
          .catch((error: unknown) => !cancelled && setFailure({ list, attempt, error }));
      }
    }, 300);
    return () => {
      cancelled = true;
      window.clearTimeout(timer);
    };
  }, [list, enabled, attempt]);

  return useMemo(
    () => ({
      url: (request) => ready[JSON.stringify(request)],
      building: enabled ? (JSON.parse(list) as string[]).filter((key) => !ready[key]).length : 0,
      error: failure?.list === list && failure.attempt === attempt ? failure.error : null,
    }),
    [ready, list, enabled, failure, attempt],
  );
}
