"""Logique du studio : résolutions, nombre d'images, composition du prompt et pré-vol.

Le pré-vol vérifie qu'une requête est cohérente AVANT toute génération :
- le modèle tourne-t-il sur cette machine ?
- la résolution et la durée sont-elles prises en charge ?
- le prompt est-il exploitable ?
Il ne génère rien et ne simule rien.
"""

from __future__ import annotations

from app.engine import workflows
from app.models.catalog import MODEL_CATALOG, get_model
from app.schemas.hardware import HardwareReport
from app.schemas.models import ModelSpec
from app.schemas.studio import (
    NEGATIVE_PROMPT_MAX_LENGTH,
    PROMPT_MAX_LENGTH,
    AspectRatio,
    Dimensions,
    GenerationRequest,
    ModelStudioOptions,
    PreflightCheck,
    PreflightResponse,
    ResolutionPreset,
    StudioOptions,
    StyleOption,
)
from app.services.compatibility import evaluate_model

ASPECT_RATIOS: tuple[AspectRatio, ...] = ("16:9", "9:16", "1:1")
RESOLUTION_PRESETS: tuple[ResolutionPreset, ...] = ("360p", "480p", "576p", "720p")
_rank = RESOLUTION_PRESETS.index

# Tailles de référence (largeur, hauteur) par préréglage et format, alignées sur les tailles natives de Wan.
_BASE_DIMENSIONS: dict[ResolutionPreset, dict[AspectRatio, tuple[int, int]]] = {
    "360p": {"16:9": (640, 352), "9:16": (352, 640), "1:1": (384, 384)},
    "480p": {"16:9": (832, 480), "9:16": (480, 832), "1:1": (512, 512)},
    "576p": {"16:9": (1024, 576), "9:16": (576, 1024), "1:1": (640, 640)},
    "720p": {"16:9": (1280, 720), "9:16": (720, 1280), "1:1": (960, 960)},
}

# Fragments ajoutés au prompt. En anglais : les modèles vidéo actuels comprennent mieux l'anglais.
STYLE_FRAGMENTS: dict[str, tuple[str, str]] = {
    # id: (univers, fragment)
    "cinematic": ("realistic", "cinematic film still, anamorphic lens, shallow depth of field, natural film grain, dramatic lighting"),
    "photoreal": ("realistic", "photorealistic, ultra detailed, realistic skin and materials, natural lighting"),
    "documentary": ("realistic", "documentary footage, handheld camera, natural light, realistic textures"),
    "commercial": ("realistic", "high-end commercial, clean studio lighting, crisp details, polished look"),
    "cartoon3d": ("animation3d", "3D animated cartoon style, stylized characters, vibrant colors, soft global illumination"),
    "semi_realistic3d": ("animation3d", "semi-realistic 3D animation, detailed CGI characters, cinematic render"),
    "fantasy3d": ("animation3d", "fantasy 3D animated world, magical atmosphere, volumetric light, rich colors"),
    "clay": ("animation3d", "claymation style, handcrafted clay textures, stop-motion look"),
}

CAMERA_FRAGMENTS: dict[str, str] = {
    "static": "static camera",
    "zoom_in": "slow zoom in",
    "zoom_out": "slow zoom out",
    "tracking": "smooth tracking shot, camera dolly forward",
    "pan_left": "camera pans slowly to the left",
    "pan_right": "camera pans slowly to the right",
    "orbit": "camera slowly orbits around the subject",
    "close_up": "close-up shot",
    "wide": "wide establishing shot",
    "aerial": "aerial drone shot, bird's-eye view",
}

DEFAULT_NEGATIVE_PROMPT = (
    "blurry, low quality, worst quality, distorted, deformed, extra limbs, watermark, text, logo, jpeg artifacts"
)
ILLUSTRATION_NEGATIVE = "style, works, paintings, images"


def dimensions_for(model: ModelSpec, aspect: AspectRatio, preset: ResolutionPreset) -> tuple[int, int] | None:
    """Taille réelle pour ce modèle (alignée sur son multiple), ou None si elle dépasse ses capacités."""
    base_width, base_height = _BASE_DIMENSIONS[preset][aspect]
    multiple = model.pixel_multiple
    width = base_width // multiple * multiple
    height = base_height // multiple * multiple
    if width * height > model.max_pixels:
        return None
    return width, height


def supported_resolutions(model: ModelSpec) -> dict[AspectRatio, list[Dimensions]]:
    result: dict[AspectRatio, list[Dimensions]] = {}
    for aspect in ASPECT_RATIOS:
        options: list[Dimensions] = []
        for preset in RESOLUTION_PRESETS:
            size = dimensions_for(model, aspect, preset)
            if size is not None:
                options.append(Dimensions(preset=preset, width=size[0], height=size[1]))
        result[aspect] = options
    return result


def frames_for(model: ModelSpec, duration_s: float) -> int:
    """Nombre d'images respectant la règle du modèle (frame_step × n + 1), sans plafonnement."""
    step = model.frame_step
    n = max(0, round((duration_s * model.fps - 1) / step))
    return max(model.min_frames, n * step + 1)


def max_duration_s(model: ModelSpec) -> float:
    return round(model.max_frames / model.fps, 2)


def min_duration_s(model: ModelSpec) -> float:
    return round(model.min_frames / model.fps, 2)


def default_negative_prompt(model: ModelSpec | None, *, stylized: bool = False) -> str:
    """Prompt négatif conseillé. Hors animation 3D, il écarte aussi les rendus « dessin » et « peinture »."""
    if model is None or model.negative_prompt is None:
        return DEFAULT_NEGATIVE_PROMPT
    return model.negative_prompt if stylized else f"{model.negative_prompt}, {ILLUSTRATION_NEGATIVE}"


