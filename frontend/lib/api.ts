import type {
  Asset,
  AssetRequest,
  AudioClip,
  AudioJob,
  AudioOptions,
  Character,
  CharacterInput,
  CompatibilityResponse,
  ComponentId,
  ComponentJob,
  ComponentsResponse,
  DownloadJob,
  DownloadRequest,
  ExportRequest,
  ExportResult,
  ModelManagerResponse,
  Params,
  StorageInfo,
  GenerationJob,
  GenerationRequest,
  HardwareReport,
  Health,
  MixRequest,
  ModelSpec,
  Montage,
  MontageInput,
  MontageJob,
  MontageOptions,
  MontagePlan,
  MontageSpec,
  Preferences,
  PreflightResponse,
  Project,
  ProjectInput,
  RenderJob,
  Scene,
  SceneInput,
  ScenePlan,
  SceneSpec,
  SoundRequest,
  StudioOptions,
  SubtitleCue,
  SystemInfo,
  ThreeDOptions,
  Video,
  VoiceLanguageId,
  VoiceRequest,
} from "@/lib/types";
import { desktop } from "@/lib/desktop";

/** Adresse du moteur local. Le backend n'écoute que sur 127.0.0.1. */
export const API_URL = desktop?.api ?? process.env.NEXT_PUBLIC_AMINA_API_URL ?? "http://127.0.0.1:8100";

export class ApiError extends Error {
  constructor(
    message: string,
    readonly kind: "offline" | "http",
    readonly status?: number,
    /** Code stable renvoyé par le moteur ({code, params}), traduit par l'interface. */
    readonly code?: string,
    readonly params: Params = {},
  ) {
    super(message);
  }
}

type Method = "GET" | "POST" | "PUT" | "DELETE";

/** L'application installée ouvre sa fenêtre et lance le moteur en même temps : il lui faut quelques secondes au démarrage. */
const STARTUP_MS = 45_000;
let engineAnswered = false;

/** `fetch`, en attendant le moteur pendant le démarrage de l'application installée. */
async function reach(url: string, init: RequestInit, timeoutMs: number): Promise<Response> {
  for (;;) {
    try {
      const response = await fetch(url, { ...init, signal: AbortSignal.timeout(timeoutMs) });
      engineAnswered = true;
      return response;
    } catch (cause) {
      if (!desktop || engineAnswered || performance.now() > STARTUP_MS) throw cause;
      await new Promise((resolve) => setTimeout(resolve, 400));
    }
  }
}

async function request<T>(method: Method, path: string, body?: unknown, timeoutMs = 15000): Promise<T> {
  let response: Response;
  try {
    response = await reach(
      `${API_URL}${path}`,
      {
        method,
        cache: "no-store",
        headers: body === undefined ? undefined : { "Content-Type": "application/json" },
        body: body === undefined ? undefined : JSON.stringify(body),
      },
      timeoutMs,
    );
  } catch {
    throw new ApiError(`Moteur local injoignable (${API_URL})`, "offline");
  }
  if (!response.ok) {
    let detail = `HTTP ${response.status}`;
    let code: string | undefined;
    let params: Params = {};
    try {
      const payload = (await response.json()) as { detail?: unknown };
      if (typeof payload.detail === "string") detail = payload.detail;
      else if (payload.detail && typeof payload.detail === "object" && "code" in payload.detail) {
        const structured = payload.detail as { code: string; params?: Params };
        code = structured.code;
        params = structured.params ?? {};
        detail = code;
      }
    } catch {
      /* réponse sans JSON */
    }
    throw new ApiError(detail, "http", response.status, code, params);
  }
  if (response.status === 204) return undefined as T;
  return (await response.json()) as T;
}

/** Blender construit ou exporte pendant l'appel : délai plus long qu'une simple lecture. */
const BLENDER_TIMEOUT_MS = 180_000;

