"""Catalogue des modèles de génération vidéo connus d'AMINA IA.

Ce module décrit les modèles IA (et non des tables de base de données).
Les exigences sont des ordres de grandeur pour la variante prévue (quantifiée quand c'est utile).
Elles proviennent des fiches officielles et des retours de la communauté ComfyUI.
Elles seront remplacées par des mesures réelles au fil des tests (Phase 4).

Pour ajouter un modèle : ajouter une entrée ici, puis un test dans `tests/test_compatibility.py`.

Fichiers (Phase 3) : chaque fichier est épinglé sur un commit Hugging Face, avec sa taille exacte et son
empreinte SHA-256, relevées via l'API Hugging Face en décembre 2026. Le gestionnaire de modèles refuse tout
fichier dont la taille ou l'empreinte diffère. Rien n'est téléchargé sans une action de l'utilisateur.
"""

from __future__ import annotations

from app.schemas.models import ModelFile, ModelSpec

APACHE_2 = "https://www.apache.org/licenses/LICENSE-2.0"

_WAN21_REV = "d6258323e18f14c60d37899da97ca555f3118259"  # Comfy-Org/Wan-2.1 (Apache-2.0)
_WAN22_REV = "5df3a4a3ed0628002308022198249dbbbd045d09"  # Comfy-Org/Wan-2.2 (Apache-2.0)

WAN21_T2V_1_3B = ModelFile(
    role="diffusion_model",
    repo="Comfy-Org/Wan-2.1",
    revision=_WAN21_REV,
    path="split_files/diffusion_models/wan2.1_t2v_1.3B_fp16.safetensors",
    folder="diffusion_models",
    size_bytes=2_838_303_560,
    sha256="be531024cd9018cb5b48c40cfbb6a6191645b1c792eb8bf4f8c1c6e10f924dc5",
)
# Encodeur de texte commun à tous les modèles Wan, au format int8 natif de ComfyUI.
UMT5_XXL_INT8 = ModelFile(
    role="text_encoder",
    repo="Comfy-Org/Wan-2.1",
    revision=_WAN21_REV,
    path="split_files/text_encoders/umt5_xxl_int8_convrot.safetensors",
    folder="text_encoders",
    size_bytes=5_690_749_617,
    sha256="79e9ab4946df522669350682a59efd9d9cf4f5db84b2e6f7e4e56d3647247c57",
)
WAN21_VAE = ModelFile(
    role="vae",
    repo="Comfy-Org/Wan-2.1",
    revision=_WAN21_REV,
    path="split_files/vae/wan_2.1_vae.safetensors",
    folder="vae",
    size_bytes=253_815_318,
    sha256="2fc39d31359a4b0a64f55876d8ff7fa8d780956ae2cb13463b0223e15148976b",
)
# Prompt négatif publié par l'équipe Wan, dans sa traduction anglaise (documentation Diffusers).
# Les termes « style, works, paintings, images » en sont retirés : le studio ne les ajoute que hors animation 3D.
WAN_NEGATIVE_PROMPT = (
    "bright tones, overexposed, static, blurred details, subtitles, overall gray, worst quality, low quality, "
    "JPEG compression residue, ugly, incomplete, extra fingers, poorly drawn hands, poorly drawn faces, deformed, "
    "disfigured, misshapen limbs, fused fingers, still picture, messy background, three legs, "
    "many people in the background, walking backwards"
)
SD15_CHECKPOINT = ModelFile(
    role="checkpoint",
    repo="stable-diffusion-v1-5/stable-diffusion-v1-5",
    revision="451f4fe16113bff5a5d2269ed5ad43b0592e9a14",
    path="v1-5-pruned-emaonly.safetensors",
    folder="checkpoints",
    size_bytes=4_265_146_304,
    sha256="6ce0161689b3853acaa03779ec93eafe75a02f4ced659bee03f50797806fa2fa",
)
# Seul format officiel publié : .ckpt (pickle). L'empreinte SHA-256 garantit qu'il s'agit du fichier officiel.
ANIMATEDIFF_V3_MOTION = ModelFile(
    role="motion_module",
    repo="guoyww/animatediff",
    revision="fdfe36afa161e51b3e9c24022b0e368d59e7345e",
    path="v3_sd15_mm.ckpt",
    folder="animatediff_models",
    size_bytes=1_673_262_583,
    sha256="2412711886f61091846f53204aabc38aa6e09356d62a9808abe4daa802168343",
)
WAN22_TI2V_5B = ModelFile(
    role="diffusion_model",
    repo="Comfy-Org/Wan-2.2",
    revision=_WAN22_REV,
    path="split_files/diffusion_models/wan2.2_ti2v_5B_fp16.safetensors",
    folder="diffusion_models",
    size_bytes=9_999_658_848,
    sha256="456f901338bd9eadbded3828b819109a9b68e8a525ca5cf8d0049a69fcfeca1e",
)
WAN22_VAE = ModelFile(
    role="vae",
    repo="Comfy-Org/Wan-2.2",
    revision=_WAN22_REV,
    path="split_files/vae/wan2.2_vae.safetensors",
    folder="vae",
    size_bytes=1_409_400_960,
    sha256="e40321bd36b9709991dae2530eb4ac303dd168276980d3e9bc4b6e2b75fed156",
)
WAN22_T2V_14B_HIGH = ModelFile(
    role="diffusion_model",
    repo="Comfy-Org/Wan-2.2",
    revision=_WAN22_REV,
    path="split_files/diffusion_models/wan2.2_t2v_high_noise_14B_fp8_scaled.safetensors",
    folder="diffusion_models",
    size_bytes=14_293_923_632,
    sha256="cad711ae211c8b23455ec68cd6a190a33a3d874234a77eb57266d73f8f0e6c9f",
)
WAN22_T2V_14B_LOW = ModelFile(
    role="diffusion_model",
    repo="Comfy-Org/Wan-2.2",
    revision=_WAN22_REV,
    path="split_files/diffusion_models/wan2.2_t2v_low_noise_14B_fp8_scaled.safetensors",
    folder="diffusion_models",
    size_bytes=14_293_923_632,
    sha256="e71b96d7c82e638694c5e7fb98fac4bfb0e4ddc5fbbb4b1df40da8f0f1278a97",
)

