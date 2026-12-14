"""Catalogue audio : langues et voix de Pocket TTS, modèle de bruitages.

Fichiers épinglés sur un commit Hugging Face, avec leur taille et leur empreinte SHA-256 (relevées en décembre 2026).

Choix des voix. Pocket TTS en publie 27 par langue. Sont écartées celles dont la licence interdit l'usage commercial
(cosette : Expresso, jean : EARS, CC BY-NC) ou reste inconnue (juergen, rafael). En français, sept voix sont gardées : les plus
claires de celles qui ont été essayées, d'après une transcription automatique (voir docs/audio-phase6.md).
"""

from __future__ import annotations

from typing import Literal

from app.schemas.audio import AudioModelSpec, SoundPreset, Voice
from app.schemas.models import FileRole, ModelFile

POCKET_REPO = "kyutai/pocket-tts-without-voice-cloning"
POCKET_REVISION = "0fc18535ef60b43603130f82832a2b6dbbe6b04b"
CC_BY_4 = "https://creativecommons.org/licenses/by/4.0/"

# Nom du modèle Pocket TTS par langue. En français, la version à 24 couches est la meilleure et reste plus rapide que la parole.
ENGINE_NAMES = {
    "fr": "french_24l",
    "en": "english",
    "es": "spanish",
    "it": "italian",
    "de": "german",
    "pt": "portuguese",
    "nl": "dutch",
}
# Langues dont la voix a réellement été essayée avec AMINA.
TESTED_LANGUAGES = ("fr", "en")

_VCTK = "VCTK (Université d'Édimbourg), CC BY 4.0"
_LIBRIVOX = "LibriVox / Voice-Zero, CC0"
_DONATION = "Don de voix Unmute (Kyutai), CC0"
_COMMON_VOICE = "Mozilla Common Voice, CC0"

VOICES: tuple[Voice, ...] = (
    Voice(id="estelle", name="Estelle", gender="female", native="fr", credit="Kyutai, CC0"),
    Voice(id="charles", name="Charles", gender="male", native="en", credit=_VCTK),
    Voice(id="eponine", name="Éponine", gender="female", native="en", credit=_VCTK),
    Voice(id="fantine", name="Fantine", gender="female", native="en", credit=_VCTK),
    Voice(id="javert", name="Javert", gender="male", native="en", credit=_DONATION),
    Voice(id="caro_davy", name="Caro", gender="female", native="en", credit=_LIBRIVOX),
    Voice(id="paul", name="Paul", gender="male", native="en", credit=_VCTK),
    Voice(id="alba", name="Alba", gender="female", native="en", credit="Alba MacKenna, CC BY 4.0"),
    Voice(id="anna", name="Anna", gender="female", native="en", credit=_VCTK),
    Voice(id="bill_boerst", name="Bill", gender="male", native="en", credit=_LIBRIVOX),
    Voice(id="stuart_bell", name="Stuart", gender="male", native="en", credit=_LIBRIVOX),
    Voice(id="lola", name="Lola", gender="female", native="es", credit=_COMMON_VOICE),
    Voice(id="giovanni", name="Giovanni", gender="male", native="it", credit=_COMMON_VOICE),
    Voice(id="daan", name="Daan", gender="male", native="nl", credit="CML-TTS, CC BY 4.0"),
)

