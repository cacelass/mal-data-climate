"""Tests para GLOBAL-012: piloto de presupuesto de disco (3 zonas de Ghana)."""

import json
from pathlib import Path

import pytest

from mal_data_climate.ml import pilot as pilot_module
from mal_data_climate.ml.pilot import (
    GB,
    PilotConfig,
    PurgeResult,
    ZonePilotResult,
    evaluate_verdict,
    measure_disk_bytes,
    purge_raw_cache,
    run_pilot,
)

REPO_ROOT = Path(__file__).resolve().parent.parent
COMMITTED_RESULT = REPO_ROOT / "docs" / "references" / "11-piloto-resultado.json"


def _fake_zone_result(estimated_bytes: int, derived_bytes: int, budget_bytes: int) -> ZonePilotResult:
    return ZonePilotResult(
        zone_id="fake",
        name="Fake",
        estimated_bytes=estimated_bytes,
        wall_seconds=0.0,
        nodes_visited=1,
        steps_executed=1,
        windows_per_step=1,
        points_above_gate=0,
        n_depressions=0,
        max_steps_configured=1,
        purge=PurgeResult(
            raw_bytes_before_purge=0,
            raw_bytes_after_purge=0,
            freed_bytes=0,
            cache_removed=True,
            derived_bytes_after_purge=derived_bytes,
            budget_bytes=budget_bytes,
        ),
    )


# --- Criterio 1: zonas tipadas con criterio y presupuesto como config ---


def test_three_zones_with_explicit_criteria():
    """3 zonas sur/transición/norte con bioma, lluvia y transmisión declarados."""
    assert len(pilot_module.ZONES) == 3
    assert [z.zone_id for z in pilot_module.ZONES] == ["south_humid", "central_transition", "north_dry"]
    for zone in pilot_module.ZONES:
        assert 4.0 <= zone.seed_lat <= 11.0  # dentro de Ghana
        assert -4.0 <= zone.seed_lon <= 2.0
        assert zone.radius_km > 0
        assert zone.biome and zone.rainfall_regime and zone.transmission and zone.justification
    assert len({z.biome for z in pilot_module.ZONES}) == 3
    assert "transic" in pilot_module.ZONES[1].biome


def test_disk_budget_config_per_zone_and_total():
    """Presupuesto <= 6 GB/zona y <= 20 GB total como config; 3x6=18 <= 20."""
    config = PilotConfig()
    assert config.per_zone_disk_bytes == 6 * GB
    assert config.total_disk_bytes == 20 * GB
    assert 3 * config.per_zone_disk_bytes <= config.total_disk_bytes
    d = config.to_dict()
    assert d["per_zone_disk_gb"] == 6.0
    assert d["total_disk_gb"] == 20.0


def test_config_rejects_non_positive_budgets():
    with pytest.raises(ValueError):
        PilotConfig(per_zone_disk_bytes=0)


# --- Criterio 2: bucle completo por zona con presupuesto acotado ---


def test_run_pilot_reports_per_zone_accounting(tmp_path):
    """Por zona: GB estimados (Budget), horas, nodos, peticiones y puntos sobre gate."""
    result = run_pilot(PilotConfig(), tmp_path, max_steps_per_zone=3, is_demo=True)
    assert len(result.zone_results) == 3
    config = PilotConfig()
    for zone_result in result.zone_results:
        assert zone_result.steps_executed >= 1
        assert zone_result.steps_executed <= 3
        assert zone_result.nodes_visited == zone_result.steps_executed
        assert zone_result.requests == zone_result.steps_executed * config.windows_per_step
        assert zone_result.estimated_bytes > 0
        assert zone_result.estimated_bytes <= config.per_zone_disk_bytes
        assert zone_result.estimated_gb == pytest.approx(zone_result.estimated_bytes / GB)
        assert zone_result.wall_seconds >= 0.0
        assert zone_result.wall_hours == pytest.approx(zone_result.wall_seconds / 3600.0)
        assert 0 <= zone_result.points_above_gate <= zone_result.nodes_visited
    assert result.total_estimated_bytes == sum(z.estimated_bytes for z in result.zone_results)
    assert result.total_requests == sum(z.requests for z in result.zone_results)


def test_run_pilot_is_deterministic(tmp_path):
    """Misma configuración -> mismos bytes/nodos/gate (el tiempo de pared no cuenta)."""
    first = run_pilot(PilotConfig(), tmp_path / "a", max_steps_per_zone=4, is_demo=True)
    second = run_pilot(PilotConfig(), tmp_path / "b", max_steps_per_zone=4, is_demo=True)
    for a, b in zip(first.zone_results, second.zone_results, strict=True):
        assert a.estimated_bytes == b.estimated_bytes
        assert a.nodes_visited == b.nodes_visited
        assert a.points_above_gate == b.points_above_gate
        assert a.steps_executed == b.steps_executed


# --- Criterio 3: purga de cache cruda y verificación `du` del derivado ---


def test_purge_raw_cache_removes_cache_and_measures_derived(tmp_path):
    """Función separada: purga cache_dir y mide el derivado real en disco."""
    cache_dir = tmp_path / "cache" / "raw"
    cache_dir.mkdir(parents=True)
    (cache_dir / "a.bin").write_bytes(b"x" * 10_000)
    (cache_dir / "b.bin").write_bytes(b"y" * 5_000)
    derived_dir = tmp_path / "derived"
    derived_dir.mkdir()
    (derived_dir / "state.json").write_text("{}")

    before = measure_disk_bytes(cache_dir)
    assert before > 0

    purge = purge_raw_cache(tmp_path / "cache", derived_dir, budget_bytes=6 * GB)
    assert not (tmp_path / "cache").exists()
    assert purge.cache_removed is True
    assert purge.raw_bytes_before_purge == before
    assert purge.raw_bytes_after_purge == 0
    assert purge.freed_bytes == before
    assert 0 < purge.derived_bytes_after_purge < 6 * GB
    assert purge.derived_under_budget is True


