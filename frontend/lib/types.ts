/** Types miroirs des schémas Pydantic du backend (backend/app/schemas). */

export type Profile = "STARTER" | "CREATOR" | "STUDIO";
export type Severity = "info" | "warning" | "critical";
export type Params = Record<string, number | string>;

export type GpuInfo = {
  name: string;
  vendor: "nvidia" | "amd" | "intel" | "other";
  vram_gb: number | null;
  driver_version: string | null;
  compute_capability: string | null;
  cuda_capable: boolean;
};

export type HardwareWarning = {
  code: string;
  severity: Severity;
  params: Params;
};

export type HardwareReport = {
  os: { system: string; name: string; edition: string | null; version: string; machine: string };
  cpu: { name: string; physical_cores: number | null; logical_cores: number | null };
  memory: { total_gb: number; available_gb: number };
  gpus: GpuInfo[];
  primary_gpu: GpuInfo | null;
  cuda: {
    driver_cuda_version: string | null;
    nvidia_driver_version: string | null;
    torch_installed: boolean;
    torch_version: string | null;
  };
  disk: { path: string; total_gb: number; free_gb: number };
  profile: Profile;
  warnings: HardwareWarning[];
  detected_at: string;
};

export type Task = "text_to_video" | "image_to_video";
export type LicenseStatus = "permissive" | "conditional" | "to_verify";
export type CompatibilityStatus = "compatible" | "limited" | "disk_space_needed" | "incompatible";

export type FileRole =
  | "diffusion_model"
  | "text_encoder"
  | "vae"
  | "checkpoint"
  | "motion_module"
  | "voice_model"
  | "tokenizer"
  | "voice";

export type ModelFile = {
  role: FileRole;
  repo: string;
  revision: string;
  path: string;
  folder: string;
  size_bytes: number;
  sha256: string;
  filename: string;
};

export type ModelSpec = {
  id: string;
  name: string;
  publisher: string;
  license: string;
  license_status: LicenseStatus;
  source_url: string;
  license_url: string | null;
  engine: "comfyui";
  tasks: Task[];
  style: "realistic" | "stylized";
  min_vram_gb: number;
  recommended_vram_gb: number;
  min_ram_gb: number;
  recommended_ram_gb: number;
  disk_gb: number;
  max_resolution: string;
  typical_clip_seconds: number;
  quality_rank: number;
  notes: Record<string, string>;
  files: ModelFile[];
};

export type ModelCompatibility = {
  model: ModelSpec;
  status: CompatibilityStatus;
  reasons: { code: string; params: Params }[];
  disk_required_gb: number;
  installed: boolean;
  recommended: boolean;
};

export type CompatibilityResponse = {
  profile: Profile;
  runtime_overhead_gb: number;
  items: ModelCompatibility[];
};

export type Health = { status: "ok"; app: string; version: string; api_version: string };

// --- Studio ---------------------------------------------------------------------------

export type Universe = "realistic" | "animation3d" | "free";
export type AspectRatio = "16:9" | "9:16" | "1:1";
export type ResolutionPreset = "360p" | "480p" | "576p" | "720p";

export type Dimensions = { preset: ResolutionPreset; width: number; height: number };

export type ModelStudioOptions = {
  id: string;
  fps: number;
  min_duration_s: number;
  max_duration_s: number;
  default_steps: number;
  default_guidance: number;
  default_negative_prompt: string;
  resolutions: Record<AspectRatio, Dimensions[]>;
};

export type StudioOptions = {
  aspect_ratios: AspectRatio[];
  resolutions: ResolutionPreset[];
  styles: { id: string; universe: "realistic" | "animation3d" }[];
  camera_moves: string[];
  prompt_max_length: number;
  negative_prompt_max_length: number;
  models: ModelStudioOptions[];
};

export type GenerationRequest = {
  universe: Universe;
  model_id: string;
  prompt: string;
  negative_prompt: string;
  style: string | null;
  camera: string;
  duration_s: number;
  aspect_ratio: AspectRatio;
  resolution: ResolutionPreset;
  steps: number | null;
  guidance: number | null;
  seed: number | null;
};

