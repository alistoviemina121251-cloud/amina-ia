"use client";

import type { ViewerItem, ViewerScene } from "@/features/three-d/sceneViewer";
import { characterRequest, colorsOf, type Assets } from "@/features/three-d/useAssets";
import { usePlan } from "@/hooks/usePlan";
import { api } from "@/lib/api";
import type { AssetRequest, Character, EnvironmentPreset, SceneCharacter, ScenePlan, SceneProp, SceneSpec } from "@/lib/types";

export const CHARACTER_RANGE = 8;
export const PROP_RANGE = 12;

export const clamp = (value: number, limit: number) => Math.round(Math.max(-limit, Math.min(limit, value)) * 100) / 100;

export function newScene(preset: EnvironmentPreset): SceneSpec {
  return {
    environment: { preset, time: "day", seed: 1, density: 1 },
    characters: [],
    props: [],
    camera: { move: "static", distance: 4.5, height: 1.5, angle: 15, depth_of_field: true },
    duration_s: 5,
    aspect_ratio: "16:9",
    resolution: "720p",
    quality: "standard",
  };
}

/** Place libre à côté des personnages déjà présents. */
export function placeCharacter(id: string, others: SceneCharacter[]): SceneCharacter {
  const spots = [0, 1.1, -1.1, 2.2, -2.2, 3.3, -3.3];
  const x = spots.find((spot) => others.every((item) => Math.hypot(item.x - spot, item.y) > 0.8)) ?? 0;
  return { character_id: id, animation: "idle", advance: true, x, y: 0, rotation: 0 };
}

/** Place libre derrière les personnages, en arc de cercle. */
export function placeProp(kind: string, color: string, others: SceneProp[]): SceneProp {
  let spot = { x: 2, y: 2 };
  for (let i = 0; i < 24; i += 1) {
    const radius = 3 + Math.floor(i / 6) * 2;
    const angle = ((35 + ((i * 2) % 6) * 22 + Math.floor((i % 6) / 3) * 11) * Math.PI) / 180;
    spot = { x: clamp(Math.cos(angle) * radius, PROP_RANGE), y: clamp(Math.sin(angle) * radius, PROP_RANGE) };
    if (others.every((item) => Math.hypot(item.x - spot.x, item.y - spot.y) > 1.5)) break;
  }
  return { kind, color, ...spot, rotation: 0, scale: 1 };
}

/** Trajets, lumière et vérifications calculés par le moteur local. */
export const useScenePlan = (spec: SceneSpec) => usePlan(spec, api.threeD.scenes.plan);

const propRequest = (prop: SceneProp): AssetRequest => ({ prop: { kind: prop.kind, color: "#808080" } });

/** Tous les modèles dont la scène a besoin. */
export function sceneRequests(spec: SceneSpec, characters: Character[]): AssetRequest[] {
  const cast = spec.characters.flatMap((item) => characters.find((character) => character.id === item.character_id) ?? []);
  return [{ environment: spec.environment }, ...cast.map((character) => characterRequest(character.spec)), ...spec.props.map(propRequest)];
}

/** Scène à afficher : positions de la page (immédiates), trajets du moteur, modèles de Blender. */
export function buildViewerScene(spec: SceneSpec, plan: ScenePlan | undefined, characters: Character[], assets: Assets): ViewerScene | null {
  if (!plan) return null;
  const items: ViewerItem[] = [];
  spec.characters.forEach((item, index) => {
    const character = characters.find((candidate) => candidate.id === item.character_id);
    if (!character) return;
    items.push({
      key: `character:${index}`,
      url: assets.url(characterRequest(character.spec)) ?? null,
      x: item.x,
      y: item.y,
      z: plan.character_z[index] ?? 0,
      rotation: item.rotation,
      scale: 1,
      colors: colorsOf(character.spec),
      animation: item.animation,
      travel: plan.travel[index] ?? 0,
    });
  });
  spec.props.forEach((prop, index) => {
    items.push({
      key: `prop:${index}`,
      url: assets.url(propRequest(prop)) ?? null,
      kind: prop.kind,
      x: prop.x,
      y: prop.y,
      z: plan.prop_z[index] ?? 0,
      rotation: prop.rotation,
      scale: prop.scale,
      colors: { color: prop.color },
    });
  });
  return {
    environmentUrl: assets.url({ environment: spec.environment }),
    lighting: plan.lighting,
    items,
    shot: { keys: plan.camera_keys, fps: plan.fps, frames: plan.frames },
  };
}
