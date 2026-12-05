"""Tests para GLOBAL-004: bucle de exploracion por punto."""

from pathlib import Path
from unittest.mock import patch

import numpy as np
import pytest

from mal_data_climate.ml.exploration import (
    Budget,
    Depression,
    EvaluationResult,
    ExplorationLoop,
    ExplorationPoint,
    ExplorationState,
    ExpansionProposal,
)


@pytest.fixture
def sample_point():
    return ExplorationPoint(lat=8.5, lon=-3.0, radius_km=50.0)


@pytest.fixture
def sample_state(sample_point):
    return ExplorationState(seed_point=sample_point, radius_km=50.0)


def test_exploration_point_serialization(sample_point):
    """ExplorationPoint serializa y deserializa."""
    d = sample_point.to_dict()
    restored = ExplorationPoint.from_dict(d)
    assert restored.lat == 8.5
    assert restored.lon == -3.0
    assert restored.radius_km == 50.0
    assert restored.visited is False


def test_depression_serialization():
    """Depression serializa."""
    dep = Depression(id="dep_1", lat=8.6, lon=-3.1, area_km2=5.0, depth_m=2.5)
    d = dep.to_dict()
    assert d["id"] == "dep_1"
    assert d["area_km2"] == 5.0


def test_evaluation_above_gate(sample_point):
    """Evaluacion por encima del gate (CRPS < 1.0)."""
    ev = EvaluationResult(point=sample_point, crps=0.5, brier=0.2)
    assert ev.is_above_gate is True

    ev2 = EvaluationResult(point=sample_point, crps=1.2, brier=0.3)
    assert ev2.is_above_gate is False


def test_budget_tracking():
    """Budget rastrea bytes y tiempo."""
    b = Budget(max_bytes=1000, max_seconds=60.0)
    assert b.remaining_bytes == 1000
    assert b.record_bytes(500) is True
    assert b.remaining_bytes == 500
    assert b.record_bytes(600) is False  # no cabe
    assert b.used_bytes == 500


def test_exploration_step_single(sample_state):
    """Una iteracion descarga ventana y produce depresiones."""
    loop = ExplorationLoop(sample_state)
    result = loop.explore_step()

    assert result is not None
    assert result.point.visited is True
    assert len(sample_state.visited_points) == 1
    assert len(sample_state.depressions) >= 1  # mas de una por lectura


def test_exploration_step_budget_constraint(sample_state):
    """El bucle respeta el presupuesto de bytes."""
    # Presupuesto muy pequeno
    sample_state.budget.max_bytes = 100  # casi nada
    loop = ExplorationLoop(sample_state)
    result = loop.explore_step()

    # Deberia retornar None porque no cabe en presupuesto
    assert result is None
    assert sample_state.budget.used_bytes == 0


def test_exploration_step_expansion_proposals(sample_state):
    """Los pasos generan propuestas de expansion en 3 modos (acumuladas)."""
    loop = ExplorationLoop(sample_state)
    loop.explore_step()  # paso 1: abm + uncertainty
    loop.explore_step()  # paso 2: neighbors + abm + uncertainty

    modes = [ep.mode for ep in sample_state.expansion_proposals]
    assert "neighbors" in modes
    assert "abm" in modes
    assert "uncertainty" in modes


def test_exploration_skill_history(sample_state):
    """El bucle registra skill_history."""
    loop = ExplorationLoop(sample_state)
    loop.explore_step()
    assert len(sample_state.skill_history) == 1
    assert "crps" in sample_state.skill_history[0]
    assert "brier" in sample_state.skill_history[0]


def test_exploration_stop_on_skill_degradation(sample_state):
    """El bucle se detiene cuando el skill deja de mejorar."""
    loop = ExplorationLoop(sample_state)

    # Forzar skill decreciente
    loop.state.skill_history = [
        {"crps": 0.3, "brier": 0.1},
        {"crps": 0.5, "brier": 0.2},
        {"crps": 0.7, "brier": 0.3},
    ]

    assert loop.is_done() is True


def test_exploration_run_max_steps(sample_state):
    """Run ejecuta hasta max_steps."""
    loop = ExplorationLoop(sample_state)
    results = loop.run(max_steps=5)
    assert len(results) <= 5
    assert len(loop.state.visited_points) <= 5


def test_exploration_summary():
    """El resumen reporta estadisticas."""
    point = ExplorationPoint(lat=8.5, lon=-3.0, radius_km=50.0)
    state = ExplorationState(seed_point=point)
    state.visited_points.append(point)
    state.evaluations.append(EvaluationResult(point=point, crps=0.5, brier=0.2, n_samples=100))
    state.expansion_proposals.append(ExpansionProposal(point=point, mode="neighbors"))

    loop = ExplorationLoop(state)
    summary = loop.summary()

    assert summary["total_points"] == 1
    assert summary["avg_crps"] == pytest.approx(0.5, abs=0.01)
    assert summary["n_above_gate"] == 1
    assert summary["n_expansion_proposals"] == 1


def test_exploration_state_persist_resume(sample_state):
    """El estado se persiste y reanuda."""
    loop = ExplorationLoop(sample_state)
    loop.explore_step()

    state_path = Path("/tmp/test_exploration_state.json")
    loop.state.persist(state_path)

    loaded = ExplorationState.resume(state_path)
    assert loaded is not None
    assert loaded.seed_point.lat == 8.5
    assert len(loaded.visited_points) == 1


def test_main_demo(capsys):
    """main --demo ejecuta."""
    import mal_data_climate.ml.exploration as mps

    rc = mps.main(["--demo"])
    assert rc == 0