export const api = {
  health: () => request<Health>("GET", "/api/health", undefined, 3000),
  system: () => request<SystemInfo>("GET", "/api/system"),
  hardware: (refresh = false) => request<HardwareReport>("GET", `/api/hardware${refresh ? "?refresh=true" : ""}`),
  models: () => request<ModelSpec[]>("GET", "/api/models"),
  components: {
    list: () => request<ComponentsResponse>("GET", "/api/components"),
    job: () => request<ComponentJob | null>("GET", "/api/components/job", undefined, 5000),
    install: (id: ComponentId) => request<ComponentJob>("POST", `/api/components/${id}/install`, undefined, 30_000),
    cancel: () => request<ComponentJob>("POST", "/api/components/cancel"),
    remove: (id: ComponentId) => request<{ freed_bytes: number }>("DELETE", `/api/components/${id}`, undefined, 180_000),
  },
  compatibility: () => request<CompatibilityResponse>("GET", "/api/models/compatibility"),
  studioOptions: () => request<StudioOptions>("GET", "/api/studio/options"),
  preflight: (body: GenerationRequest) => request<PreflightResponse>("POST", "/api/generation/preflight", body),
  generation: {
    start: (request_: GenerationRequest, projectId: string | null) =>
      request<GenerationJob>("POST", "/api/generation", { request: request_, project_id: projectId }),
    current: () => request<GenerationJob | null>("GET", "/api/generation/current", undefined, 5000),
    cancel: () => request<GenerationJob>("POST", "/api/generation/cancel"),
  },
  videos: {
    list: (projectId?: string) =>
      request<Video[]>("GET", `/api/videos${projectId ? `?project_id=${encodeURIComponent(projectId)}` : ""}`),
    fileUrl: (id: string) => `${API_URL}/api/videos/${encodeURIComponent(id)}/file`,
    reveal: (id: string) => request<void>("POST", `/api/videos/${encodeURIComponent(id)}/reveal`),
    remove: (id: string) => request<void>("DELETE", `/api/videos/${encodeURIComponent(id)}`),
  },
  projects: {
    list: () => request<Project[]>("GET", "/api/projects"),
    get: (id: string) => request<Project>("GET", `/api/projects/${encodeURIComponent(id)}`),
    create: (body: ProjectInput) => request<Project>("POST", "/api/projects", body),
    update: (id: string, body: ProjectInput) => request<Project>("PUT", `/api/projects/${encodeURIComponent(id)}`, body),
    remove: (id: string) => request<void>("DELETE", `/api/projects/${encodeURIComponent(id)}`),
  },
  settings: {
    get: () => request<Preferences>("GET", "/api/settings"),
    save: (body: Preferences) => request<Preferences>("PUT", "/api/settings", body),
  },
  manager: {
    get: () => request<ModelManagerResponse>("GET", "/api/models/manager"),
    download: (modelId: string, body: DownloadRequest) =>
      request<DownloadJob>("POST", `/api/models/${encodeURIComponent(modelId)}/download`, body),
    deleteFiles: (modelId: string) =>
      request<{ freed_bytes: number }>("DELETE", `/api/models/${encodeURIComponent(modelId)}/files`),
    current: () => request<DownloadJob | null>("GET", "/api/downloads/current", undefined, 5000),
    cancel: () => request<DownloadJob>("POST", "/api/downloads/cancel"),
  },
  threeD: {
    options: () => request<ThreeDOptions>("GET", "/api/3d/options"),
    buildAsset: (body: AssetRequest) => request<Asset>("POST", "/api/3d/assets", body, BLENDER_TIMEOUT_MS),
    assetUrl: (id: string) => `${API_URL}/api/3d/assets/${encodeURIComponent(id)}`,
    characters: {
      list: () => request<Character[]>("GET", "/api/3d/characters"),
      create: (body: CharacterInput) => request<Character>("POST", "/api/3d/characters", body),
      update: (id: string, body: CharacterInput) => request<Character>("PUT", `/api/3d/characters/${encodeURIComponent(id)}`, body),
      remove: (id: string) => request<void>("DELETE", `/api/3d/characters/${encodeURIComponent(id)}`),
      export: (id: string, body: ExportRequest) =>
        request<ExportResult>("POST", `/api/3d/characters/${encodeURIComponent(id)}/export`, body, BLENDER_TIMEOUT_MS),
    },
    scenes: {
      list: () => request<Scene[]>("GET", "/api/3d/scenes"),
      create: (body: SceneInput) => request<Scene>("POST", "/api/3d/scenes", body),
      update: (id: string, body: SceneInput) => request<Scene>("PUT", `/api/3d/scenes/${encodeURIComponent(id)}`, body),
      remove: (id: string) => request<void>("DELETE", `/api/3d/scenes/${encodeURIComponent(id)}`),
      plan: (spec: SceneSpec) => request<ScenePlan>("POST", "/api/3d/scenes/plan", spec),
      export: (id: string, body: ExportRequest) =>
        request<ExportResult>("POST", `/api/3d/scenes/${encodeURIComponent(id)}/export`, body, BLENDER_TIMEOUT_MS),
      render: (id: string) => request<RenderJob>("POST", `/api/3d/scenes/${encodeURIComponent(id)}/render`, undefined, 30_000),
    },
    render: {
      current: () => request<RenderJob | null>("GET", "/api/3d/render/current", undefined, 5000),
      cancel: () => request<RenderJob>("POST", "/api/3d/render/cancel"),
    },
    revealExport: (filename: string) => request<void>("POST", `/api/3d/exports/${encodeURIComponent(filename)}/reveal`),
  },
  audio: {
    options: () => request<AudioOptions>("GET", "/api/audio/options"),
    spokenText: (language: VoiceLanguageId, text: string) =>
      request<{ text: string }>("POST", "/api/audio/voice/text", { language, text }),
    voice: (body: VoiceRequest) => request<AudioJob>("POST", "/api/audio/voice", body),
    sound: (body: SoundRequest) => request<AudioJob>("POST", "/api/audio/sound", body),
    mix: (body: MixRequest) => request<AudioJob>("POST", "/api/audio/mix", body),
    job: () => request<AudioJob | null>("GET", "/api/audio/job", undefined, 5000),
    cancel: () => request<AudioJob>("POST", "/api/audio/job/cancel"),
    clips: {
      list: () => request<AudioClip[]>("GET", "/api/audio/clips"),
      fileUrl: (id: string) => `${API_URL}/api/audio/clips/${encodeURIComponent(id)}/file`,
      reveal: (id: string) => request<void>("POST", `/api/audio/clips/${encodeURIComponent(id)}/reveal`),
      remove: (id: string) => request<void>("DELETE", `/api/audio/clips/${encodeURIComponent(id)}`),
    },
  },
  montage: {
    options: () => request<MontageOptions>("GET", "/api/montage/options"),
    plan: (spec: MontageSpec) => request<MontagePlan>("POST", "/api/montage/plan", spec),
    suggestSubtitles: (spec: MontageSpec) => request<{ cues: SubtitleCue[] }>("POST", "/api/montage/subtitles", spec, 60_000),
    job: () => request<MontageJob | null>("GET", "/api/montage/job", undefined, 5000),
    cancel: () => request<MontageJob>("POST", "/api/montage/job/cancel"),
    list: () => request<Montage[]>("GET", "/api/montage/montages"),
    create: (body: MontageInput) => request<Montage>("POST", "/api/montage/montages", body),
    update: (id: string, body: MontageInput) => request<Montage>("PUT", `/api/montage/montages/${encodeURIComponent(id)}`, body),
    remove: (id: string) => request<void>("DELETE", `/api/montage/montages/${encodeURIComponent(id)}`),
    export: (id: string) => request<MontageJob>("POST", `/api/montage/montages/${encodeURIComponent(id)}/export`),
    /** Crée le fichier .srt et l'affiche dans l'explorateur. */
    exportSrt: (id: string) => request<{ filename: string; path: string }>("POST", `/api/montage/montages/${encodeURIComponent(id)}/srt`),
  },
  storage: {
    get: () => request<StorageInfo>("GET", "/api/storage"),
    save: (modelsDir: string | null) => request<StorageInfo>("PUT", "/api/storage", { models_dir: modelsDir }),
  },
};