# Taille et empreinte : modèle de langue, découpage des mots, puis une entrée par voix.
_FILES: dict[str, dict[str, tuple[int, str]]] = {
    "fr": {
        "model": (672_178_676, "f1d2ac7f063b54b08f8fef5a6c10cd38bc10c3768adaab8c56ab7f7d411ac6e4"),
        "tokenizer": (246_403, "6211acffe9cb95172f71f0051f18e26ea305b2b32ea00b331ee976551c70887f"),
        "estelle": (30_285_152, "67e6a77965ff80c91755f29319521069ee3f41e70753afd1a64d7a35b54f48af"),
        "charles": (24_780_120, "38bbe043051d15f78d7a11f583d5186b68229abeb8ea767ac212d8faf1e1f010"),
        "eponine": (27_729_248, "38d4eaadfb582b84b9cd2cba54341dccb63a926db4427cc9e93aca413c26b33a"),
        "fantine": (25_763_160, "3214baeae7a957c05063a04957bb23fee45c1761ca967451f0453d4d7cfd31ab"),
        "javert": (24_583_512, "6c30f034e620ded18587db9d7cf0c6e7d1b5c61b4088d1a207c3d8565052d698"),
        "caro_davy": (20_258_136, "13998862582950dcac2f211d08a1f5798b65367569caa2b5e5b9d869e223e4f1"),
        "paul": (27_336_032, "efe89bf38ecf9f3b4a6fe3b44a1c1eb89e31c4fc0e33d75b6b2ecd61f0df40c8"),
    },
    "en": {
        "model": (219_029_196, "4c56cbd171c63e8a26ea61f5d48b8a0cd8f3c51f4652c0ab9a19bfcced8c931d"),
        "tokenizer": (245_020, "f498428e1eafee50492f7be13dc9bfafcfc12e508cd0eb1b01c92ecd5d8c6687"),
        "alba": (6_244_152, "5850f417028fb2bf6de31e5e395e56ee7a21ac0e52ef31aebd4a6a2847d72e9c"),
        "anna": (7_620_408, "626a19a37e3cbf5cac1e6893748c3f0dd2081b26b1ce787ae0deb42cb1ddb7f6"),
        "charles": (6_195_000, "007c66f069aa3a564139974e5d4e1e1902ae95d91e76963bee64f4309a75cf8f"),
        "eponine": (6_932_280, "ea923ff050147966af1c7ebd0978fd16f099ead813dfcd1fd2f927d709307f50"),
        "fantine": (6_440_760, "2c3cde0d2324a9bf4d77dc28f9bfb9fe78e8e1f8c29a412f035fb4855b09fda3"),
        "paul": (6_833_976, "940ebd4c051aec0a9f7802f5ba36f3265be68029f5ae01c4b1322d50cfb4e03d"),
        "javert": (6_145_848, "2bfe465c053195e9650cbdee889de3c941971ced3f2c69f71ad3e91cde202948"),
        "caro_davy": (5_064_504, "90309a130521328aa79f33b5ccc6008ba26163f621967455c0ed5c7b9e2854fd"),
        "bill_boerst": (6_539_064, "a4510681c5ca6ac978b9fee83fc8a0d6569f7627b380caab0c5d23c53e4c0607"),
        "stuart_bell": (5_064_504, "5f1131db588c711127179a65f9eaaeb23b1ff0f5d460352e066c447858abdeb8"),
    },
    "es": {
        "model": (219_029_196, "c4988ff376692f2ab1e85b17350755b08f16e49c0b5f0de8b271efa9abd71de7"),
        "tokenizer": (246_610, "9ade09bbdc64ab2b59952b90773fa0890b780ece4fd5aef0d36a00c6ad5f0531"),
        "lola": (5_457_720, "967b8f08639345ff5ad1a912a5542fe421518c3f80b87d52078c6726348ab1e7"),
        "charles": (6_195_000, "e3571dae96c2a1fdac148a1c474ae48f4b1fcd696dabbaa753d64514c294ef3c"),
        "eponine": (6_932_280, "be444e3b6fb51e70d8cb8df09c8e3905e3f3c1006fb139532f2b67d1bbc5774c"),
        "javert": (6_145_848, "0022eeb8632f0124df59701fcf76e394f1f50c83a5926044264639a46869fb2f"),
        "estelle": (7_571_256, "ea11513a9654bc2fdd460328eb54ae4de389eb192744e9e5ca06fd3d2c4832cf"),
    },
    "it": {
        "model": (219_029_196, "16365c43eaabee9b222cd414d6a48f0976b4800a21fe5d55253f645eff7eeb1f"),
        "tokenizer": (246_586, "4bc1c0d4d54f9480183e94c94cfabf74fd89b0912537d4ef607d1982c4a381ec"),
        "giovanni": (4_130_608, "5cede7852c7076f611750e4a8d3c95d19c6386852abc55940b3279f775fc5f9b"),
        "charles": (6_195_000, "44d15fcbd75a80db6b73da991f57f5b0e581fabaa24d5d09b552866dacb2204a"),
        "eponine": (6_932_280, "c199f2a04f4c101ebe573b7c978c47cdf2c8c626a5539cb73fda6c5a8b385a8f"),
        "javert": (6_145_848, "9e2bfcc88a8c7b3b364b955376cecf1ddffdfd3c9974aa318bcd817343c9b521"),
        "estelle": (7_571_256, "1c687bac16e3e1d0911c633c528728a6544a17ec6125697b61d7a517a7533f85"),
    },
    "de": {
        "model": (219_029_196, "9fe42605604832349e3f495177bde56b77ae8fee73b2ed4b63236092ccde7621"),
        "tokenizer": (245_966, "2d77849811e3d1b6ae80e5b11b203f57e1847901104d8a0573b34f46f8dddb53"),
        "charles": (6_195_000, "81199ad1a12f63dc2d47df1da3c55ca010cfe9e222ddffbeea056c372450af0b"),
        "eponine": (6_932_280, "73cddc2c86df453d4a0d8be05814a9e9d8c050be03cf2ce8bd9df0624c4c8a57"),
        "javert": (6_145_848, "c6ed2465f41a015d78c4dee4be1d4a517e25db3cb43e944e27f984e70006822f"),
        "estelle": (7_571_256, "ea90dd538585661872343983fdf5ccff64e0013d749675d7dff81fcfe4dbe747"),
    },
    "pt": {
        "model": (219_029_196, "28e20f32515ba8bd0eaec69671f11f8921414fcdc375aa072fa09f46cc1057c5"),
        "tokenizer": (247_014, "b33e269f7f042a763080d71ba087d74d2f6759674b238a723c028e436b1a25ab"),
        "charles": (6_195_000, "26654297467c0a3541a37c8e64be9cbad7a78d86bc8f8b51e58874e7eecfd800"),
        "eponine": (6_932_280, "bf074c83a0741555e28abd3a6ad7fb195a90bdeae1d18b4f414ac43077cf46bc"),
        "javert": (6_145_848, "1c8cb25be8928811ab7632a0a915f88ef52d05447352ac5d9fee679b62715224"),
        "estelle": (7_571_256, "3272dfb763dab2f834357b583c603654ac6752a916fb47253c7a186591525e63"),
    },
    "nl": {
        "model": (219_029_196, "59b5c3249ab05e8b5fcb0a296e9b0cb0c0a20da5e1fd28c04bb90b2175612aeb"),
        "tokenizer": (245_206, "e6f610b98c427641b4ab0e1024dca7843e3d6b620871a14b204932e42c5a1736"),
        "daan": (3_884_848, "be6b053e504c8345a9832c1e3676f539304a2921c416b7140ec5ebb5f95016c4"),
        "charles": (6_195_000, "d7dfd18871ba1606420ac794b4eabb9d9f8ac6eebe79c4e3445810a4aa7e4248"),
        "eponine": (6_932_280, "c676647359421a79929ab7dce87ecfb5a475d1b153aacbe5fd8e7c2b1b7e6375"),
        "javert": (6_145_848, "2bd02cf08f303a2cb42b59eb61c9ef59106b67cec00d317123a329b1c0100f96"),
        "estelle": (7_571_256, "c2f8d01e4b710d45b5c9da236d72540e1890c59ff09f0ac8907af6a43b2c28b3"),
    },
}


