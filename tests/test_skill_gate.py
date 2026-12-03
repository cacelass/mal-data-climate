"""Tests para CLIMATE-009: gate de skill por bioma con kill switch."""

from pathlib import Path

import numpy as np
import pytest

from mal_data_climate.ml.skill_gate import (
    BiomeGate,
    KillSwitch,
    SkillGateManager,
)


def test_gate_registration():
    """Gate se registra con umbrales."""
    biomes = ["guinean", "sudan", "guinea", "sahel"]
    gate = BiomeGate(biomes=biomes, crps_threshold=0.05)
    gate.register()
    assert gate.registered


def test_gate_evaluate():
    """Gate evalúa CRPS por bioma."""
    rng = np.random.default_rng(0)
    n = 100
    biomes = np.array(["guinean", "sudan", "guinea", "sahel"] * 25)
    observations = rng.normal(50, 20, n)
    predictions = observations.copy()

    gate = BiomeGate(biomes=list(set(biomes)), crps_threshold=10.0)
    gate.register()
    gate.evaluate(predictions, observations, biomes)

    assert len(gate.skill_by_biome) == 4


def test_gate_degraded():
    """Gate detecta biomas degradados."""
    rng = np.random.default_rng(7)
    n = 100
    biomes = np.array(["guinean", "sudan", "guinea", "sahel"] * 25)
    observations = rng.normal(50, 20, n)
    predictions = observations.copy()

    # Sahel tiene predicciones malas
    sah_mask = biomes == "sahel"
    predictions[sah_mask] = rng.normal(100, 40, sah_mask.sum())

    gate = BiomeGate(biomes=["guinean", "sudan", "guinea", "sahel"], crps_threshold=10.0)
    gate.register()
    gate.evaluate(predictions, observations, biomes)

    assert gate.is_degraded()
    assert "sahel" in gate.failed_biomes


def test_gate_fallback():
    """Gate devuelve 'climatología únicamente' cuando degradado."""
    gate = BiomeGate(biomes=["test"], crps_threshold=0.05)
    gate.failed_biomes = ["test"]

    assert gate.get_fallback() == "climatología únicamente"

    # No degradado
    gate.failed_biomes = []
    assert gate.get_fallback() == "modelo completo"


def test_gate_skill_map():
    """Skill map declara skill real por región."""
    gate = BiomeGate(biomes=["a", "b", "c"], crps_threshold=0.05)
    gate.skill_by_biome = {"a": 0.01, "b": 0.06, "c": 0.02}
    gate.failed_biomes = ["b"]

    smap = gate.get_skill_map()
    assert smap["a"] == "aprobado"
    assert smap["b"] == "fallido"
    assert smap["c"] == "aprobado"


def test_kill_switch_activate():
    """Kill switch activa y desactiva correctamente."""
    ks = KillSwitch()
    ks.activate([0, 1, 2])

    assert ks.active
    assert ks.is_zone_degraded(1)
    assert not ks.is_zone_degraded(3)

    ks.deactivate()
    assert not ks.active
    assert not ks.is_zone_degraded(1)


def test_kill_switch_filter():
    """Kill switch filtra zonas válidas."""
    ks = KillSwitch()
    ks.activate([1, 3])

    valid = ks.filter_valid_zones([0, 1, 2, 3, 4])
    assert valid == [0, 2, 4]


def test_kill_switch_serialization():
    """Kill switch serializa y deserializa."""
    ks = KillSwitch()
    ks.activate([1, 2])
    d = ks.to_dict()

    ks2 = KillSwitch.from_dict(d)
    assert ks2.active
    assert ks2.degraded_zones == [1, 2]


def test_skill_gate_manager():
    """Manager configura, evalúa y reporta estado."""
    rng = np.random.default_rng(42)
    n = 120
    biomes = np.array(["guinean", "sudan", "guinea", "sahel"] * 30)
    observations = rng.normal(50, 20, n)
    predictions = observations.copy()

    # Sahel malo
    sah_mask = biomes == "sahel"
    predictions[sah_mask] = rng.normal(100, 40, sah_mask.sum())

    mgr = SkillGateManager(["guinean", "sudan", "guinea", "sahel"], crps_threshold=15.0)
    mgr.setup()
    mgr.evaluate(predictions, observations, biomes)

    status = mgr.get_status()
    assert status["degraded"]
    assert status["fallback"] == "climatología únicamente"
    assert status["kill_switch_active"]


def test_main_demo(capsys):
    """main --demo ejecuta sin error."""
    import mal_data_climate.ml.skill_gate as mpsg

    rc = mpsg.main(["--demo"])
    assert rc == 0