MODEL_CATALOG: tuple[ModelSpec, ...] = (
    ModelSpec(
        id="animatediff-sd15",
        name="AnimateDiff v3 + Stable Diffusion 1.5",
        publisher="Guo et al. / Runway & Stability AI",
        license="Apache-2.0 (AnimateDiff) + CreativeML OpenRAIL-M (SD 1.5)",
        license_status="conditional",
        source_url="https://github.com/guoyww/AnimateDiff",
        license_url="https://huggingface.co/stable-diffusion-v1-5/stable-diffusion-v1-5",
        engine="comfyui",
        tasks=["text_to_video"],
        style="stylized",
        min_vram_gb=4,
        recommended_vram_gb=6,
        min_ram_gb=8,
        recommended_ram_gb=16,
        disk_gb=6,
        max_resolution="512×512",
        typical_clip_seconds=2,
        quality_rank=1,
        fps=8,
        frame_step=1,
        min_frames=8,
        max_frames=32,
        pixel_multiple=8,
        max_pixels=512 * 512,
        default_steps=20,
        default_guidance=7.5,
        notes={
            "fr": "Solution de repli la plus fiable sur 4 Go. Clips courts (16 images), rendu plutôt stylisé.",
            "en": "Most reliable fallback on 4 GB. Short clips (16 frames), rather stylized look.",
        },
        files=[SD15_CHECKPOINT, ANIMATEDIFF_V3_MOTION],
    ),
    ModelSpec(
        id="wan2.1-t2v-1.3b",
        name="Wan 2.1 T2V 1.3B",
        publisher="Alibaba — Wan team",
        license="Apache-2.0",
        license_status="permissive",
        source_url="https://huggingface.co/Wan-AI/Wan2.1-T2V-1.3B",
        license_url=APACHE_2,
        engine="comfyui",
        tasks=["text_to_video"],
        style="realistic",
        min_vram_gb=4,
        recommended_vram_gb=8,
        min_ram_gb=8,
        recommended_ram_gb=16,
        disk_gb=9,
        max_resolution="832×480",
        typical_clip_seconds=3,
        quality_rank=2,
        fps=16,
        frame_step=4,
        min_frames=5,
        max_frames=81,
        pixel_multiple=16,
        max_pixels=832 * 480,
        default_steps=30,
        default_guidance=6.0,
        negative_prompt=WAN_NEGATIVE_PROMPT,
        native_resolution="480p",
        good_min_steps=20,
        notes={
            "fr": "Meilleur candidat texte→vidéo pour 4-6 Go de VRAM. Lent sur 4 Go.",
            "en": "Best text-to-video candidate for 4-6 GB of VRAM. Slow on 4 GB.",
        },
        files=[WAN21_T2V_1_3B, UMT5_XXL_INT8, WAN21_VAE],
    ),
    ModelSpec(
        id="ltx-video-2b",
        name="LTX-Video 2B",
        publisher="Lightricks",
        license="Licence Lightricks (variable selon la version)",
        license_status="to_verify",
        source_url="https://huggingface.co/Lightricks/LTX-Video",
        license_url="https://huggingface.co/Lightricks/LTX-Video",
        engine="comfyui",
        tasks=["text_to_video", "image_to_video"],
        style="realistic",
        min_vram_gb=6,
        recommended_vram_gb=8,
        min_ram_gb=16,
        recommended_ram_gb=32,
        disk_gb=10,
        max_resolution="768×512",
        typical_clip_seconds=4,
        quality_rank=3,
        fps=24,
        frame_step=8,
        min_frames=9,
        max_frames=121,
        pixel_multiple=32,
        max_pixels=832 * 480,
        default_steps=30,
        default_guidance=3.0,
        notes={
            "fr": "Rapide, gère l'image→vidéo. Licence à vérifier précisément avant intégration : téléchargement non proposé d'ici là.",
            "en": "Fast, supports image-to-video. License must be checked precisely before integration: no download offered until then.",
        },
        files=[],
    ),
    ModelSpec(
        id="wan2.2-ti2v-5b",
        name="Wan 2.2 TI2V 5B",
        publisher="Alibaba — Wan team",
        license="Apache-2.0",
        license_status="permissive",
        source_url="https://huggingface.co/Wan-AI/Wan2.2-TI2V-5B",
        license_url=APACHE_2,
        engine="comfyui",
        tasks=["text_to_video", "image_to_video"],
        style="realistic",
        min_vram_gb=8,
        recommended_vram_gb=12,
        min_ram_gb=16,
        recommended_ram_gb=32,
        disk_gb=17,
        max_resolution="1280×704",
        typical_clip_seconds=5,
        quality_rank=4,
        fps=24,
        frame_step=4,
        min_frames=5,
        max_frames=121,
        pixel_multiple=32,
        max_pixels=1280 * 704,
        default_steps=30,
        default_guidance=5.0,
        notes={
            "fr": "Texte et image→vidéo en 720p. Référence du profil CREATOR.",
            "en": "Text and image-to-video at 720p. Reference model for the CREATOR profile.",
        },
        files=[WAN22_TI2V_5B, UMT5_XXL_INT8, WAN22_VAE],
    ),
    ModelSpec(
        id="wan2.2-a14b",
        name="Wan 2.2 A14B (T2V / I2V)",
        publisher="Alibaba — Wan team",
        license="Apache-2.0",
        license_status="permissive",
        source_url="https://huggingface.co/Wan-AI/Wan2.2-T2V-A14B",
        license_url=APACHE_2,
        engine="comfyui",
        tasks=["text_to_video", "image_to_video"],
        style="realistic",
        min_vram_gb=12,
        recommended_vram_gb=24,
        min_ram_gb=32,
        recommended_ram_gb=64,
        disk_gb=35,
        max_resolution="1280×720",
        typical_clip_seconds=5,
        quality_rank=5,
        fps=16,
        frame_step=4,
        min_frames=5,
        max_frames=81,
        pixel_multiple=16,
        max_pixels=1280 * 720,
        default_steps=40,
        default_guidance=4.0,
        notes={
            "fr": "Qualité cinématographique. Réservé au profil STUDIO.",
            "en": "Cinematic quality. STUDIO profile only.",
        },
        files=[WAN22_T2V_14B_HIGH, WAN22_T2V_14B_LOW, UMT5_XXL_INT8, WAN21_VAE],
    ),
)


def get_model(model_id: str) -> ModelSpec | None:
    return next((model for model in MODEL_CATALOG if model.id == model_id), None)
