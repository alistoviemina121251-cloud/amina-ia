from __future__ import annotations

import pytest

from app.models.catalog import MODEL_CATALOG, get_model
from app.schemas.studio import GenerationRequest
from app.services.studio import (
    DEFAULT_NEGATIVE_PROMPT,
    ILLUSTRATION_NEGATIVE,
    build_studio_options,
    compose_prompt,
    dimensions_for,
    frames_for,
    max_duration_s,
    preflight,
)

from .conftest import make_report

WAN = "wan2.1-t2v-1.3b"


def _codes(response) -> dict[str, str]:
    return {check.code: check.severity for check in response.checks}


def test_dimensions_respect_model_limits() -> None:
    wan = get_model(WAN)
    assert dimensions_for(wan, "16:9", "480p") == (832, 480)
    assert dimensions_for(wan, "9:16", "480p") == (480, 832)
    assert dimensions_for(wan, "1:1", "480p") == (512, 512)
    assert dimensions_for(wan, "16:9", "720p") is None  # au-delà de 832×480

    wan5b = get_model("wan2.2-ti2v-5b")
    assert dimensions_for(wan5b, "16:9", "720p") == (1280, 704)  # aligné sur un multiple de 32

    animatediff = get_model("animatediff-sd15")
    assert dimensions_for(animatediff, "1:1", "480p") == (512, 512)
    assert dimensions_for(animatediff, "16:9", "480p") is None


@pytest.mark.parametrize(
    ("model_id", "duration", "expected_frames"),
    [
        (WAN, 3.0, 49),  # 16 i/s, règle 4n+1
        (WAN, 5.0, 81),
        (WAN, 0.1, 5),  # minimum du modèle
        ("ltx-video-2b", 2.0, 49),  # 24 i/s, règle 8n+1
        ("animatediff-sd15", 2.0, 16),  # 8 i/s, nombre libre
    ],
)
def test_frames_follow_model_rule(model_id: str, duration: float, expected_frames: int) -> None:
    assert frames_for(get_model(model_id), duration) == expected_frames


def test_every_model_offers_at_least_one_resolution_per_aspect() -> None:
    options = build_studio_options()
    assert len(options.models) == len(MODEL_CATALOG)
    for model in options.models:
        for aspect, sizes in model.resolutions.items():
            assert sizes, f"{model.id} {aspect}"
            for size in sizes:
                spec = get_model(model.id)
                assert size.width % spec.pixel_multiple == 0 and size.height % spec.pixel_multiple == 0


def test_compose_prompt_adds_camera_and_style() -> None:
    request = GenerationRequest(model_id=WAN, prompt="Un homme marche sous la pluie à Tokyo.", camera="tracking", style="cinematic")
    final, negative = compose_prompt(request)
    assert final.startswith("Un homme marche sous la pluie à Tokyo. smooth tracking shot")
    assert final.endswith("dramatic lighting")
    assert negative == f"{get_model(WAN).negative_prompt}, {ILLUSTRATION_NEGATIVE}"


def test_3d_styles_do_not_exclude_illustrated_looks() -> None:
    for request in (
        GenerationRequest(model_id=WAN, prompt="Un robot", universe="animation3d"),
        GenerationRequest(model_id=WAN, prompt="Un robot", style="cartoon3d"),
    ):
        assert compose_prompt(request)[1] == get_model(WAN).negative_prompt
    assert compose_prompt(GenerationRequest(model_id="animatediff-sd15", prompt="Un robot"))[1] == DEFAULT_NEGATIVE_PROMPT


def test_low_quality_settings_are_reported_but_allowed(dev_machine) -> None:
    def codes(**changes: object) -> dict[str, str]:
        request = GenerationRequest(model_id=WAN, prompt="Un chat", **changes)
        result = preflight(request, dev_machine, engine_ready=True, model_installed=True)
        assert result.can_generate
        return {item.code: item.severity for item in result.checks}

    assert codes(resolution="360p", steps=10).items() >= {"RESOLUTION_BELOW_NATIVE": "info", "LOW_STEPS": "warning"}.items()
    assert not {"RESOLUTION_BELOW_NATIVE", "LOW_STEPS"} & codes(resolution="480p").keys()


def test_static_camera_is_not_added_and_custom_negative_kept() -> None:
    request = GenerationRequest(model_id=WAN, prompt="Un chat", negative_prompt="flou")
    final, negative = compose_prompt(request)
    assert final == "Un chat"
    assert negative == "flou"


def test_preflight_valid_request_on_dev_machine(dev_machine) -> None:
    request = GenerationRequest(model_id=WAN, prompt="Un homme marche sous la pluie", duration_s=3, resolution="480p")
    response = preflight(request, dev_machine)
    assert response.valid is True
    assert response.can_generate is False  # moteur pas encore intégré
    assert (response.width, response.height, response.frames, response.fps) == (832, 480, 49, 16)
    assert response.steps == 30 and response.guidance == 6.0
    codes = _codes(response)
    assert codes["MODEL_LIMITED"] == "warning"
    assert codes["ENGINE_NOT_INSTALLED"] == "warning"
    assert codes["DURATION_ADJUSTED"] == "info"  # 49 images à 16 i/s = 3,06 s


def test_preflight_blocks_incoherent_requests(dev_machine) -> None:
    request = GenerationRequest(model_id=WAN, prompt="  ", duration_s=12, resolution="720p", camera="spin", style="nope")
    response = preflight(request, dev_machine)
    assert response.valid is False
    codes = _codes(response)
    for code in ("PROMPT_EMPTY", "RESOLUTION_NOT_SUPPORTED", "DURATION_TOO_LONG", "CAMERA_UNKNOWN", "STYLE_UNKNOWN"):
        assert codes[code] == "critical", code
    too_long = next(check for check in response.checks if check.code == "DURATION_TOO_LONG")
    assert too_long.params["max_s"] == max_duration_s(get_model(WAN))


def test_preflight_flags_incompatible_model_and_unknown_model(dev_machine) -> None:
    incompatible = preflight(GenerationRequest(model_id="wan2.2-a14b", prompt="x"), dev_machine)
    assert _codes(incompatible)["MODEL_INCOMPATIBLE"] == "critical"
    unknown = preflight(GenerationRequest(model_id="inconnu", prompt="x"), dev_machine)
    assert unknown.valid is False and _codes(unknown) == {"MODEL_UNKNOWN": "critical"}


def test_preflight_disk_shortage() -> None:
    hardware = make_report(vram_gb=4.0, ram_gb=11.7, disk_free_gb=8)
    response = preflight(GenerationRequest(model_id=WAN, prompt="x"), hardware)
    assert _codes(response)["MODEL_DISK_SPACE_NEEDED"] == "critical"
