"use client";

import { useCallback, useMemo, useRef, useState } from "react";
import Link from "next/link";
import { Clapperboard, Lock, Mountain, Save, Shuffle, Trash, UserRoundPlus } from "lucide-react";
import { StudioHeader } from "@/components/library";
import { CheckList } from "@/components/CheckList";
import { Chip, ChipGroup, ColorField, fieldClass, Label, primaryButtonClass, secondaryButtonClass, Slider, smallButtonClass } from "@/components/form";
import { isActive, useGeneration } from "@/features/generation/GenerationContext";
import { useByteFormat, useErrorMessage } from "@/features/models/useModelManager";
import {
  buildViewerScene,
  CHARACTER_RANGE,
  clamp,
  placeCharacter,
  placeProp,
  PROP_RANGE,
  sceneRequests,
  useScenePlan,
} from "@/features/scenes/sceneState";
import { ExportPanel } from "@/features/three-d/ExportPanel";
import { presetThumbnail, type Library } from "@/features/three-d/library";
import { isRendering, useRender } from "@/features/three-d/RenderContext";
import { RenderPanel } from "@/features/three-d/RenderPanel";
import { useAssets } from "@/features/three-d/useAssets";
import { Viewport, type ViewportHandle } from "@/features/three-d/Viewport";
import { api } from "@/lib/api";
import { format, useI18n } from "@/lib/i18n";
import type { AspectRatio, Scene, SceneCamera, SceneCharacter, ScenePlan, SceneProp, SceneSpec } from "@/lib/types";

const TABS = ["set", "characters", "props", "camera", "video"] as const;
type Tab = (typeof TABS)[number];
const ASPECTS: AspectRatio[] = ["16:9", "9:16", "1:1"];
const SHOT_FRAME: Record<AspectRatio, { aspectRatio: string; maxWidth?: string }> = {
  "16:9": { aspectRatio: "16 / 9" },
  "9:16": { aspectRatio: "9 / 16", maxWidth: "20rem" },
  "1:1": { aspectRatio: "1 / 1", maxWidth: "32rem" },
};
const SUBJECT = { height: 1.9, distance: 6.5 };

type Props = {
  library: Library;
  reload: () => void;
  scene: Scene | null;
  initialSpec: SceneSpec;
  initialName: string;
  onCreated: (id: string) => void;
};

/** `character:2` → le troisième personnage. */
function parseKey(key: string | null): { type: "character" | "prop"; index: number } | null {
  if (!key) return null;
  const [type, index] = key.split(":");
  return { type: type as "character" | "prop", index: Number(index) };
}

