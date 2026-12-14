"""Pocket TTS (Kyutai, licence MIT) : la synthèse vocale, sur le processeur, sans carte graphique ni Internet.

Le programme autonome est installé dans `engine/voice/` depuis AMINA (`app/components`). Il lit le texte sur son entrée
standard, la voix et le modèle sur le disque, et écrit un fichier WAV (24 kHz, mono).
"""

from __future__ import annotations

import json
import os
import re
from collections.abc import Callable
from pathlib import Path

from pydantic import BaseModel, ValidationError

from app.audio.catalog import ENGINE_NAMES, model_folder
from app.core.config import get_settings
from app.engine.errors import EngineError
from app.engine.program import Program, Runner, clean_environment

MARKER_NAME = "amina-voice.json"
SAMPLE_RATE = 24_000
# Le modèle bafouille parfois jusqu'à la limite de durée. Pocket TTS le signale, et AMINA recommence avec un autre tirage.
ATTEMPTS = 3
_RUNAWAY = "without EOS"
_GENERATED = re.compile(r"Generated: (\d+) ms of audio")


class VoiceInstall(BaseModel):
    """Version installée, écrite une fois le démarrage vérifié."""

    pocket_tts: str


def voice_dir() -> Path:
    return get_settings().engine_dir / "voice"


def executable() -> Path:
    return voice_dir() / ("pocket-tts.exe" if os.name == "nt" else "pocket-tts")


def read_install() -> VoiceInstall | None:
    try:
        install = VoiceInstall.model_validate(json.loads((voice_dir() / MARKER_NAME).read_text(encoding="utf-8-sig")))
    except (OSError, ValueError, ValidationError):
        return None
    return install if executable().is_file() else None


def log_path() -> Path:
    return get_settings().data_dir / "logs" / "voice.log"


_QUOTES = dict.fromkeys('"“”„«»', "") | {"’": "'", "‘": "'"}
_PUNCTUATION = dict.fromkeys("()[]", "") | {"–": ","}


def model_config(language: str, folder: Path) -> dict[str, object]:
    """Réglages publiés par Kyutai pour cette langue (pocket_tts/config, version 4.0.1), avec les fichiers locaux."""
    replacements = {"’": "'", "‘": "'"} if language == "en" else {**_QUOTES, **_PUNCTUATION}
    if language == "fr":
        replacements[":"] = ","
    elif language == "de":
        replacements["—"] = ","
    elif language == "es":
        replacements |= {"¡": "", "¿": ""}
    codec = {"d_model": 512, "input_dimension": 512, "output_dimensions": [512], "num_heads": 8, "num_layers": 2}
    config: dict[str, object] = {
        "weights_path": str(folder / "model.safetensors"),
        "replace_characters": replacements,
        "remove_semicolons": language in ("fr", "de"),
        "flow_lm": {
            "dtype": "float32",
            "insert_bos_before_voice": True,
            "flow": {"depth": 6, "dim": 512},
            "transformer": {
                "d_model": 1024,
                "hidden_scale": 4,
                "max_period": 10000,
                "num_heads": 16,
                "num_layers": 24 if language == "fr" else 6,
            },
            "lookup_table": {
                "dim": 1024,
                "n_bins": 4000,
                "tokenizer": "tokenizers",
                "tokenizer_path": str(folder / "tokenizer.json"),
            },
        },
        "mimi": {
            "dtype": "float32",
            "sample_rate": SAMPLE_RATE,
            "inner_dim": 32,
            "outer_dim": 512,
            "channels": 1,
            "frame_rate": 12.5,
            "seanet": {
                "dimension": 512,
                "channels": 1,
                "n_filters": 64,
                "n_residual_layers": 1,
                "ratios": [6, 5, 4],
                "kernel_size": 7,
                "residual_kernel_size": 3,
                "last_kernel_size": 3,
                "dilation_base": 2,
                "pad_mode": "constant",
                "compress": 2,
            },
            "transformer": {**codec, "layer_scale": 0.01, "context": 250, "dim_feedforward": 2048},
            "quantizer": {"dimension": 32, "output_dimension": 512},
        },
    }
    if language == "en":
        config["default_temperature"] = 0.3
    return config


def build_command(config: Path, voice: Path, output: Path) -> list[str]:
    """`--quantize` : deux fois moins de mémoire, deux fois plus rapide, même clarté mesurée (docs/audio-phase6.md)."""
    return [
        str(executable()),
        "generate",
        "--text", "-",
        "--config", str(config),
        "--voice", str(voice),
        "--output-path", str(output),
        "--quantize",
    ]  # fmt: skip


def _environment(seed: int) -> dict[str, str]:
    # Adresse volontairement morte : tous les fichiers sont locaux, Pocket TTS n'a rien à chercher sur Internet.
    return clean_environment(
        POCKET_TTS_SEED=str(seed), KPOCKET_TTS_ERROR_WITHOUT_EOS="1", HF_ENDPOINT="http://127.0.0.1:9", HF_HUB_OFFLINE="1"
    )


class Speaker:
    """Lit des textes dans une langue, l'un après l'autre. `runner` permet l'annulation depuis un autre fil."""

    def __init__(self, language: str, models_dir: Path, work_dir: Path, runner: Runner) -> None:
        if read_install() is None:
            raise EngineError("VOICE_NOT_INSTALLED")
        self._folder = models_dir / model_folder(language)
        self._runner = runner
        self._config = work_dir / f"{ENGINE_NAMES[language]}.yaml"
        # Du JSON est aussi du YAML : les chemins Windows avec accents et espaces passent sans ambiguïté.
        self._config.write_text(json.dumps(model_config(language, self._folder), ensure_ascii=False), encoding="utf-8")

    def speak(self, text: str, voice: str, output: Path, seed: int, on_audio: Callable[[float], None]) -> None:
        """Écrit la lecture de `text` dans `output`. `on_audio` reçoit les secondes de voix déjà produites."""
        voice_file = self._folder / "embeddings" / f"{voice}.safetensors"
        for attempt in range(ATTEMPTS):
            error = self._run(text, voice_file, output, (seed + attempt) % 2**32, on_audio)
            if error is None:
                return
            if _RUNAWAY not in str(error.params.get("detail", "")):
                raise error
        raise EngineError("VOICE_RUNAWAY", text=text[:60])

    def _run(
        self, text: str, voice_file: Path, output: Path, seed: int, on_audio: Callable[[float], None]
    ) -> EngineError | None:
        program = self._runner.start(
            lambda: Program(
                build_command(self._config, voice_file, output),
                failure_code="VOICE_FAILED",
                log=log_path(),
                env=_environment(seed),
            )
        )
        produced = 0.0
        try:
            try:
                program.write(text)
                program.end_input()
            except OSError:
                pass  # le programme s'est arrêté avant de lire : son journal explique pourquoi
            for line in program.lines():
                if match := _GENERATED.search(line):
                    produced += int(match[1]) / 1000
                    on_audio(produced)
            succeeded = program.succeeded()
        finally:
            program.close()
        self._runner.check()
        return None if succeeded else program.failure()
