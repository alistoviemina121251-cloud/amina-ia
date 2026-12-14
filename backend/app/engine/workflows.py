"""Workflows ComfyUI (format API), un par modèle réellement intégré et testé.

Un modèle du catalogue absent de `WORKFLOWS` n'est pas encore pris en charge : l'interface l'indique
et refuse de générer.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from app.schemas.models import DownloadableModel, FileRole, ModelSpec

Workflow = dict[str, dict[str, Any]]


@dataclass(frozen=True)
class WorkflowParams:
    prompt: str
    negative_prompt: str
    width: int
    height: int
    frames: int
    fps: int
    steps: int
    guidance: float
    seed: int
    output_prefix: str


def _filename(model: DownloadableModel, role: FileRole) -> str:
    return next(file.filename for file in model.files if file.role == role)


def build_wan21_t2v(model: ModelSpec, params: WorkflowParams) -> Workflow:
    """Wan 2.1 texte→vidéo, avec les réglages du modèle de workflow officiel (uni_pc, simple, shift 8)."""
    return {
        "unet": {
            "class_type": "UNETLoader",
            "inputs": {"unet_name": _filename(model, "diffusion_model"), "weight_dtype": "default"},
        },
        "clip": {
            "class_type": "CLIPLoader",
            "inputs": {"clip_name": _filename(model, "text_encoder"), "type": "wan", "device": "default"},
        },
        "vae": {"class_type": "VAELoader", "inputs": {"vae_name": _filename(model, "vae")}},
        "positive": {"class_type": "CLIPTextEncode", "inputs": {"text": params.prompt, "clip": ["clip", 0]}},
        "negative": {"class_type": "CLIPTextEncode", "inputs": {"text": params.negative_prompt, "clip": ["clip", 0]}},
        "latent": {
            "class_type": "EmptyHunyuanLatentVideo",
            "inputs": {"width": params.width, "height": params.height, "length": params.frames, "batch_size": 1},
        },
        "shift": {"class_type": "ModelSamplingSD3", "inputs": {"model": ["unet", 0], "shift": 8.0}},
        "sampler": {
            "class_type": "KSampler",
            "inputs": {
                "model": ["shift", 0],
                "positive": ["positive", 0],
                "negative": ["negative", 0],
                "latent_image": ["latent", 0],
                "seed": params.seed,
                "steps": params.steps,
                "cfg": params.guidance,
                "sampler_name": "uni_pc",
                "scheduler": "simple",
                "denoise": 1.0,
            },
        },
        # Décodage par tuiles : tient dans 4 Go de mémoire vidéo.
        "decode": {
            "class_type": "VAEDecodeTiled",
            "inputs": {
                "samples": ["sampler", 0],
                "vae": ["vae", 0],
                "tile_size": 256,
                "overlap": 64,
                "temporal_size": 64,
                "temporal_overlap": 8,
            },
        },
        "video": {"class_type": "CreateVideo", "inputs": {"images": ["decode", 0], "fps": float(params.fps)}},
        "save": {
            "class_type": "SaveVideo",
            "inputs": {
                "video": ["video", 0],
                "filename_prefix": params.output_prefix,
                "format": "mp4",
                "format.codec": "h264",
            },
        },
    }


WORKFLOWS: dict[str, Callable[[ModelSpec, WorkflowParams], Workflow]] = {
    "wan2.1-t2v-1.3b": build_wan21_t2v,
}


SOUND_STEPS = 8


def build_stable_audio_sfx(model: DownloadableModel, *, prompt: str, seconds: float, seed: int, output_prefix: str) -> Workflow:
    """Bruitage avec Stable Audio 3, aux réglages du workflow officiel (lcm, simple, 8 étapes, sans guidage)."""
    return {
        "checkpoint": {"class_type": "CheckpointLoaderSimple", "inputs": {"ckpt_name": _filename(model, "checkpoint")}},
        "clip": {
            "class_type": "CLIPLoader",
            "inputs": {"clip_name": _filename(model, "text_encoder"), "type": "stable_audio", "device": "default"},
        },
        "positive": {"class_type": "CLIPTextEncode", "inputs": {"text": prompt, "clip": ["clip", 0]}},
        "negative": {"class_type": "CLIPTextEncode", "inputs": {"text": "", "clip": ["clip", 0]}},
        "latent": {"class_type": "EmptyLatentAudio", "inputs": {"seconds": seconds, "batch_size": 1}},
        "sampler": {
            "class_type": "KSampler",
            "inputs": {
                "model": ["checkpoint", 0],
                "positive": ["positive", 0],
                "negative": ["negative", 0],
                "latent_image": ["latent", 0],
                "seed": seed,
                "steps": SOUND_STEPS,
                "cfg": 1.0,
                "sampler_name": "lcm",
                "scheduler": "simple",
                "denoise": 1.0,
            },
        },
        "decode": {"class_type": "VAEDecodeAudio", "inputs": {"samples": ["sampler", 0], "vae": ["checkpoint", 2]}},
        "save": {
            "class_type": "SaveAudioAdvanced",
            "inputs": {"audio": ["decode", 0], "filename_prefix": output_prefix, "format": "flac"},
        },
    }


def is_supported(model_id: str) -> bool:
    return model_id in WORKFLOWS