def model_folder(language: str) -> str:
    return f"voices/{ENGINE_NAMES[language]}"


def _pocket_file(language: str, name: str) -> ModelFile:
    role: FileRole
    if name == "model":
        role, path = "voice_model", "model.safetensors"
    elif name == "tokenizer":
        role, path = "tokenizer", "tokenizer.json"
    else:
        role, path = "voice", f"embeddings/{name}.safetensors"
    size, sha256 = _FILES[language][name]
    folder = model_folder(language)
    return ModelFile(
        role=role,
        repo=POCKET_REPO,
        revision=POCKET_REVISION,
        path=f"languages/{ENGINE_NAMES[language]}/{path}",
        folder=f"{folder}/embeddings" if role == "voice" else folder,
        size_bytes=size,
        sha256=sha256,
    )


def voice_model_id(language: str) -> str:
    return f"pocket-tts-{language}"


def voices_for(language: str) -> list[Voice]:
    """Voix proposées dans une langue, dans l'ordre du catalogue de cette langue."""
    by_id = {voice.id: voice for voice in VOICES}
    return [by_id[name] for name in _FILES[language] if name in by_id]


SOUND_MODEL = AudioModelSpec(
    id="stable-audio-3-small-sfx",
    kind="sound",
    name="Stable Audio 3 Small SFX",
    publisher="Stability AI",
    license="Stability AI Community License + Gemma (encodeur de texte)",
    license_status="conditional",
    source_url="https://huggingface.co/stabilityai/stable-audio-3-small-sfx",
    license_url="https://stability.ai/community-license-agreement",
    min_vram_gb=3,
    notes={
        "fr": "Bruitages et ambiances. Gratuit, usage commercial compris, tant que vos revenus restent sous 1 million de dollars par an.",
        "en": "Sound effects and ambiences. Free, commercial use included, as long as your revenue stays under 1 million dollars a year.",
    },
    files=[
        ModelFile(
            role="checkpoint",
            repo="Comfy-Org/stable-audio-3",
            revision="75aad8836271cb5a5123fb58304fae5d3bb4b0f9",
            path="checkpoints/stable_audio_3_small_sfx.safetensors",
            folder="checkpoints",
            size_bytes=2_270_384_940,
            sha256="ed9cf1b6172f1a8c2921a9560c21109ff3239524563ced9dce6dcdef41e2f515",
        ),
        ModelFile(
            role="text_encoder",
            repo="Comfy-Org/stable-audio-3",
            revision="75aad8836271cb5a5123fb58304fae5d3bb4b0f9",
            path="text_encoders/t5gemma_b_b_ul2.safetensors",
            folder="text_encoders",
            size_bytes=1_187_264_003,
            sha256="1e1eba25be8872edb0d3c6335c6658fd6388e7b14b60da6e454e404cfcd8150e",
        ),
    ],
)