export type PreflightCheck = { code: string; severity: Severity; params: Params };

export type PreflightResponse = {
  valid: boolean;
  engine_ready: boolean;
  can_generate: boolean;
  model_status: CompatibilityStatus | null;
  width: number | null;
  height: number | null;
  frames: number | null;
  fps: number | null;
  effective_duration_s: number | null;
  steps: number | null;
  guidance: number | null;
  final_prompt: string;
  final_negative_prompt: string;
  checks: PreflightCheck[];
};

// --- Génération (Phase 4) ----------------------------------------------------------------

export type GenerationState = "starting_engine" | "loading" | "sampling" | "decoding" | "completed" | "failed" | "cancelled";

export type Video = {
  id: string;
  /** « ai » : modèle IA, avec sa requête. « blender » : scène 3D, avec son titre et sa qualité. « montage » : Video Editor. */
  source: "ai" | "blender" | "montage";
  project_id: string | null;
  scene_id: string | null;
  title: string;
  quality: Quality3D | null;
  model_id: string;
  model_name: string;
  request: GenerationRequest | null;
  final_prompt: string;
  width: number;
  height: number;
  frames: number;
  fps: number;
  steps: number;
  guidance: number | null;
  seed: number | null;
  size_bytes: number;
  generation_s: number;
  created_at: string;
  /** Sons ajoutés par AMINA à une copie de la vidéo d'origine. */
  sound: { source_video_id: string; fit: Fit; tracks: (MixTrack & { title: string; kind: AudioKind })[] } | null;
  montage: { montage_id: string; clips: number; has_audio: boolean; burned_subtitles: boolean } | null;
  /** Le fichier contient une piste sonore. */
  has_audio: boolean;
};

export type GenerationJob = {
  id: string;
  project_id: string | null;
  model_id: string;
  model_name: string;
  universe: Universe;
  prompt: string;
  state: GenerationState;
  step: number;
  total_steps: number;
  eta_s: number | null;
  elapsed_s: number;
  cancelling: boolean;
  width: number;
  height: number;
  frames: number;
  fps: number;
  seed: number;
  error: Reason | null;
  video: Video | null;
  started_at: string;
  finished_at: string | null;
};

// --- Projets, préférences, système -------------------------------------------------------

export type ProjectInput = { name: string; universe: Universe; request: GenerationRequest };
export type Project = ProjectInput & { id: string; created_at: string; updated_at: string };

export type Preferences = {
  default_model: string;
  default_aspect_ratio: AspectRatio;
  default_resolution: ResolutionPreset;
  default_duration_s: number;
  default_negative_prompt: string;
};

export type ToolStatus = { id: "pytorch" | "comfyui" | "ffmpeg" | "blender" | "pocket-tts"; found: boolean; version: string | null; detail: string | null };

export type SystemInfo = {
  app_version: string;
  python_version: string;
  data_dir: string;
  database_path: string;
  models_dir: string;
  comfyui_url: string;
  tools: ToolStatus[];
};

// --- Programmes installés depuis AMINA (Phase 8) -------------------------------------------------------

export type ComponentId = "media" | "blender" | "voice" | "engine";
export type ComponentInfo = {
  id: ComponentId;
  name: string;
  version: string;
  license: string;
  source_url: string;
  hosts: string[];
  download_bytes: number;
  installed_bytes: number;
  /** included : déjà fourni par le moteur de génération ; partial : téléchargement interrompu. */
  status: "installed" | "included" | "partial" | "not_installed";
  partial_bytes: number;
  block_reason: Reason | null;
};
/** `step` et `total_steps` : octets de l'étape en cours ; `total_steps` vaut 0 quand elle ne peut pas être mesurée. */
export type ComponentJob = {
  id: string;
  component_id: ComponentId;
  component_name: string;
  state: "downloading" | "extracting" | "installing" | "verifying" | "completed" | "failed" | "cancelled";
  cancelling: boolean;
  step: number;
  total_steps: number;
  speed_bps: number | null;
  elapsed_s: number;
  started_at: string;
  finished_at: string | null;
  error: Reason | null;
};
export type ComponentsResponse = { items: ComponentInfo[]; job: ComponentJob | null; folder: string; free_bytes: number };