export function SceneEditor({ library, reload, scene, initialSpec, initialName, onCreated }: Props) {
  const { dict, locale } = useI18n();
  const t = dict.threeD.scenes;
  const errorMessage = useErrorMessage();
  const { options, characters } = library;
  const installed = options.status.installed;

  const viewport = useRef<ViewportHandle>(null);
  const [id, setId] = useState(scene?.id ?? null);
  const [name, setName] = useState(initialName);
  const [spec, setSpec] = useState(initialSpec);
  const [tab, setTab] = useState<Tab>("set");
  const [view, setView] = useState<"free" | "shot">("free");
  const [selected, setSelected] = useState<string | null>(null);
  const [save, setSave] = useState<{ state: "idle" | "saving" | "saved" | "error"; message?: string; at?: Date }>({ state: "idle" });
  const [launch, setLaunch] = useState<{ state: "idle" | "starting" | "error"; message?: string }>({ state: "idle" });

  const render = useRender();
  const generation = useGeneration();
  const rendering = isRendering(render.job);
  const busy = rendering || isActive(generation.job);

  const { plan, error: planError, pending } = useScenePlan(spec);
  const requests = useMemo(() => sceneRequests(spec, characters), [spec, characters]);
  const assets = useAssets(requests, installed);
  const viewerScene = useMemo(() => buildViewerScene(spec, plan, characters, assets), [spec, plan, characters, assets]);

  const change = useCallback((update: (previous: SceneSpec) => SceneSpec) => {
    setSpec(update);
    setSave((previous) => (previous.state === "saving" ? previous : { state: "idle" }));
  }, []);
  const patchCharacter = useCallback(
    (index: number, patch: Partial<SceneCharacter>) =>
      change((previous) => ({ ...previous, characters: previous.characters.map((item, i) => (i === index ? { ...item, ...patch } : item)) })),
    [change],
  );
  const patchProp = useCallback(
    (index: number, patch: Partial<SceneProp>) =>
      change((previous) => ({ ...previous, props: previous.props.map((item, i) => (i === index ? { ...item, ...patch } : item)) })),
    [change],
  );

  const onSelect = useCallback((key: string | null) => {
    setSelected(key);
    const target = parseKey(key);
    if (target) setTab(target.type === "character" ? "characters" : "props");
  }, []);
  const onMove = useCallback(
    (key: string, x: number, y: number) => {
      const target = parseKey(key);
      if (target?.type === "character") patchCharacter(target.index, { x: clamp(x, CHARACTER_RANGE), y: clamp(y, CHARACTER_RANGE) });
      else if (target) patchProp(target.index, { x: clamp(x, PROP_RANGE), y: clamp(y, PROP_RANGE) });
    },
    [patchCharacter, patchProp],
  );

  async function handleSave(): Promise<string | null> {
    setSave({ state: "saving" });
    const body = { name: name.trim() || t.defaultName, spec, thumbnail: viewport.current?.snapshot(480) ?? scene?.thumbnail ?? null };
    try {
      const saved = id ? await api.threeD.scenes.update(id, body) : await api.threeD.scenes.create(body);
      if (!id) onCreated(saved.id);
      setId(saved.id);
      setName(saved.name);
      setSave({ state: "saved", at: new Date() });
      reload();
      return saved.id;
    } catch (error) {
      setSave({ state: "error", message: format(dict.studio.saveError, { message: errorMessage(error) }) });
      return null;
    }
  }

  /** La scène est enregistrée d'abord : la vidéo y reste rattachée. */
  async function handleRender() {
    setLaunch({ state: "starting" });
    try {
      const saved = await handleSave();
      if (saved !== null) await render.start(saved);
      setLaunch({ state: "idle" });
    } catch (error) {
      setLaunch({ state: "error", message: errorMessage(error) });
    }
  }

  const canRender = Boolean(plan?.ready) && !pending && !busy && launch.state !== "starting" && save.state !== "saving";
  const target = parseKey(selected);
  const timeFormatter = new Intl.DateTimeFormat(locale === "fr" ? "fr-FR" : "en-US", { timeStyle: "short" });
  const frame = view === "shot" ? SHOT_FRAME[spec.aspect_ratio] : SHOT_FRAME["16:9"];

  return (
    <>
      <StudioHeader icon={Mountain} title={t.title} subtitle={t.subtitle} back="/scenes" />
      <div className="grid grid-cols-1 gap-6 xl:grid-cols-[minmax(0,1.35fr)_minmax(0,1fr)]">
        <div className="flex min-w-0 flex-col gap-5">
          <section className="rounded-2xl border border-line bg-ink-900/70 p-5">
            <div className="mb-3 flex flex-wrap items-center gap-2">
              <Chip active={view === "free"} onClick={() => setView("free")}>
                {t.viewFree}
              </Chip>
              <Chip active={view === "shot"} onClick={() => setView("shot")}>
                {t.viewShot}
              </Chip>
            </div>
            <Viewport
              ref={viewport}
              scene={viewerScene}
              view={view}
              building={assets.building}
              selected={selected}
              aspectRatio={frame.aspectRatio}
              maxWidth={frame.maxWidth}
              subject={SUBJECT}
              paused={rendering}
              label={t.viewLabel}
              onSelect={onSelect}
              onMove={onMove}
            />
            <p className="mt-3 text-xs text-zinc-500">{view === "free" ? t.freeHint : t.shotHint}</p>
            {assets.error ? <p className="mt-2 text-sm text-rose-300">{errorMessage(assets.error)}</p> : null}
          </section>
          <RenderPanel sceneId={id} />
        </div>

        <div className="flex min-w-0 flex-col gap-5">
          <div className="flex flex-col gap-5 rounded-2xl border border-line bg-ink-900/70 p-5">
            <div>
              <Label htmlFor="scene-name">{t.name}</Label>
              <input
                id="scene-name"
                value={name}
                maxLength={120}
                onChange={(event) => {
                  setName(event.target.value);
                  if (save.state === "saved") setSave({ state: "idle" });
                }}
                className={fieldClass}
              />
            </div>

            <div role="tablist" aria-label={t.title} className="flex flex-wrap border-b border-line">
              {TABS.map((key) => (
                <button
                  key={key}
                  type="button"
                  role="tab"
                  id={`tab-${key}`}
                  aria-selected={tab === key}
                  aria-controls="scene-tab"
                  onClick={() => setTab(key)}
                  className={`-mb-px border-b-2 px-2.5 py-2 text-sm transition-colors ${
                    tab === key ? "border-amina-violet text-white" : "border-transparent text-zinc-400 hover:text-white"
                  }`}
                >
                  {t.tabs[key]}
                  {key === "characters" && spec.characters.length > 0 ? ` (${spec.characters.length})` : ""}
                  {key === "props" && spec.props.length > 0 ? ` (${spec.props.length})` : ""}
                </button>
              ))}
            </div>

            <div id="scene-tab" role="tabpanel" aria-labelledby={`tab-${tab}`} className="flex flex-col gap-5">
              {tab === "set" ? <SetTab spec={spec} options={options} change={change} /> : null}
              {tab === "characters" ? (
                <CharactersTab
                  spec={spec}
                  library={library}
                  reload={reload}
                  selected={target?.type === "character" ? target.index : null}
                  onSelect={(index) => setSelected(index === null ? null : `character:${index}`)}
                  change={change}
                  patch={patchCharacter}
                />
              ) : null}
              {tab === "props" ? (
                <PropsTab
                  spec={spec}
                  options={options}
                  selected={target?.type === "prop" ? target.index : null}
                  onSelect={(index) => setSelected(index === null ? null : `prop:${index}`)}
                  change={change}
                  patch={patchProp}
                />
              ) : null}
              {tab === "camera" ? (
                <CameraTab camera={spec.camera} options={options} patch={(patch) => change((previous) => ({ ...previous, camera: { ...previous.camera, ...patch } }))} />
              ) : null}
              {tab === "video" ? <VideoTab spec={spec} plan={plan} options={options} change={change} /> : null}
            </div>
          </div>

          <section className="flex flex-col gap-4 rounded-2xl border border-line bg-ink-900/70 p-5">
            <Checks plan={plan} pending={pending} error={planError ? errorMessage(planError) : null} />
            <div className="flex flex-wrap items-center gap-3">
              <button type="button" onClick={() => void handleSave()} disabled={save.state === "saving"} className={secondaryButtonClass}>
                <Save className="size-4" aria-hidden="true" />
                {save.state === "saving" ? dict.common.saving : dict.common.save}
              </button>
              <button type="button" onClick={handleRender} disabled={!canRender} aria-describedby="render-help" className={primaryButtonClass}>
                {canRender ? <Clapperboard className="size-4" aria-hidden="true" /> : <Lock className="size-4" aria-hidden="true" />}
                {t.render}
              </button>
              <span className="text-xs" role="status">
                {save.state === "saved" && save.at ? (
                  <span className="text-emerald-300">{format(dict.common.savedAt, { time: timeFormatter.format(save.at) })}</span>
                ) : save.state === "error" ? (
                  <span className="text-rose-300">{save.message}</span>
                ) : null}
              </span>
            </div>
            <p id="render-help" className="text-xs text-zinc-500">
              {busy ? t.renderBusy : plan && !plan.ready ? t.renderBlocked : t.renderHelp}
            </p>
            {launch.state === "error" ? (
              <p className="text-sm text-rose-300" role="alert">
                {launch.message}
              </p>
            ) : null}
          </section>

          <ExportPanel disabled={!plan?.ready || busy || save.state === "saving"} save={handleSave} exporter={api.threeD.scenes.export} />
        </div>
      </div>
    </>
  );
}

