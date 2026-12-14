import { drawPicture, drawSubtitle, drawTransition, type Picture } from "@/features/montage/draw";
import type { PlacedClip } from "@/features/montage/timeline";
import type { SubtitleCue, Subtitles } from "@/lib/types";

/** Aperçu en direct du montage : les vraies vidéos et les vrais sons, sans rien encoder. */

export type PlayerSound = {
  key: string;
  url: string;
  duration: number;
  start: number;
  volume: number;
  loop: boolean;
  fadeIn: number;
  fadeOut: number;
};

export type PlayerModel = {
  width: number;
  height: number;
  fps: number;
  /** Durée du montage, en secondes. */
  duration: number;
  clips: (PlacedClip & { key: string; url: string })[];
  sounds: PlayerSound[];
  subtitles: Subtitles;
  /** Sous-titres affichables, dans l'ordre, sans chevauchement. */
  cues: SubtitleCue[];
  opening: number;
  closing: number;
};

export type PlayerState = { position: number; playing: boolean; waiting: boolean; failed: boolean };

type Medium = { element: HTMLMediaElement; gain: GainNode | null };
type Wanted = { element: HTMLMediaElement; time: number; volume: number; active: boolean; duration: number; loop: boolean };

const CANVAS_MAX = 960;
/** Une vidéo est ouverte un peu avant d'apparaître : sa première image est prête au bon moment. */
const PRELOAD_S = 3;
const DRIFT_S = 0.2;
/** À l'arrêt, viser juste après le début de l'image voulue : sur sa limite exacte, le navigateur donne parfois la précédente. */
const INSIDE_FRAME_S = 0.002;
const IDLE: PlayerState = { position: 0, playing: false, waiting: false, failed: false };

export class MontagePlayer {
  private canvas: HTMLCanvasElement | null = null;
  private model: PlayerModel | null = null;
  private media = new Map<string, Medium>();
  private audio: AudioContext | null = null;
  private listeners = new Set<() => void>();
  private state = IDLE;
  private request = 0;
  private lastTick = 0;
  /** Clip montré seul, sans transition ni sous-titre, pendant qu'on le règle. */
  private solo: string | null = null;
  /** Avant tout déplacement, la première image est montrée sans le noir de l'ouverture : l'aperçu n'a pas l'air en panne. */
  private untouched = true;
  /** Position demandée au-delà de la fin : atteinte si le montage s'allonge juste après. */
  private beyond: number | null = null;

  // --- État lu par React ------------------------------------------------------------------------------------

  subscribe = (listener: () => void) => {
    this.listeners.add(listener);
    return () => void this.listeners.delete(listener);
  };

  getState = () => this.state;

  private set(changes: Partial<PlayerState>) {
    this.state = { ...this.state, ...changes };
    this.listeners.forEach((listener) => listener());
  }

  // --- Branchement ---------------------------------------------------------------------------------------------

  /** Dessine dans ce canvas. Renvoie la fonction qui arrête tout et ferme les fichiers. */
  attach = (canvas: HTMLCanvasElement | null) => {
    this.canvas = canvas;
    document.addEventListener("play", this.onOtherPlayback, true);
    document.addEventListener("visibilitychange", this.onHidden);
    this.refresh();
    return () => {
      document.removeEventListener("play", this.onOtherPlayback, true);
      document.removeEventListener("visibilitychange", this.onHidden);
      this.pause();
      for (const key of [...this.media.keys()]) this.drop(key);
      void this.audio?.close();
      this.audio = null;
      this.canvas = null;
    };
  };

  setModel(model: PlayerModel) {
    this.model = model;
    const position = Math.min(this.beyond ?? this.state.position, model.duration);
    this.beyond = null;
    if (position !== this.state.position) this.set({ position });
    this.refresh();
  }

  // --- Commandes -------------------------------------------------------------------------------------------------

  play = () => {
    if (!this.model?.clips.length || this.state.playing) return;
    // Un seul lecteur à la fois dans la page.
    for (const other of document.querySelectorAll<HTMLMediaElement>("audio, video")) other.pause();
    if (this.state.position >= this.model.duration - 1 / this.model.fps) this.set({ position: 0 });
    this.audio ??= new AudioContext();
    void this.audio.resume();
    for (const medium of this.media.values()) this.connect(medium);
    this.solo = this.beyond = null;
    this.untouched = false;
    this.lastTick = performance.now();
    this.set({ playing: true, waiting: false });
    this.request = requestAnimationFrame(this.tick);
  };

  pause = () => {
    cancelAnimationFrame(this.request);
    for (const { element } of this.media.values()) element.pause();
    if (this.state.playing) this.set({ playing: false, waiting: false });
  };