// --- Studio 3D : personnages, scènes et rendus Blender (Phase 5) ------------------------------------

export type Quality3D = "draft" | "standard" | "high";
export type Resolution3D = "480p" | "720p" | "1080p";
export type Animation3D = "idle" | "walk" | "run" | "wave" | "jump" | "dance";
export type EnvironmentPreset = "forest" | "city" | "desert" | "snow" | "planet" | "studio";
export type TimeOfDay = "day" | "sunset" | "night";
export type Species = "human" | "robot" | "creature";

export type CharacterSpec = {
  species: Species;
  build: string;
  height: number;
  head_size: number;
  skin: string;
  eyes: string;
  hair_style: string;
  hair: string;
  outfit: string;
  top: string;
  bottom: string;
  shoes: string;
  accent: string;
  accessory: string;
  ears: string;
};

export type CharacterInput = { name: string; spec: CharacterSpec; thumbnail: string | null };
export type Character = CharacterInput & { id: string; created_at: string; updated_at: string };

export type EnvironmentSpec = { preset: EnvironmentPreset; time: TimeOfDay; seed: number; density: number };
export type SceneCharacter = {
  character_id: string;
  animation: Animation3D;
  advance: boolean;
  x: number;
  y: number;
  rotation: number;
};
export type SceneProp = { kind: string; color: string; x: number; y: number; rotation: number; scale: number };
export type SceneCamera = { move: string; distance: number; height: number; angle: number; depth_of_field: boolean };

export type SceneSpec = {
  environment: EnvironmentSpec;
  characters: SceneCharacter[];
  props: SceneProp[];
  camera: SceneCamera;
  duration_s: number;
  aspect_ratio: AspectRatio;
  resolution: Resolution3D;
  quality: Quality3D;
};

export type SceneInput = { name: string; spec: SceneSpec; thumbnail: string | null };
export type Scene = SceneInput & { id: string; created_at: string; updated_at: string };

export type Lighting = {
  sky_top: string;
  sky_horizon: string;
  sun_color: string;
  sun_energy: number;
  sun_elevation: number;
  sun_azimuth: number;
  sun_softness: number;
  ambient: number;
  fill_color: string;
  fill_energy: number;
  fog_amount: number;
  stars: boolean;
  lamps: boolean;
};

export type CameraKey = { frame: number; position: [number, number, number]; target: [number, number, number]; fov: number };

export type ScenePlan = {
  valid: boolean;
  ready: boolean;
  width: number;
  height: number;
  fps: number;
  frames: number;
  samples: number;
  lighting: Lighting;
  camera_keys: CameraKey[];
  travel: number[];
  character_z: number[];
  prop_z: number[];
  estimated_s: number | null;
  checks: PreflightCheck[];
};

export type AssetRequest =
  | { character: CharacterSpec }
  | { prop: { kind: string; color: string } }
  | { environment: EnvironmentSpec };
export type Asset = { id: string; kind: string; size_bytes: number; cached: boolean; build_s: number };

export type RenderState = "preparing" | "rendering" | "completed" | "failed" | "cancelled";
export type RenderJob = {
  id: string;
  scene_id: string;
  scene_name: string;
  state: RenderState;
  frame: number;
  total_frames: number;
  eta_s: number | null;
  elapsed_s: number;
  cancelling: boolean;
  width: number;
  height: number;
  quality: Quality3D;
  error: Reason | null;
  video: Video | null;
  started_at: string;
  finished_at: string | null;
};

export type ExportRequest = { format: "blend" | "glb"; open: boolean };
export type ExportResult = { filename: string; path: string; size_bytes: number; opened: boolean };

