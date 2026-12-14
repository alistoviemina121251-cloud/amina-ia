import type {
  CompatibilityResponse,
  GenerationRequest,
  ModelStudioOptions,
  Preferences,
  StudioOptions,
  Universe,
} from "@/lib/types";

export const DEFAULT_STYLE: Record<Universe, string | null> = {
  realistic: "cinematic",
  animation3d: "cartoon3d",
  free: null,
};

export const DURATION_STEP = 0.5;

export function durationBounds(model: ModelStudioOptions): { min: number; max: number } {
  const min = Math.max(0.5, Math.ceil(model.min_duration_s / DURATION_STEP) * DURATION_STEP);
  const max = Math.max(min, Math.floor(model.max_duration_s / DURATION_STEP) * DURATION_STEP);
  return { min, max };
}

/** Styles proposés dans un univers : ceux de l'univers, ou tous en mode libre. */
export function stylesFor(options: StudioOptions, universe: Universe): string[] {
  return options.styles.filter((style) => universe === "free" || style.universe === universe).map((style) => style.id);
}

/** Ajuste la requête aux capacités du modèle choisi (durée, résolution disponible pour le format). */
export function normalizeRequest(request: GenerationRequest, options: StudioOptions): GenerationRequest {
  const model = options.models.find((item) => item.id === request.model_id) ?? options.models[0];
  if (!model) return request;

  const { min, max } = durationBounds(model);
  const duration_s = Math.min(max, Math.max(min, request.duration_s));

  const available = model.resolutions[request.aspect_ratio] ?? [];
  let resolution = request.resolution;
  if (available.length && !available.some((size) => size.preset === resolution)) {
    const order = options.resolutions;
    const wanted = order.indexOf(resolution);
    const lower = available.filter((size) => order.indexOf(size.preset) <= wanted);
    resolution = (lower.at(-1) ?? available[0]).preset;
  }

  return { ...request, model_id: model.id, duration_s, resolution };
}

export function buildInitialRequest(
  universe: Universe,
  options: StudioOptions,
  compatibility: CompatibilityResponse,
  preferences: Preferences,
): GenerationRequest {
  const recommended = compatibility.items.find((item) => item.recommended)?.model.id;
  const preferred = preferences.default_model !== "auto" ? preferences.default_model : recommended;
  const modelId = options.models.some((model) => model.id === preferred) ? preferred! : options.models[0].id;

  return normalizeRequest(
    {
      universe,
      model_id: modelId,
      prompt: "",
      negative_prompt: preferences.default_negative_prompt,
      style: DEFAULT_STYLE[universe],
      camera: "static",
      duration_s: preferences.default_duration_s,
      aspect_ratio: preferences.default_aspect_ratio,
      resolution: preferences.default_resolution,
      steps: null,
      guidance: null,
      seed: null,
    },
    options,
  );
}