def _voice_model(language: str) -> AudioModelSpec:
    return AudioModelSpec(
        id=voice_model_id(language),
        kind="voice",
        language=language,
        tested=language in TESTED_LANGUAGES,
        name=f"Pocket TTS ({language.upper()})",
        publisher="Kyutai",
        license="CC BY 4.0",
        license_status="permissive",
        source_url="https://huggingface.co/kyutai/pocket-tts",
        license_url=CC_BY_4,
        notes={
            "fr": "Fonctionne sur le processeur, sans carte graphique. Voix prêtes à l'emploi, usage commercial autorisé en citant Kyutai.",
            "en": "Runs on the processor, no graphics card needed. Ready-made voices, commercial use allowed if Kyutai is credited.",
        },
        files=[_pocket_file(language, name) for name in _FILES[language]],
    )


AUDIO_CATALOG: tuple[AudioModelSpec, ...] = (*(_voice_model(language) for language in ENGINE_NAMES), SOUND_MODEL)


def get_audio_model(model_id: str) -> AudioModelSpec | None:
    return next((model for model in AUDIO_CATALOG if model.id == model_id), None)


# --- Bruitages proposés ------------------------------------------------------------------------------------

Group = Literal["nature", "place", "action"]


def _preset(preset_id: str, group: Group, prompt: str, seconds: float) -> SoundPreset:
    return SoundPreset(id=preset_id, group=group, prompt=prompt, duration_s=seconds)


# Le modèle ne comprend que l'anglais : chaque modèle de description est donc en anglais, son nom est traduit par l'interface.
SOUND_PRESETS: tuple[SoundPreset, ...] = (
    _preset("rain", "nature", "Steady rain falling on leaves in a forest, distant soft thunder, calm ambience", 12),
    _preset("wind", "nature", "Strong wind blowing across an open plain, whistling gusts", 12),
    _preset("waves", "nature", "Ocean waves gently breaking on a sandy beach, seagulls in the distance", 12),
    _preset("birds", "nature", "Birds singing in a quiet garden at dawn, light breeze in the trees", 12),
    _preset("savanna_night", "nature", "Crickets chirping loudly in the grass at night, distant hyena call, field recording", 12),
    _preset("thunder", "nature", "A single loud thunder clap with a long rumbling tail", 8),
    _preset("campfire", "place", "Campfire crackling at night, wood popping, close recording", 12),
    _preset("city", "place", "Busy city street, car traffic, distant horns, people walking", 12),
    _preset("market", "place", "Crowded outdoor market, people chatting, footsteps, lively ambience", 12),
    _preset("spaceship", "place", "Spaceship interior, deep engine hum, soft electronic beeps", 12),
    _preset("footsteps", "action", "Footsteps of one person walking on gravel, close recording", 6),
    _preset("door", "action", "Old wooden door creaking open slowly, then closing", 5),
    _preset("applause", "action", "Large audience applauding and cheering in a theater", 7),
    _preset("whoosh", "action", "Fast cinematic whoosh transition", 2),
    _preset("magic", "action", "Magical sparkling chime, shimmering fairy dust sound effect", 4),
    _preset("robot", "action", "Small friendly robot moving, servo motors whirring and soft beeps", 5),
)