  toggle = () => (this.state.playing ? this.pause() : this.play());

  /** `solo` : clé du clip à montrer seul à cet instant. */
  seek = (seconds: number, solo: string | null = null) => {
    const duration = this.model?.duration ?? 0;
    this.solo = solo;
    this.untouched = false;
    this.beyond = seconds > duration ? seconds : null;
    this.set({ position: Math.min(Math.max(0, seconds), duration) });
    this.refresh();
  };

  /** Image affichée, réduite, pour la vignette du montage : sans le noir de l'ouverture ni de la fermeture. */
  snapshot(size: number): string | null {
    if (!this.canvas || !this.model?.clips.length || !this.isReady()) return null;
    this.draw(false);
    const scale = Math.min(1, size / Math.max(this.canvas.width, this.canvas.height));
    const small = document.createElement("canvas");
    small.width = Math.round(this.canvas.width * scale);
    small.height = Math.round(this.canvas.height * scale);
    small.getContext("2d")!.drawImage(this.canvas, 0, 0, small.width, small.height);
    this.draw();
    return small.toDataURL("image/webp", 0.82);
  }

  // --- Lecture ------------------------------------------------------------------------------------------------------

  private onOtherPlayback = () => this.pause();
  private onHidden = () => document.hidden && this.pause();

  private tick = (now: number) => {
    const model = this.model;
    if (!model || !this.state.playing) return;
    const elapsed = Math.min(0.25, (now - this.lastTick) / 1000);
    this.lastTick = now;
    // L'horloge attend les fichiers : une image en retard ne décale pas le reste du montage.
    const waiting = !this.isReady();
    const position = waiting ? this.state.position : this.state.position + elapsed;
    if (position >= model.duration) {
      this.set({ position: model.duration });
      this.pause();
      this.refresh();
      return;
    }
    this.set({ position, waiting });
    this.sync();
    this.draw();
    this.request = requestAnimationFrame(this.tick);
  };

  /** Met à jour l'image quand la lecture est arrêtée (déplacement, réglage changé, fichier prêt). */
  private refresh = () => {
    if (!this.model || !this.canvas) return;
    this.sync();
    if (!this.state.playing) this.draw();
  };

  private activeClips() {
    const { model } = this;
    if (!model) return [];
    const frame = this.frame();
    const active = model.clips.filter((item) => frame >= item.first && frame < item.first + item.frames);
    const alone = active.filter((item) => item.key === this.solo);
    return alone.length ? alone : active;
  }

  private frame() {
    const model = this.model!;
    const last = model.clips.at(-1);
    return Math.min(Math.floor(this.state.position * model.fps + 1e-6), last ? last.first + last.frames - 1 : 0);
  }

  private isReady(): boolean {
    return this.activeClips().every(({ key }) => {
      const element = this.media.get(key)?.element;
      return element && (element.error || (element.readyState >= HTMLMediaElement.HAVE_CURRENT_DATA && !element.seeking));
    });
  }

  /** Ouvre, place, lance ou arrête chaque fichier selon la position. */
  private sync() {
    const model = this.model!;
    const { position, playing } = this.state;
    // À l'arrêt, la même image que l'export ; en lecture, le temps exact, pour que le son reste fluide.
    const shown = playing ? position : this.frame() / model.fps + INSIDE_FRAME_S;
    const wanted = new Map<string, Wanted>();
    model.clips.forEach((item, index) => {
      const start = item.first / model.fps;
      const end = (item.first + item.frames) / model.fps;
      if (position < start - PRELOAD_S || position > end + 0.5) return;
      const entering = index > 0 ? model.clips[index - 1].shared / model.fps : 0;
      const leaving = item.shared / model.fps;
      const local = Math.min(Math.max(0, shown - start), end - start - 0.5 / model.fps);
      const rise = entering ? Math.min(1, Math.max(0, position - start) / entering) : 1;
      const fall = leaving ? Math.min(1, Math.max(0, end - position) / leaving) : 1;
      wanted.set(item.key, {
        element: this.open(item.key, item.url, "video"),
        time: Math.min(item.sourceStart + local, item.video.frames / item.video.fps - 0.5 / item.video.fps),
        volume: item.clip.volume * Math.sqrt(rise * fall),
        active: position >= start && position < end,
        duration: item.video.frames / item.video.fps,
        loop: false,
      });
    });
    for (const sound of model.sounds) {
      const end = sound.loop ? model.duration : Math.min(model.duration, sound.start + sound.duration);
      if (position < sound.start - PRELOAD_S || position > end + 0.5) continue;
      const local = Math.max(0, position - sound.start);
      const rise = sound.fadeIn ? Math.min(1, local / sound.fadeIn) : 1;
      const fall = sound.fadeOut ? Math.min(1, Math.max(0, end - position) / sound.fadeOut) : 1;
      wanted.set(sound.key, {
        element: this.open(sound.key, sound.url, "audio"),
        time: sound.loop ? local % sound.duration : Math.min(local, sound.duration),
        volume: sound.volume * rise * fall,
        active: position >= sound.start && position < end,
        duration: sound.duration,
        loop: sound.loop,
      });
    }
    for (const key of [...this.media.keys()]) if (!wanted.has(key)) this.drop(key);

    const opening = model.opening ? Math.min(1, position / model.opening) : 1;
    const closing = model.closing ? Math.min(1, (model.duration - position) / model.closing) : 1;
    for (const [key, item] of wanted) {
      const { element } = item;
      element.loop = item.loop;
      const gap = Math.abs(element.currentTime - item.time);
      const drift = item.loop ? Math.min(gap, item.duration - gap) : gap;
      const running = playing && !this.state.waiting && item.active;
      if (!element.seeking && drift > (running && !element.paused ? DRIFT_S : 0.001)) element.currentTime = item.time;
      if (running && element.paused && !element.ended) void element.play().catch(() => undefined);
      else if (!running && !element.paused) element.pause();
      const gain = this.media.get(key)?.gain;
      if (gain && this.audio) gain.gain.setTargetAtTime(item.volume * opening * closing, this.audio.currentTime, 0.015);
    }
  }

