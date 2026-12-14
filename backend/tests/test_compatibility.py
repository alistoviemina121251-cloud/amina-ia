from __future__ import annotations

from app.models.catalog import MODEL_CATALOG, get_model
from app.services.compatibility import RUNTIME_OVERHEAD_GB, evaluate_catalog

from .conftest import make_report


def _status_by_id(response) -> dict[str, str]:
    return {item.model.id: item.status for item in response.items}


def test_catalog_ids_are_unique_and_coherent() -> None:
    ids = [model.id for model in MODEL_CATALOG]
    assert len(ids) == len(set(ids))
    for model in MODEL_CATALOG:
        assert model.min_vram_gb <= model.recommended_vram_gb
        assert model.min_ram_gb <= model.recommended_ram_gb
        assert model.tasks, model.id
        assert {"fr", "en"} <= model.notes.keys(), model.id


def test_dev_machine_compatibility(dev_machine) -> None:
    response = evaluate_catalog(MODEL_CATALOG, dev_machine)
    statuses = _status_by_id(response)
    assert statuses == {
        "animatediff-sd15": "limited",
        "wan2.1-t2v-1.3b": "limited",
        "ltx-video-2b": "incompatible",
        "wan2.2-ti2v-5b": "incompatible",
        "wan2.2-a14b": "incompatible",
    }
    recommended = [item.model.id for item in response.items if item.recommended]
    assert recommended == ["wan2.1-t2v-1.3b"]


def test_disk_only_shortage_is_reported_separately() -> None:
    hardware = make_report(vram_gb=24, ram_gb=64, disk_free_gb=8)
    item = next(i for i in evaluate_catalog(MODEL_CATALOG, hardware).items if i.model.id == "wan2.1-t2v-1.3b")
    assert item.status == "disk_space_needed"
    assert item.disk_required_gb == get_model("wan2.1-t2v-1.3b").disk_gb + RUNTIME_OVERHEAD_GB
    assert [reason.code for reason in item.reasons] == ["DISK_TOO_LOW"]


def test_disk_shortage_does_not_change_recommendation() -> None:
    # Même machine que le diagnostic, mais avec 10 Go libres : Wan 1.3B (15 Go requis) reste recommandé.
    hardware = make_report(vram_gb=4.0, ram_gb=11.7, disk_free_gb=10)
    response = evaluate_catalog(MODEL_CATALOG, hardware)
    assert _status_by_id(response)["wan2.1-t2v-1.3b"] == "disk_space_needed"
    assert [item.model.id for item in response.items if item.recommended] == ["wan2.1-t2v-1.3b"]


def test_no_cuda_gpu_blocks_everything() -> None:
    hardware = make_report(vram_gb=None, ram_gb=32, disk_free_gb=200, nvidia=False)
    response = evaluate_catalog(MODEL_CATALOG, hardware)
    assert set(_status_by_id(response).values()) == {"incompatible"}
    assert not any(item.recommended for item in response.items)


def test_studio_machine_recommends_best_model() -> None:
    hardware = make_report(vram_gb=24, ram_gb=64, disk_free_gb=500)
    response = evaluate_catalog(MODEL_CATALOG, hardware)
    assert response.profile == "STUDIO"
    assert _status_by_id(response)["wan2.2-a14b"] == "compatible"
    assert [item.model.id for item in response.items if item.recommended] == ["wan2.2-a14b"]


def test_unverified_license_is_never_recommended() -> None:
    # 6 Go : LTX-Video 2B tourne (limité) mais sa licence n'est pas vérifiée -> Wan 1.3B recommandé.
    hardware = make_report(vram_gb=6, ram_gb=16, disk_free_gb=200)
    response = evaluate_catalog(MODEL_CATALOG, hardware)
    ltx = next(i for i in response.items if i.model.id == "ltx-video-2b")
    assert ltx.status == "limited"
    assert "LICENSE_TO_VERIFY" in [reason.code for reason in ltx.reasons]
    assert [item.model.id for item in response.items if item.recommended] == ["wan2.1-t2v-1.3b"]
