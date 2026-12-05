"""Tests para CLIMATE-011: escenarios what-if."""

from pathlib import Path

import numpy as np
import pytest

from mal_data_climate.ml.scenarios import (
    ENSODoubledScenario,
    ScenarioHook,
    ScenarioManager,
    ScenarioResult,
    WarmingScenario,
)


def test_warming_scenario_applies():
    """WarmingScenario aplica temp_offset."""
    hook = WarmingScenario(name="+0.5C", description="+0.5C warming", temp_anomaly=0.5)
    params = {"temp_offset": 0.0, "enso_freq_mult": 1.0}
    result = hook.apply(params)
    assert result["temp_offset"] == 0.5


def test_ensodoubled_scenario_applies():
    """ENSODoubledScenario aplica enso_freq_mult."""
    hook = ENSODoubledScenario(name="Nino doble", description="Nino doubled frequency", enso_multiplier=2.0)
    params = {"enso_freq_mult": 1.0}
    result = hook.apply(params)
    assert result["enso_freq_mult"] == 2.0


def test_scenario_manager_add():
    """Manager añade escenarios."""
    mgr = ScenarioManager()
    mgr.add_scenario(WarmingScenario(name="+0.5C", description="+0.5C warming", temp_anomaly=0.5))
    assert len(mgr.scenarios) == 1


def test_scenario_manager_simulate():
    """Manager simula trayectorias."""
    mgr = ScenarioManager(n_simulations=50, n_steps=12)
    hook = WarmingScenario(name="+0.5C", description="+0.5C warming", temp_anomaly=0.5)
    trajectories = mgr.simulate(hook)

    assert trajectories.shape == (50, 12)
    assert np.all(np.isfinite(trajectories))


def test_scenario_manager_run():
    """Manager ejecuta escenario y retorna resultado."""
    mgr = ScenarioManager(n_simulations=50, n_steps=12)
    hook = WarmingScenario(name="+0.5C", description="+0.5C warming", temp_anomaly=0.5)
    result = mgr.run_scenario(hook)

    assert result.scenario_name == "+0.5C"
    assert result.n_simulations == 50
    assert result.n_steps == 12
    assert len(result.mean) == 12


def test_scenario_result_to_dict():
    """ScenarioResult serializa."""
    rng = np.random.default_rng(0)
    traj = rng.normal(0, 1, (10, 5))
    mean = np.mean(traj, axis=0)

    result = ScenarioResult(
        scenario_name="test",
        n_simulations=10,
        n_steps=5,
        trajectories=traj,
        mean=mean,
        p95=np.percentile(traj, 95, axis=0),
        p05=np.percentile(traj, 5, axis=0),
        mean_end=float(mean[-1]),
        end_p95=float(np.percentile(traj, 95, axis=0)[-1]),
    )

    d = result.to_dict()
    assert d["scenario_name"] == "test"
    assert d["mean_end"] == round(result.mean_end, 2)


def test_scenario_manager_compare():
    """Manager compara multiples escenarios."""
    mgr = ScenarioManager(n_simulations=50, n_steps=12)
    mgr.add_scenario(WarmingScenario(name="+0.5C", description="+0.5C warming", temp_anomaly=0.5))
    mgr.add_scenario(ENSODoubledScenario(name="Nino doble", description="Nino doubled", enso_multiplier=2.0))

    results = mgr.compare_scenarios(np.random.default_rng(42))
    assert len(results) == 2
    assert results[0].scenario_name == "+0.5C"
    assert results[1].scenario_name == "Nino doble"


def test_scenario_manager_summary():
    """Manager genera resumen comparativo."""
    mgr = ScenarioManager(n_simulations=50, n_steps=12)
    mgr.add_scenario(WarmingScenario(name="+0.5C", description="+0.5C warming", temp_anomaly=0.5))
    mgr.add_scenario(WarmingScenario(name="+1.0C", description="+1.0C warming", temp_anomaly=1.0))

    results = mgr.compare_scenarios(np.random.default_rng(42))
    summary = mgr.get_summary(results)

    assert "scenarios" in summary
    assert "comparison" in summary
    assert len(summary["scenarios"]) == 2
    assert "+0.5C" in summary["comparison"]


def test_main_demo(capsys):
    """main --demo ejecuta."""
    import mal_data_climate.ml.scenarios as mps

    rc = mps.main(["--demo"])
    assert rc == 0


def test_scenario_result_mean_end_increases_with_warming():
    """Escenario de +1C tiene mean_end > +0.5C."""
    mgr = ScenarioManager(n_simulations=100, n_steps=24)
    mgr.add_scenario(WarmingScenario(name="+0.5C", description="+0.5C warming", temp_anomaly=0.5))
    mgr.add_scenario(WarmingScenario(name="+1.0C", description="+1.0C warming", temp_anomaly=1.0))

    results = mgr.compare_scenarios(np.random.default_rng(42))
    result_05 = results[0]
    result_10 = results[1]

    assert result_10.mean_end > result_05.mean_end