type Change = (update: (previous: SceneSpec) => SceneSpec) => void;

function Checks({ plan, pending, error }: { plan?: ScenePlan; pending: boolean; error: string | null }) {
  const { dict } = useI18n();
  const t = dict.threeD.scenes;
  const { duration } = useByteFormat();
  if (!plan) return <p className="text-sm text-zinc-400">{error ?? t.checking}</p>;
  return (
    <div className={`flex flex-col gap-2 text-sm transition-opacity ${pending ? "opacity-60" : ""}`} aria-live="polite">
      <p className="text-zinc-200">{format(t.output, { width: plan.width, height: plan.height, frames: plan.frames, fps: plan.fps })}</p>
      <p className="text-xs text-zinc-500">{plan.estimated_s !== null ? format(t.estimate, { time: duration(plan.estimated_s) }) : t.noEstimate}</p>
      <CheckList checks={plan.checks} texts={t.checks} />
      {error ? <p className="text-rose-300">{error}</p> : null}
    </div>
  );
}

function SetTab({ spec, options, change }: { spec: SceneSpec; options: Library["options"]; change: Change }) {
  const { dict } = useI18n();
  const t = dict.threeD.scenes;
  const { environment } = spec;
  const patch = (values: Partial<SceneSpec["environment"]>) => change((previous) => ({ ...previous, environment: { ...previous.environment, ...values } }));
  return (
    <>
      <ChipGroup label={t.environmentTitle} value={environment.preset} options={options.environments} labels={t.environments} onChange={(preset) => patch({ preset })} />
      <ChipGroup label={t.time} value={environment.time} options={options.times} labels={t.times} onChange={(time) => patch({ time })} />
      {environment.preset !== "studio" ? (
        <>
          <Slider
            label={t.density}
            value={environment.density}
            display={format(t.percent, { value: Math.round(environment.density * 100) })}
            min={0.3}
            max={1.5}
            step={0.1}
            onChange={(density) => patch({ density })}
          />
          <div className="flex flex-wrap items-center gap-3">
            <button type="button" onClick={() => patch({ seed: Math.floor(Math.random() * 100000) })} className={smallButtonClass}>
              <Shuffle className="size-4" aria-hidden="true" />
              {t.variant}
            </button>
            <span className="text-xs text-zinc-500">{format(t.variantValue, { seed: environment.seed })}</span>
          </div>
        </>
      ) : null}
    </>
  );
}