  private open(key: string, url: string, kind: "audio" | "video"): HTMLMediaElement {
    const known = this.media.get(key);
    if (known) return known.element;
    const element = document.createElement(kind);
    // Nécessaire pour lire l'image dans le canvas et régler le volume au-delà de 100 %.
    element.crossOrigin = "anonymous";
    element.preload = "auto";
    if (element instanceof HTMLVideoElement) element.playsInline = true;
    element.addEventListener("loadeddata", this.refresh);
    element.addEventListener("seeked", this.refresh);
    element.addEventListener("error", () => element.hasAttribute("src") && this.set({ failed: true }));
    element.src = url;
    const medium: Medium = { element, gain: null };
    this.media.set(key, medium);
    if (this.state.playing) this.connect(medium);
    return element;
  }

  private connect(medium: Medium) {
    if (medium.gain || !this.audio) return;
    medium.gain = this.audio.createGain();
    medium.gain.gain.value = 0;
    this.audio.createMediaElementSource(medium.element).connect(medium.gain).connect(this.audio.destination);
  }

  private drop(key: string) {
    const medium = this.media.get(key);
    if (!medium) return;
    this.media.delete(key);
    medium.element.pause();
    medium.element.removeAttribute("src");
    medium.element.load();
    medium.gain?.disconnect();
  }

  // --- Image ----------------------------------------------------------------------------------------------------------

  private draw(darkened = !this.untouched) {
    const { canvas, model } = this;
    if (!canvas || !model) return;
    const scale = Math.min(1, CANVAS_MAX / Math.max(model.width, model.height));
    const [width, height] = [Math.round(model.width * scale), Math.round(model.height * scale)];
    if (canvas.width !== width || canvas.height !== height) {
      canvas.width = width;
      canvas.height = height;
    }
    const context = canvas.getContext("2d")!;
    context.imageSmoothingQuality = "high";
    const active = this.activeClips();
    // Pendant le chargement, l'image précédente reste affichée plutôt qu'un écran noir.
    if (active.length && !this.isReady()) return;
    const picture = (item: (typeof active)[number]): Picture => ({
      source: this.media.get(item.key)!.element as HTMLVideoElement,
      fit: item.fit,
      focus: item.clip.focus,
    });
    if (active.length >= 2) {
      const [first, second] = active;
      const progress = (this.frame() - second.first + 1) / (first.shared + 1);
      drawTransition(context, first.clip.transition, picture(first), picture(second), progress, width, height);
    } else if (active.length === 1) {
      drawPicture(context, picture(active[0]), width, height);
    } else {
      context.fillStyle = "#000";
      context.fillRect(0, 0, width, height);
    }
    if (this.solo) return;
    const time = this.frame() / model.fps;
    const cue = model.subtitles.burned ? model.cues.find((item) => time >= item.start_s && time < item.end_s) : undefined;
    if (cue) drawSubtitle(context, cue.text, model.subtitles, model.width, model.height, scale);
    const dark = Math.max(model.opening ? 1 - time / model.opening : 0, model.closing ? 1 - (model.duration - time) / model.closing : 0);
    if (darkened && dark > 0) {
      context.fillStyle = `rgba(0, 0, 0, ${Math.min(1, dark)})`;
      context.fillRect(0, 0, width, height);
    }
  }
}