export type ThreeDOptions = {
  status: { installed: boolean; blender_version: string | null };
  species: Species[];
  builds: string[];
  hair_styles: string[];
  outfits: string[];
  accessories: string[];
  ears: string[];
  animations: Animation3D[];
  moving_animations: Animation3D[];
  environments: EnvironmentPreset[];
  times: TimeOfDay[];
  props: { kind: string; default_color: string }[];
  camera_moves: string[];
  resolutions: Resolution3D[];
  qualities: Quality3D[];
  max_characters: number;
  max_props: number;
  character_presets: { id: string; name: string; spec: CharacterSpec }[];
};

// --- Gestionnaire de modèles (Phase 3) ---------------------------------------------------------

export type Reason = { code: string; params: Params };
export type InstallStatus = "installed" | "partial" | "not_installed" | "unavailable";
export type JobState = "preparing" | "downloading" | "verifying" | "completed" | "failed" | "cancelled";
export type FileState = "pending" | "checking" | "downloading" | "verifying" | "done" | "already_present";

export type StorageInfo = {
  models_dir: string;
  default_models_dir: string;
  source: "env" | "custom" | "default";
  free_bytes: number;
  total_bytes: number;
  reserve_bytes: number;
};

export type FileStatus = {
  role: FileRole;
  filename: string;
  folder: string;
  repo: string;
  size_bytes: number;
  installed: boolean;
  partial_bytes: number;
};

export type ManagedModel = {
  model_id: string;
  kind: "video" | "voice" | "sound";
  language: VoiceLanguageId | null;
  /** Essayé réellement avec AMINA. */
  tested: boolean;
  notes: Record<string, string>;
  name: string;
  license: string;
  license_status: LicenseStatus;
  license_url: string | null;
  source_url: string;
  compatibility: CompatibilityStatus;
  recommended: boolean;
  status: InstallStatus;
  files: FileStatus[];
  total_bytes: number;
  installed_bytes: number;
  missing_bytes: number;
  block_reason: Reason | null;
  needs_license_acceptance: boolean;
  needs_incompatible_confirmation: boolean;
};

export type DownloadJob = {
  model_id: string;
  model_name: string;
  state: JobState;
  files: { filename: string; role: FileRole; size_bytes: number; done_bytes: number; state: FileState }[];
  done_bytes: number;
  total_bytes: number;
  speed_bps: number | null;
  eta_s: number | null;
  current_file: string | null;
  error: Reason | null;
  started_at: string;
  finished_at: string | null;
};

export type ModelManagerResponse = { storage: StorageInfo; items: ManagedModel[]; audio: ManagedModel[]; job: DownloadJob | null };
export type DownloadRequest = { accept_license: boolean; accept_incompatible: boolean };

/* Phase 6 : voix et audio */

export type VoiceLanguageId = "fr" | "en" | "es" | "it" | "de" | "pt" | "nl";
export type AudioKind = "voice" | "sound";
/** Si le son dépasse la vidéo : le couper, tenir la dernière image, ou répéter la vidéo. */
export type Fit = "video" | "freeze" | "loop";

export type Voice = { id: string; name: string; gender: "female" | "male"; native: VoiceLanguageId; credit: string };
export type VoiceLanguage = {
  id: VoiceLanguageId;
  model_id: string;
  installed: boolean;
  tested: boolean;
  converts_numbers: boolean;
  download_bytes: number;
  voices: Voice[];
};
export type SoundPreset = { id: string; group: "nature" | "place" | "action"; prompt: string; duration_s: number };

export type AudioOptions = {
  voice_program: string | null;
  media_ready: boolean;
  engine_ready: boolean;
  languages: VoiceLanguage[];
  sound_model_id: string;
  sound_installed: boolean;
  sound_download_bytes: number;
  sound_presets: SoundPreset[];
  /** Null : ComfyUI est déjà chargé, la mémoire libre ne dit rien d'utile. */
  available_ram_gb: number | null;
  limits: {
    text_max_length: number;
    lines_max: number;
    tracks_max: number;
    sound_prompt_max_length: number;
    sound_min_s: number;
    sound_max_s: number;
    mix_max_s: number;
  };
};