function PlacementSliders({ x, y, rotation, range, onChange }: { x: number; y: number; rotation: number; range: number; onChange: (patch: { x?: number; y?: number; rotation?: number }) => void }) {
  const { dict, formatNumber } = useI18n();
  const t = dict.threeD.scenes;
  const meters = (value: number) => format(t.meters, { value: formatNumber(value) });
  return (
    <div className="grid grid-cols-1 gap-4 sm:grid-cols-3">
      <Slider label={t.positionX} value={x} display={meters(x)} min={-range} max={range} step={0.1} onChange={(value) => onChange({ x: value })} />
      <Slider label={t.positionY} value={y} display={meters(y)} min={-range} max={range} step={0.1} onChange={(value) => onChange({ y: value })} />
      <Slider label={t.rotation} value={rotation} display={format(t.degrees, { value: rotation })} min={-180} max={180} step={5} onChange={(value) => onChange({ rotation: value })} />
    </div>
  );
}

function CharactersTab({
  spec,
  library,
  reload,
  selected,
  onSelect,
  change,
  patch,
}: {
  spec: SceneSpec;
  library: Library;
  reload: () => void;
  selected: number | null;
  onSelect: (index: number | null) => void;
  change: Change;
  patch: (index: number, values: Partial<SceneCharacter>) => void;
}) {
  const { dict } = useI18n();
  const t = dict.threeD.scenes;
  const errorMessage = useErrorMessage();
  const { options, characters } = library;
  const [adding, setAdding] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const full = spec.characters.length >= options.max_characters;
  const nameOf = (id: string) => characters.find((item) => item.id === id)?.name ?? t.missingCharacter;

  const add = (id: string) => {
    change((previous) => ({ ...previous, characters: [...previous.characters, placeCharacter(id, previous.characters)] }));
    onSelect(spec.characters.length);
  };
  const addPreset = async (preset: Library["options"]["character_presets"][number]) => {
    setAdding(true);
    setError(null);
    try {
      const created = await api.threeD.characters.create({ name: preset.name, spec: preset.spec, thumbnail: await presetThumbnail(preset.id) });
      reload();
      add(created.id);
    } catch (cause) {
      setError(errorMessage(cause));
    } finally {
      setAdding(false);
    }
  };
  // Un modèle de départ déjà copié n'est proposé qu'une fois, parmi les personnages.
  const presets = options.character_presets.filter((preset) => !characters.some((item) => item.name === preset.name));
  const current = selected !== null ? spec.characters[selected] : undefined;

  return (
    <>
      {spec.characters.length === 0 ? <p className="text-sm text-zinc-400">{t.noCharacters}</p> : null}
      <div className="flex flex-wrap gap-2">
        {spec.characters.map((item, index) => (
          <Chip key={`${item.character_id}-${index}`} active={selected === index} onClick={() => onSelect(selected === index ? null : index)}>
            {nameOf(item.character_id)}
          </Chip>
        ))}
      </div>

      {current && selected !== null ? (
        <div className="flex flex-col gap-4 rounded-xl border border-amina-violet/30 bg-amina-violet/5 p-4">
          <ChipGroup
            label={`${nameOf(current.character_id)} · ${t.action}`}
            value={current.animation}
            options={options.animations}
            labels={dict.threeD.animations}
            onChange={(animation) => patch(selected, { animation })}
          />
          {options.moving_animations.includes(current.animation) ? (
            <label className="flex items-center gap-2 text-sm text-zinc-300">
              <input type="checkbox" checked={current.advance} onChange={(event) => patch(selected, { advance: event.target.checked })} className="accent-amina-violet" />
              {t.advance}
            </label>
          ) : null}
          <PlacementSliders x={current.x} y={current.y} rotation={current.rotation} range={CHARACTER_RANGE} onChange={(values) => patch(selected, values)} />
          <button
            type="button"
            onClick={() => {
              change((previous) => ({ ...previous, characters: previous.characters.filter((_, index) => index !== selected) }));
              onSelect(null);
            }}
            className={`${smallButtonClass} self-start`}
          >
            <Trash className="size-4" aria-hidden="true" />
            {t.remove}
          </button>
        </div>
      ) : null}

      <div>
        <p className="text-xs font-semibold uppercase tracking-wider text-zinc-400">{t.addCharacter}</p>
        <p className="mb-2 mt-1 text-xs text-zinc-500">{full ? format(t.characterLimit, { max: options.max_characters }) : t.addCharacterHint}</p>
        <div className="flex flex-wrap gap-2">
          {characters.map((character) => (
            <button key={character.id} type="button" disabled={full || adding} onClick={() => add(character.id)} className={smallButtonClass}>
              {character.name}
            </button>
          ))}
          {presets.map((preset) => (
            <button key={preset.id} type="button" disabled={full || adding} onClick={() => void addPreset(preset)} className={`${smallButtonClass} border-dashed`}>
              {preset.name}
            </button>
          ))}
          <Link href="/characters?character=new" className={smallButtonClass}>
            <UserRoundPlus className="size-4" aria-hidden="true" />
            {t.newCharacter}
          </Link>
        </div>
        {error ? <p className="mt-2 text-sm text-rose-300">{error}</p> : null}
      </div>
    </>
  );
}