def test_purge_raw_cache_detects_over_budget_derived(tmp_path):
    """Si el derivado supera el presupuesto, la verificación lo dice."""
    cache_dir = tmp_path / "cache"
    cache_dir.mkdir()
    (cache_dir / "raw.bin").write_bytes(b"x" * 100)
    derived_dir = tmp_path / "derived"
    derived_dir.mkdir()
    (derived_dir / "state.json").write_text("{}" * 100)

    purge = purge_raw_cache(cache_dir, derived_dir, budget_bytes=1)
    assert purge.derived_bytes_after_purge > 1
    assert purge.derived_under_budget is False


def test_measure_disk_bytes_missing_path_is_zero(tmp_path):
    assert measure_disk_bytes(tmp_path / "nope") == 0


def test_run_pilot_purges_raw_cache_and_keeps_derived_under_budget(tmp_path):
    """Integración: tras el piloto no queda cache cruda y el derivado cabe por zona."""
    work = tmp_path / "work"
    result = run_pilot(PilotConfig(), work, max_steps_per_zone=3, is_demo=True)
    for zone in pilot_module.ZONES:
        assert not (work / zone.zone_id / "cache").exists()
        assert (work / zone.zone_id / "derived" / "state.json").exists()
    for zone_result in result.zone_results:
        assert zone_result.purge.cache_removed is True
        assert zone_result.purge.raw_bytes_before_purge > 0
        assert zone_result.purge.freed_bytes > 0
        assert zone_result.purge.derived_bytes_after_purge < 6 * GB
        assert zone_result.purge.derived_under_budget is True


# --- Criterio 4: veredicto go/no-go con supuestos ---


def test_verdict_go_when_estimates_fit(tmp_path):
    result = run_pilot(PilotConfig(), tmp_path, max_steps_per_zone=3, is_demo=True)
    assert result.verdict.status == "go"
    assert result.verdict.fits_in_total_budget is True
    assert result.total_estimated_gb <= 20.0


def test_verdict_no_go_when_zone_over_budget():
    config = PilotConfig()
    over = (_fake_zone_result(estimated_bytes=7 * GB, derived_bytes=10, budget_bytes=config.per_zone_disk_bytes),)
    verdict = evaluate_verdict(over, config)
    assert verdict.status == "no-go"
    assert verdict.fits_per_zone_budget is False


def test_verdict_no_go_when_total_over_budget():
    config = PilotConfig(per_zone_disk_bytes=100 * GB)
    zones = tuple(_fake_zone_result(estimated_bytes=10 * GB, derived_bytes=10, budget_bytes=100 * GB) for _ in range(3))
    verdict = evaluate_verdict(zones, config)
    assert verdict.fits_per_zone_budget is True
    assert verdict.fits_total_budget is False
    assert verdict.status == "no-go"


def test_result_dict_labels_simulated_downloads(tmp_path):
    """El resultado se etiqueta como simulado (sin red) y trae supuestos/limitaciones."""
    result = run_pilot(PilotConfig(), tmp_path, max_steps_per_zone=2, is_demo=True)
    payload = result.to_dict()
    assert payload["data_nature"] == pilot_module.DATA_NATURE
    assert payload["is_demo"] is True
    assert payload["mode"] == "demo"
    assert len(payload["assumptions"]) >= 3
    assert len(payload["limitations"]) >= 1
    assert payload["verdict"]["status"] == "go"


# --- Criterio 5: main --demo escribe el JSON de resultado ---


def test_main_demo_writes_result_json(tmp_path, capsys):
    output = tmp_path / "11-piloto-resultado.json"
    rc = pilot_module.main(["--demo", "--output", str(output)])
    assert rc == 0
    payload = json.loads(output.read_text())
    assert payload["feature"] == "GLOBAL-012"
    assert payload["is_demo"] is True
    assert payload["mode"] == "demo"
    assert len(payload["zone_results"]) == 3
    assert payload["config"]["per_zone_disk_gb"] == 6.0
    assert payload["config"]["total_disk_gb"] == 20.0
    assert payload["verdict"]["status"] in {"go", "no-go"}
    out = capsys.readouterr().out
    assert "GLOBAL-012" in out


def test_main_full_mode_is_not_demo(tmp_path):
    output = tmp_path / "full.json"
    rc = pilot_module.main(["--output", str(output)])
    assert rc == 0
    payload = json.loads(output.read_text())
    assert payload["is_demo"] is False
    assert payload["mode"] == "full"
    assert payload["config"]["max_steps_per_zone"] >= payload["config"]["demo_steps_per_zone"]


def test_committed_demo_result_json_exists_and_is_go():
    """El JSON commiteado es el de la demo ejecutada (<= pasos demo) y trae veredicto."""
    payload = json.loads(COMMITTED_RESULT.read_text())
    assert payload["feature"] == "GLOBAL-012"
    assert payload["is_demo"] is True
    assert payload["verdict"]["status"] == "go"
    assert payload["totals"]["estimated_gb"] <= payload["config"]["total_disk_gb"]
    assert payload["data_nature"] == "simulated_no_network"
    for zone_result in payload["zone_results"]:
        assert zone_result["steps_executed"] <= payload["config"]["demo_steps_per_zone"]
        assert zone_result["purge"]["derived_under_budget"] is True
        assert zone_result["purge"]["cache_removed"] is True