export type VoiceRequest = {
  title: string;
  language: VoiceLanguageId;
  lines: { voice: string; text: string }[];
  pause_s: number;
  speed: number;
  seed: number | null;
};
export type SoundRequest = { title: string; prompt: string; duration_s: number; seed: number | null };
export type MixTrack = { audio_id: string; start_s: number; volume: number; loop: boolean; fade_in_s: number; fade_out_s: number };
export type MixRequest = { video_id: string; tracks: MixTrack[]; fit: Fit };

export type AudioClip = {
  id: string;
  kind: AudioKind;
  title: string;
  duration_s: number;
  sample_rate: number;
  channels: number;
  size_bytes: number;
  peaks: number[];
  model_id: string;
  model_name: string;
  seed: number;
  compute_s: number;
  created_at: string;
  voice_request: VoiceRequest | null;
  sound_request: SoundRequest | null;
  segments: { voice: string; text: string; start_s: number; end_s: number }[];
};

export type AudioJobState =
  | "preparing"
  | "speaking"
  | "starting_engine"
  | "loading"
  | "sampling"
  | "finishing"
  | "encoding"
  | "completed"
  | "failed"
  | "cancelled";

export type AudioJob = {
  id: string;
  kind: AudioKind | "mix";
  title: string;
  state: AudioJobState;
  step: number;
  total_steps: number;
  audio_s: number;
  elapsed_s: number;
  cancelling: boolean;
  error: Reason | null;
  clip: AudioClip | null;
  video: Video | null;
  started_at: string;
  finished_at: string | null;
};

// --- Montage ----------------------------------------------------------------------------------------------

export type Transition = "cut" | "fade" | "black" | "white" | "wipe" | "slide" | "circle";
export type ClipFit = "blur" | "cover" | "contain";
export type MontageResolution = "480p" | "720p" | "1080p";
export type SubtitleStyle = "outline" | "box" | "yellow";
export type SubtitleSize = "small" | "medium" | "large";
export type SubtitlePosition = "bottom" | "middle" | "top";

export type MontageClip = {
  video_id: string;
  start_s: number;
  /** null : jusqu'à la fin de la vidéo. */
  end_s: number | null;
  fit: ClipFit;
  focus: number;
  volume: number;
  /** Passage vers le clip suivant. */
  transition: Transition;
  transition_s: number;
};

export type SubtitleCue = { start_s: number; end_s: number; text: string };
export type Subtitles = { burned: boolean; style: SubtitleStyle; size: SubtitleSize; position: SubtitlePosition; cues: SubtitleCue[] };

export type MontageSpec = {
  aspect_ratio: AspectRatio;
  resolution: MontageResolution;
  fps: 24 | 30;
  clips: MontageClip[];
  tracks: MixTrack[];
  subtitles: Subtitles;
  opening_s: number;
  closing_s: number;
};

export type MontageInput = { name: string; spec: MontageSpec; thumbnail: string | null };
export type Montage = MontageInput & { id: string; created_at: string; updated_at: string };

export type MontagePlan = {
  ready: boolean;
  width: number;
  height: number;
  fps: number;
  frames: number;
  duration_s: number;
  clips: { first_frame: number; frames: number; transition_frames: number }[];
  checks: PreflightCheck[];
};

export type MontageOptions = {
  media_ready: boolean;
  sizes: Record<MontageResolution, Record<AspectRatio, [number, number]>>;
  limits: {
    clips_max: number;
    tracks_max: number;
    cues_max: number;
    cue_text_max: number;
    montage_max_s: number;
    transition_min_s: number;
    transition_max_s: number;
    opening_max_s: number;
  };
};

export type MontageJob = {
  id: string;
  montage_id: string;
  montage_name: string;
  state: "preparing" | "encoding" | "completed" | "failed" | "cancelled";
  step: number;
  total_steps: number;
  eta_s: number | null;
  elapsed_s: number;
  cancelling: boolean;
  error: Reason | null;
  video: Video | null;
  started_at: string;
  finished_at: string | null;
};
