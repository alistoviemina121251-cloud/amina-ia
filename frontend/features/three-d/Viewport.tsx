"use client";

import { useEffect, useImperativeHandle, useRef, useState } from "react";
import { LoaderCircle, Pause, Play } from "lucide-react";
import type { SceneViewer, ViewerEvents, ViewerScene } from "@/features/three-d/sceneViewer";
import { format, useI18n } from "@/lib/i18n";

export type ViewportHandle = { snapshot: (width: number) => string | null };

type Props = {
  scene: ViewerScene | null;
  view: "free" | "shot";
  /** Modèles que Blender est en train de construire. */
  building: number;
  selected?: string | null;
  aspectRatio: string;
  maxWidth?: string;
  /** Cadrage de départ de la vue libre. */
  subject?: { height: number; distance: number };
  /** Vrai pendant un calcul de vidéo : la lecture s'arrête pour lui laisser la carte graphique. */
  paused?: boolean;
  label: string;
  onSelect?: ViewerEvents["onSelect"];
  onMove?: ViewerEvents["onMove"];
  ref?: React.Ref<ViewportHandle>;
};

const prefersStill = () => window.matchMedia("(prefers-reduced-motion: reduce)").matches;

/** Vue 3D réelle : tourner à la souris, zoomer à la molette, lire l'animation. */
export function Viewport({ scene, view, building, selected = null, aspectRatio, maxWidth, subject, paused = false, label, onSelect, onMove, ref }: Props) {
  const { dict, formatNumber } = useI18n();
  const t = dict.threeD.viewer;
  const container = useRef<HTMLDivElement>(null);
  const slider = useRef<HTMLInputElement>(null);
  const clock = useRef<HTMLSpanElement>(null);
  const events = useRef<ViewerEvents>({});
  const [viewer, setViewer] = useState<SceneViewer | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [wantsPlay, setWantsPlay] = useState<boolean | null>(null);
  const playing = !paused && (wantsPlay ?? true);
  const duration = scene?.shot ? scene.shot.frames / scene.shot.fps : null;

  // Les réglages de la page changent souvent : la vue lit toujours la dernière version.
  useEffect(() => {
    events.current = {
      onSelect,
      onMove,
      onTime: (seconds) => {
        // Écrit directement : un rendu React par image serait inutile.
        if (slider.current) slider.current.value = String(seconds);
        if (clock.current) clock.current.textContent = formatNumber(seconds, 1);
      },
    };
  }, [onSelect, onMove, formatNumber]);

  useEffect(() => {
    let cancelled = false;
    let created: SceneViewer | null = null;
    import("@/features/three-d/sceneViewer")
      .then((module) => {
        if (cancelled || !container.current) return;
        created = new module.SceneViewer(container.current, () => events.current, setLoading, setError);
        if (prefersStill()) setWantsPlay((value) => value ?? false);
        setViewer(created);
      })
      .catch((cause: unknown) => !cancelled && setError(cause instanceof Error ? cause.message : String(cause)));
    return () => {
      cancelled = true;
      created?.dispose();
      setViewer(null);
    };
  }, []);

  const { height: subjectHeight, distance: subjectDistance } = subject ?? {};
  useEffect(() => {
    if (viewer && subjectHeight && subjectDistance) viewer.frameSubject(subjectHeight, subjectDistance);
  }, [viewer, subjectHeight, subjectDistance]);
  useEffect(() => {
    if (viewer && scene) viewer.setScene(scene);
  }, [viewer, scene]);
  useEffect(() => viewer?.setView(view), [viewer, view]);
  useEffect(() => viewer?.setPlaying(playing), [viewer, playing]);
  useEffect(() => viewer?.select(selected), [viewer, selected]);
  useImperativeHandle(ref, () => ({ snapshot: (width) => viewer?.snapshot(width) ?? null }), [viewer]);

  const busy = building > 0 || loading || !viewer || !scene;

  return (
    <div className="flex flex-col gap-3">
      <div className="relative mx-auto w-full overflow-hidden rounded-xl bg-ink-950 ring-1 ring-white/10" style={{ aspectRatio, maxWidth }}>
        <div ref={container} className="absolute inset-0" role="img" aria-label={label} />
        {error ? (
          <p className="absolute inset-0 grid place-items-center bg-ink-950/90 p-6 text-center text-sm text-rose-200" role="alert">
            {format(t.error, { message: error })}
          </p>
        ) : busy ? (
          <p
            className="pointer-events-none absolute left-3 top-3 inline-flex items-center gap-2 rounded-lg bg-ink-950/80 px-3 py-1.5 text-xs text-zinc-200 backdrop-blur"
            role="status"
          >
            <LoaderCircle className="size-3.5 animate-spin text-amina-violet" aria-hidden="true" />
            {building > 0 ? format(t.building, { count: building }) : t.loading}
          </p>
        ) : null}
      </div>
      <div className="flex items-center gap-3">
        <button
          type="button"
          onClick={() => setWantsPlay(!playing)}
          disabled={paused}
          aria-label={playing ? t.pause : t.play}
          className="grid size-9 shrink-0 place-items-center rounded-lg border border-line bg-white/5 text-zinc-200 hover:text-white disabled:opacity-40"
        >
          {playing ? <Pause className="size-4" aria-hidden="true" /> : <Play className="size-4" aria-hidden="true" />}
        </button>
        {duration !== null ? (
          <>
            <input
              ref={slider}
              type="range"
              min={0}
              max={duration}
              step={0.01}
              defaultValue={0}
              aria-label={t.timeline}
              onChange={(event) => {
                setWantsPlay(false);
                viewer?.setTime(Number(event.target.value));
                if (clock.current) clock.current.textContent = formatNumber(Number(event.target.value), 1);
              }}
              className="w-full accent-amina-violet"
            />
            <span className="shrink-0 text-xs tabular-nums text-zinc-400">
              <span ref={clock}>0</span> / {format(dict.common.seconds, { value: formatNumber(duration) })}
            </span>
          </>
        ) : (
          <p className="text-xs text-zinc-500">{t.orbitHint}</p>
        )}
      </div>
    </div>
  );
}
