"use client";

import { useMemo, useRef, useState } from "react";
import { Dices, Save, UserRound } from "lucide-react";
import { StudioHeader } from "@/components/library";
import { ChipGroup, ColorField, fieldClass, Label, primaryButtonClass, Slider, smallButtonClass } from "@/components/form";
import { useErrorMessage } from "@/features/models/useModelManager";
import { ExportPanel } from "@/features/three-d/ExportPanel";
import { isRendering, useRender } from "@/features/three-d/RenderContext";
import type { ViewerScene } from "@/features/three-d/sceneViewer";
import { characterRequest, colorsOf, useAssets, type COLOR_FIELDS } from "@/features/three-d/useAssets";
import { Viewport, type ViewportHandle } from "@/features/three-d/Viewport";
import { api } from "@/lib/api";
import { format, useI18n } from "@/lib/i18n";
import type { Animation3D, Character, CharacterSpec, Lighting, Species, ThreeDOptions } from "@/lib/types";

type ColorKey = (typeof COLOR_FIELDS)[number];

/** Taille réelle d'un personnage d'échelle 1, cheveux compris. */
const BASE_HEIGHT_M = 1.6;

/** Lumière douce de l'atelier : elle ne sert qu'à cet aperçu. */
const WORKSHOP_LIGHT: Lighting = {
  sky_top: "#2d2b5c",
  sky_horizon: "#9a93d8",
  sun_color: "#fff0dc",
  sun_energy: 3.4,
  sun_elevation: 46,
  sun_azimuth: -34,
  sun_softness: 4,
  ambient: 0.85,
  fill_color: "#c9d4ff",
  fill_energy: 0.7,
  fog_amount: 0.95,
  stars: false,
  lamps: false,
};

/** Couleurs réellement utilisées par chaque type (voir engine/three_d/characters.py). */
function visibleColors(spec: CharacterSpec): ColorKey[] {
  if (spec.species === "creature") return ["skin", "eyes", "accent"];
  if (spec.species === "robot") return ["skin", "eyes", "top", "bottom", "shoes", "accent"];
  const colors: ColorKey[] = ["skin", "eyes", "hair", "top", "bottom", "shoes", "accent"];
  return colors.filter((color) => !(color === "hair" && spec.hair_style === "bald") && !(color === "bottom" && spec.outfit === "dress"));
}

const pick = <T,>(items: readonly T[]): T => items[Math.floor(Math.random() * items.length)];
const randomColor = () => `#${Math.floor(Math.random() * 0x1000000).toString(16).padStart(6, "0")}`;
const SKINS = ["#f6d3bd", "#e8b48c", "#d9a27c", "#c98e62", "#a96f48", "#8a5535", "#5f3a24"];
const HAIRS = ["#1a1210", "#2a1b14", "#5a2a1a", "#8a4a22", "#c98a3c", "#e6c27a", "#8f8f99"];

function randomSpec(species: Species, options: ThreeDOptions): CharacterSpec {
  const human = species === "human";
  return {
    species,
    build: pick(options.builds),
    height: Math.round((0.75 + Math.random() * 0.4) * 100) / 100,
    head_size: Math.round((0.9 + Math.random() * 0.3) * 100) / 100,
    skin: human ? pick(SKINS) : randomColor(),
    eyes: randomColor(),
    hair_style: pick(options.hair_styles),
    hair: pick(HAIRS),
    outfit: pick(options.outfits),
    top: randomColor(),
    bottom: randomColor(),
    shoes: randomColor(),
    accent: randomColor(),
    accessory: pick(options.accessories),
    ears: pick(options.ears),
  };
}

type Props = {
  options: ThreeDOptions;
  character: Character | null;
  initialSpec: CharacterSpec;
  initialName: string;
  onSaved: (character: Character, created: boolean) => void;
};