def is_stylized(request: GenerationRequest) -> bool:
    return request.universe == "animation3d" or STYLE_FRAGMENTS.get(request.style or "", ("", ""))[0] == "animation3d"


def compose_prompt(request: GenerationRequest) -> tuple[str, str]:
    """Prompt final envoyé au modèle : description + mouvement de caméra + style."""
    parts = [request.prompt.strip().rstrip(".")]
    if request.camera in CAMERA_FRAGMENTS and request.camera != "static":
        parts.append(CAMERA_FRAGMENTS[request.camera])
    if request.style in STYLE_FRAGMENTS:
        parts.append(STYLE_FRAGMENTS[request.style][1])
    final_prompt = ". ".join(part for part in parts if part)
    negative = request.negative_prompt.strip() or default_negative_prompt(
        get_model(request.model_id), stylized=is_stylized(request)
    )
    return final_prompt, negative


def build_studio_options() -> StudioOptions:
    return StudioOptions(
        aspect_ratios=list(ASPECT_RATIOS),
        resolutions=list(RESOLUTION_PRESETS),
        styles=[StyleOption(id=style_id, universe=universe) for style_id, (universe, _) in STYLE_FRAGMENTS.items()],
        camera_moves=list(CAMERA_FRAGMENTS),
        prompt_max_length=PROMPT_MAX_LENGTH,
        negative_prompt_max_length=NEGATIVE_PROMPT_MAX_LENGTH,
        models=[
            ModelStudioOptions(
                id=model.id,
                fps=model.fps,
                min_duration_s=min_duration_s(model),
                max_duration_s=max_duration_s(model),
                default_steps=model.default_steps,
                default_guidance=model.default_guidance,
                default_negative_prompt=default_negative_prompt(model),
                resolutions=supported_resolutions(model),
            )
            for model in MODEL_CATALOG
        ],
    )


def preflight(
    request: GenerationRequest,
    hardware: HardwareReport,
    *,
    engine_ready: bool = False,
    model_installed: bool | None = None,
) -> PreflightResponse:
    """`model_installed` : None si inconnu, sinon indique si les fichiers du modèle sont téléchargés."""
    checks: list[PreflightCheck] = []
    final_prompt, final_negative = compose_prompt(request)

    def check(code: str, severity: str, **params: float | str) -> None:
        checks.append(PreflightCheck(code=code, severity=severity, params=params))  # type: ignore[arg-type]

    model = get_model(request.model_id)
    if model is None:
        check("MODEL_UNKNOWN", "critical", model_id=request.model_id)
        return PreflightResponse(
            valid=False,
            engine_ready=engine_ready,
            can_generate=False,
            final_prompt=final_prompt,
            final_negative_prompt=final_negative,
            checks=checks,
        )

    compatibility = evaluate_model(model, hardware, installed=bool(model_installed), engine_installed=engine_ready)
    if compatibility.status == "incompatible":
        check("MODEL_INCOMPATIBLE", "critical", model=model.name)
    elif compatibility.status == "disk_space_needed":
        check(
            "MODEL_DISK_SPACE_NEEDED",
            "critical",
            required_gb=compatibility.disk_required_gb,
            free_gb=hardware.disk.free_gb,
        )
    elif compatibility.status == "limited":
        check("MODEL_LIMITED", "warning", model=model.name)
    if model.license_status == "to_verify":
        check("LICENSE_TO_VERIFY", "warning", model=model.name)
    if model_installed is False and model.files:
        check("MODEL_NOT_DOWNLOADED", "warning", model=model.name)
    supported = workflows.is_supported(model.id)
    if not supported:
        check("MODEL_NOT_INTEGRATED", "warning", model=model.name)

    if not request.prompt.strip():
        check("PROMPT_EMPTY", "critical")
    if request.style is not None and request.style not in STYLE_FRAGMENTS:
        check("STYLE_UNKNOWN", "critical", style=request.style)
    if request.camera not in CAMERA_FRAGMENTS:
        check("CAMERA_UNKNOWN", "critical", camera=request.camera)

    size = dimensions_for(model, request.aspect_ratio, request.resolution)
    if size is None:
        check("RESOLUTION_NOT_SUPPORTED", "critical", resolution=request.resolution, max=model.max_resolution)
    elif model.native_resolution and _rank(request.resolution) < _rank(model.native_resolution):
        check("RESOLUTION_BELOW_NATIVE", "info", resolution=request.resolution, native=model.native_resolution)
    steps = request.steps or model.default_steps
    if model.good_min_steps and steps < model.good_min_steps:
        check("LOW_STEPS", "warning", steps=steps, recommended=model.default_steps)

    frames = frames_for(model, request.duration_s)
    effective = round(frames / model.fps, 2)
    if frames > model.max_frames:
        check("DURATION_TOO_LONG", "critical", requested_s=request.duration_s, max_s=max_duration_s(model))
    elif abs(effective - request.duration_s) >= 0.05:
        check("DURATION_ADJUSTED", "info", requested_s=request.duration_s, effective_s=effective, frames=frames)

    if not engine_ready:
        check("ENGINE_NOT_INSTALLED", "warning")

    valid = not any(item.severity == "critical" for item in checks)
    return PreflightResponse(
        valid=valid,
        engine_ready=engine_ready,
        can_generate=valid and engine_ready and supported and model_installed is not False,
        model_status=compatibility.status,
        width=size[0] if size else None,
        height=size[1] if size else None,
        frames=frames,
        fps=model.fps,
        effective_duration_s=effective,
        steps=steps,
        guidance=request.guidance if request.guidance is not None else model.default_guidance,
        final_prompt=final_prompt,
        final_negative_prompt=final_negative,
        checks=checks,
    )