function PropsTab({
  spec,
  options,
  selected,
  onSelect,
  change,
  patch,
}: {
  spec: SceneSpec;
  options: Library["options"];
  selected: number | null;
  onSelect: (index: number | null) => void;
  change: Change;
  patch: (index: number, values: Partial<SceneProp>) => void;
}) {
  const { dict } = useI18n();
  const t = dict.threeD.scenes;
  const labels = t.props as Record<string, string>;
  const full = spec.props.length >= options.max_props;
  const current = selected !== null ? spec.props[selected] : undefined;

  return (
    <>
      {spec.props.length === 0 ? <p className="text-sm text-zinc-400">{t.noProps}</p> : null}
      <div className="flex flex-wrap gap-2">
        {spec.props.map((prop, index) => (
          <Chip key={`${prop.kind}-${index}`} active={selected === index} onClick={() => onSelect(selected === index ? null : index)}>
            {labels[prop.kind] ?? prop.kind}
          </Chip>
        ))}
      </div>

      {current && selected !== null ? (
        <div className="flex flex-col gap-4 rounded-xl border border-amina-violet/30 bg-amina-violet/5 p-4">
          <div className="grid grid-cols-1 items-end gap-4 sm:grid-cols-2">
            <ColorField label={`${labels[current.kind]} · ${t.propColor}`} value={current.color} onChange={(color) => patch(selected, { color })} />
            <Slider
              label={t.size}
              value={current.scale}
              display={format(t.percent, { value: Math.round(current.scale * 100) })}
              min={0.3}
              max={3}
              step={0.1}
              onChange={(scale) => patch(selected, { scale })}
            />
          </div>
          <PlacementSliders x={current.x} y={current.y} rotation={current.rotation} range={PROP_RANGE} onChange={(values) => patch(selected, values)} />
          <button
            type="button"
            onClick={() => {
              change((previous) => ({ ...previous, props: previous.props.filter((_, index) => index !== selected) }));
              onSelect(null);
            }}
            className={`${smallButtonClass} self-start`}
          >
            <Trash className="size-4" aria-hidden="true" />
            {t.remove}
          </button>
        </div>
      ) : null}

      <div>
        <p className="mb-2 text-xs font-semibold uppercase tracking-wider text-zinc-400">{t.addProp}</p>
        {full ? <p className="mb-2 text-xs text-zinc-500">{format(t.propLimit, { max: options.max_props })}</p> : null}
        <div className="flex flex-wrap gap-2">
          {options.props.map((prop) => (
            <button
              key={prop.kind}
              type="button"
              disabled={full}
              onClick={() => {
                change((previous) => ({ ...previous, props: [...previous.props, placeProp(prop.kind, prop.default_color, previous.props)] }));
                onSelect(spec.props.length);
              }}
              className={smallButtonClass}
            >
              {labels[prop.kind] ?? prop.kind}
            </button>
          ))}
        </div>
      </div>
    </>
  );
}