export function CharacterEditor({ options, character, initialSpec, initialName, onSaved }: Props) {
  const { dict, formatNumber, locale } = useI18n();
  const t = dict.threeD.characters;
  const errorMessage = useErrorMessage();
  const viewport = useRef<ViewportHandle>(null);
  const [id, setId] = useState(character?.id ?? null);
  const [name, setName] = useState(initialName);
  const [spec, setSpec] = useState(initialSpec);
  const [animation, setAnimation] = useState<Animation3D>("idle");
  const [save, setSave] = useState<{ state: "idle" | "saving" | "saved" | "error"; message?: string; at?: Date }>({ state: "idle" });
  const { job } = useRender();

  const installed = options.status.installed;
  const request = useMemo(() => characterRequest(spec), [spec]);
  const assets = useAssets([request], installed);
  const url = assets.url(request) ?? null;

  const scene = useMemo<ViewerScene>(
    () => ({
      environmentUrl: null,
      lighting: WORKSHOP_LIGHT,
      items: [{ key: "character", url, x: 0, y: 0, z: 0, rotation: 0, scale: 1, colors: colorsOf(spec), animation }],
      shot: null,
    }),
    [url, spec, animation],
  );
  // Le cadrage de départ ne change pas pendant que l'on règle la taille.
  const [subject] = useState({ height: BASE_HEIGHT_M * initialSpec.height, distance: 3.2 });

  const update = (patch: Partial<CharacterSpec>) => {
    setSpec((previous) => ({ ...previous, ...patch }));
    if (save.state !== "saving") setSave({ state: "idle" });
  };

  async function handleSave(): Promise<string | null> {
    setSave({ state: "saving" });
    const body = { name: name.trim() || t.defaultName, spec, thumbnail: viewport.current?.snapshot(360) ?? null };
    try {
      const saved = id ? await api.threeD.characters.update(id, body) : await api.threeD.characters.create(body);
      setId(saved.id);
      setName(saved.name);
      setSave({ state: "saved", at: new Date() });
      onSaved(saved, id === null);
      return saved.id;
    } catch (error) {
      setSave({ state: "error", message: format(dict.studio.saveError, { message: errorMessage(error) }) });
      return null;
    }
  }

  const colorLabel = (color: ColorKey) =>
    color === "skin" && spec.species !== "human" ? dict.threeD.colors[spec.species === "robot" ? "metal" : "fur"] : dict.threeD.colors[color];
  const timeFormatter = new Intl.DateTimeFormat(locale === "fr" ? "fr-FR" : "en-US", { timeStyle: "short" });

  return (
    <>
      <StudioHeader icon={UserRound} title={t.title} subtitle={t.subtitle} back="/characters" />
      <div className="grid grid-cols-1 gap-6 xl:grid-cols-[minmax(0,1.15fr)_minmax(0,1fr)]">
        <div className="flex flex-col gap-5 xl:sticky xl:top-20 xl:self-start">
          <section className="rounded-2xl border border-line bg-ink-900/70 p-5">
            <Viewport
              ref={viewport}
              scene={scene}
              view="free"
              building={assets.building}
              aspectRatio="4 / 3"
              subject={subject}
              paused={isRendering(job)}
              label={t.viewLabel}
            />
            {assets.error ? <p className="mt-3 text-sm text-rose-300">{errorMessage(assets.error)}</p> : null}
            <div className="mt-4">
              <ChipGroup label={t.previewAnimation} value={animation} options={options.animations} labels={dict.threeD.animations} onChange={setAnimation} />
            </div>
          </section>
          <ExportPanel disabled={!installed || save.state === "saving"} save={handleSave} exporter={api.threeD.characters.export} />
        </div>

        <div className="flex flex-col gap-5 rounded-2xl border border-line bg-ink-900/70 p-5">
          <div>
            <Label htmlFor="character-name">{t.name}</Label>
            <input
              id="character-name"
              value={name}
              maxLength={60}
              onChange={(event) => {
                setName(event.target.value);
                if (save.state === "saved") setSave({ state: "idle" });
              }}
              className={fieldClass}
            />
            <div className="mt-3 flex flex-wrap items-center gap-3">
              <button type="button" disabled={save.state === "saving"} onClick={() => void handleSave()} className={primaryButtonClass}>
                <Save className="size-4" aria-hidden="true" />
                {save.state === "saving" ? dict.common.saving : dict.common.save}
              </button>
              <button type="button" onClick={() => update(randomSpec(spec.species, options))} className={smallButtonClass}>
                <Dices className="size-4" aria-hidden="true" />
                {t.random}
              </button>
              <span className="text-xs" role="status">
                {save.state === "saved" && save.at ? (
                  <span className="text-emerald-300">{format(dict.common.savedAt, { time: timeFormatter.format(save.at) })}</span>
                ) : save.state === "error" ? (
                  <span className="text-rose-300">{save.message}</span>
                ) : null}
              </span>
            </div>
          </div>

          <ChipGroup label={t.species} value={spec.species} options={options.species} labels={t.speciesLabels} onChange={(species) => update({ species })} />
          <ChipGroup label={t.build} value={spec.build} options={options.builds} labels={t.builds} onChange={(build) => update({ build })} />
          <div className="grid grid-cols-1 gap-5 sm:grid-cols-2">
            <Slider
              label={t.height}
              value={spec.height}
              display={format(t.heightValue, { value: formatNumber(spec.height * BASE_HEIGHT_M, 2) })}
              min={0.6}
              max={1.3}
              step={0.01}
              onChange={(height) => update({ height })}
            />
            <Slider
              label={t.headSize}
              value={spec.head_size}
              display={format(dict.threeD.scenes.percent, { value: Math.round(spec.head_size * 100) })}
              min={0.8}
              max={1.35}
              step={0.01}
              onChange={(head_size) => update({ head_size })}
            />
          </div>

          {spec.species === "human" ? (
            <>
              <ChipGroup label={t.hairStyle} value={spec.hair_style} options={options.hair_styles} labels={t.hairStyles} onChange={(hair_style) => update({ hair_style })} />
              <ChipGroup label={t.outfit} value={spec.outfit} options={options.outfits} labels={t.outfits} onChange={(outfit) => update({ outfit })} />
            </>
          ) : null}
          {spec.species === "creature" ? (
            <ChipGroup label={t.ears} value={spec.ears} options={options.ears} labels={t.earsLabels} onChange={(ears) => update({ ears })} />
          ) : null}
          <ChipGroup label={t.accessory} value={spec.accessory} options={options.accessories} labels={t.accessories} onChange={(accessory) => update({ accessory })} />

          <div>
            <p className="mb-2 text-xs font-semibold uppercase tracking-wider text-zinc-400">{t.colorsTitle}</p>
            <div className="grid grid-cols-2 gap-2 sm:grid-cols-3">
              {visibleColors(spec).map((color) => (
                <ColorField key={color} label={colorLabel(color)} value={spec[color]} onChange={(value) => update({ [color]: value })} />
              ))}
            </div>
          </div>
        </div>
      </div>
    </>
  );
}