function CameraTab({ camera, options, patch }: { camera: SceneCamera; options: Library["options"]; patch: (values: Partial<SceneCamera>) => void }) {
  const { dict, formatNumber } = useI18n();
  const t = dict.threeD.scenes;
  const meters = (value: number) => format(t.meters, { value: formatNumber(value) });
  return (
    <>
      <ChipGroup label={t.cameraMove} value={camera.move} options={options.camera_moves} labels={dict.studio.cameras} onChange={(move) => patch({ move })} />
      {camera.move !== "close_up" ? (
        <>
          <Slider label={t.cameraDistance} value={camera.distance} display={meters(camera.distance)} min={1.5} max={12} step={0.1} onChange={(distance) => patch({ distance })} />
          <Slider label={t.cameraHeight} value={camera.height} display={meters(camera.height)} min={0.2} max={8} step={0.1} onChange={(height) => patch({ height })} />
        </>
      ) : null}
      <Slider label={t.cameraAngle} value={camera.angle} display={format(t.degrees, { value: camera.angle })} min={-180} max={180} step={5} onChange={(angle) => patch({ angle })} />
      <label className="flex items-center gap-2 text-sm text-zinc-300">
        <input type="checkbox" checked={camera.depth_of_field} onChange={(event) => patch({ depth_of_field: event.target.checked })} className="accent-amina-violet" />
        {t.depthOfField}
      </label>
    </>
  );
}

function VideoTab({ spec, plan, options, change }: { spec: SceneSpec; plan?: ScenePlan; options: Library["options"]; change: Change }) {
  const { dict, formatNumber } = useI18n();
  const t = dict.threeD.scenes;
  const patch = (values: Partial<SceneSpec>) => change((previous) => ({ ...previous, ...values }));
  const formats = Object.fromEntries(ASPECTS.map((aspect) => [aspect, `${aspect} · ${dict.studio.formats[aspect]}`]));
  return (
    <>
      <Slider
        label={t.duration}
        value={spec.duration_s}
        display={format(dict.common.seconds, { value: formatNumber(spec.duration_s) })}
        min={1}
        max={20}
        step={0.5}
        onChange={(duration_s) => patch({ duration_s })}
      />
      <ChipGroup label={dict.studio.format} value={spec.aspect_ratio} options={ASPECTS} labels={formats} onChange={(aspect_ratio) => patch({ aspect_ratio })} />
      <ChipGroup label={t.resolution} value={spec.resolution} options={options.resolutions} labels={{}} onChange={(resolution) => patch({ resolution })} />
      <div>
        <ChipGroup label={t.quality} value={spec.quality} options={options.qualities} labels={t.qualities} onChange={(quality) => patch({ quality })} />
        <p className="mt-2 text-xs text-zinc-500">{t.qualityHints[spec.quality]}</p>
      </div>
      {plan ? <p className="text-xs text-zinc-500">{format(t.output, { width: plan.width, height: plan.height, frames: plan.frames, fps: plan.fps })}</p> : null}
    </>
  );
}
