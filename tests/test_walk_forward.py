"""Tests VAL-001: walk-forward sin fuga, CRPS/skill, bootstrap y JSON honesto."""

from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from mal_data_climate.evaluation.hindcast import (
    HindcastConfig,
    block_bootstrap_skill_ci,
    crps_ensemble,
    crps_gaussian,
    crps_skill,
    make_synthetic_dataset,
    pit_histogram_fractions,
    run_demo,
    run_hindcast,
)
from mal_data_climate.evaluation.walk_forward import (
    MonthClimatology,
    climatology_forecast,
    generate_origins,
    persistence_forecast,
    temporal_masks,
)


def _monthly_series(n_months: int = 96, *, base: float = 100.0) -> tuple[pd.DatetimeIndex, np.ndarray]:
    dates = pd.date_range("2000-01-01", periods=n_months, freq="MS")
    months = np.array([int(m) for m in dates.month], dtype=np.float64)
    values = base + 30.0 * np.sin(2.0 * np.pi * (months - 5.0) / 12.0) + np.arange(n_months, dtype=np.float64) * 0.1
    return dates, values.astype(np.float64)


# ---------------------------------------------------------------------------
# 1. Walk-forward estricto y anti-fuga
# ---------------------------------------------------------------------------


class TestNoLeakage:
    def test_generate_origins_respects_bounds(self):
        origins = list(generate_origins(300, min_train=120, max_horizon=24, step=3))
        assert origins[0] == 120
        assert all(120 <= o <= 300 - 24 for o in origins)
        assert all(origins[i + 1] - origins[i] == 3 for i in range(len(origins) - 1))
        # El entrenamiento de cada origen es estrictamente anterior al origen.
        assert all(o >= 120 for o in origins)

    def test_temporal_masks_are_disjoint_and_ordered(self):
        dates, _ = _monthly_series(24)
        train_mask, eval_mask = temporal_masks(dates, dates[10])
        assert int(train_mask.sum()) == 10
        assert int(eval_mask.sum()) == 14
        assert not bool(np.any(train_mask & eval_mask))
        assert dates[train_mask][-1] < dates[10] <= dates[eval_mask][0]

    def test_climatology_uses_only_train(self):
        dates, values = _monthly_series(48)
        origin = 24
        clim_train = MonthClimatology.fit(dates[:origin], values[:origin])
        perturbed = values.copy()
        perturbed[origin:] = 9999.0  # futuro disparado: no debe cambiar la climatología de train
        clim_perturbed = MonthClimatology.fit(dates[:origin], perturbed[:origin])
        assert clim_train.means == clim_perturbed.means
        assert clim_train.stds == clim_perturbed.stds
        # Y la media de enero es la media de los eneros de train, no del futuro.
        jan_train = values[:origin][[int(m) == 1 for m in dates[:origin].month]]
        assert clim_train.mean_for_month(1) == pytest.approx(float(np.mean(jan_train)))

    def test_perturbing_future_does_not_change_forecast_at_origin(self):
        """Anti-fuga: perturbar >= origin no cambia mu/sigma emitidos en ese origin."""
        dates, values = _monthly_series(120)
        cfg = HindcastConfig(horizons=(1, 3), min_train_months=36, origin_step_months=6, n_boot=10, boot_seed=7)
        enso = np.sin(np.arange(len(dates)) * 0.3)
        result_a = run_hindcast(dates, {"biome": values}, enso, cfg)

        origin_idx = 48  # origen alcanzable: 36, 42, 48, ...
        origin_date = dates[origin_idx]
        perturbed = values.copy()
        perturbed[origin_idx:] = perturbed[origin_idx:] * 100.0 + 5000.0
        enso_perturbed = enso.copy()
        enso_perturbed[origin_idx:] = -99.0
        result_b = run_hindcast(dates, {"biome": perturbed}, enso_perturbed, cfg)

        def case_at(result, horizon: int):
            matches = [c for c in result.cases if c.origin_date == origin_date and c.horizon == horizon]
            assert len(matches) == 1
            return matches[0]

        for horizon in (1, 3):
            case_a = case_at(result_a, horizon)
            case_b = case_at(result_b, horizon)
            assert case_b.mu_model == pytest.approx(case_a.mu_model)
            assert case_b.sigma_model == pytest.approx(case_a.sigma_model)
            assert case_b.mu_clim == pytest.approx(case_a.mu_clim)
            assert case_b.sigma_clim == pytest.approx(case_a.sigma_clim)
            # La observación sí cambia (es el futuro perturbado): el CRPS difiere,
            # lo que confirma que la comparación anterior no es trivial.
            assert case_b.obs != pytest.approx(case_a.obs)


class TestBenchmarks:
    def test_persistence_repeats_last_observed(self):
        train = np.array([10.0, 20.0, 42.0])
        assert persistence_forecast(train, 3).tolist() == [42.0, 42.0, 42.0]

    def test_climatology_benchmark_matches_month_means(self):
        dates, values = _monthly_series(24)
        clim = MonthClimatology.fit(dates[:12], values[:12])
        forecast = climatology_forecast(clim, dates[12:15])
        assert forecast.tolist() == [clim.mean_for_month(int(m)) for m in dates[12:15].month]


# ---------------------------------------------------------------------------
# 2. CRPS, skill, PIT y bootstrap
# ---------------------------------------------------------------------------


class TestCRPS:
    def test_perfect_gaussian_forecast_beats_climatology(self):
        obs = 100.0
        perfect = crps_gaussian(obs, mu=100.0, sigma=1.0)
        climatology = crps_gaussian(obs, mu=70.0, sigma=30.0)
        assert perfect < climatology
        assert crps_skill(perfect, climatology) > 0.9

    def test_perfect_ensemble_has_zero_crps(self):
        assert crps_ensemble([100.0, 100.0, 100.0], obs=100.0) == pytest.approx(0.0)
        # Un ensemble disperso alrededor de la observación tiene peor CRPS.
        assert crps_ensemble([50.0, 150.0], obs=100.0) > 0.0

    def test_gaussian_crps_at_mu_is_sigma_scaled(self):
        # z=0: CRPS = sigma * (2*phi(0) - 1/sqrt(pi)) ~ 0.2337 * sigma.
        assert crps_gaussian(50.0, mu=50.0, sigma=10.0) == pytest.approx(2.337, abs=0.01)

    def test_skill_sign_on_known_synthetic_case(self):
        """En la fixture sintética (ENSO conocido), el skill a h=1 debe ser > 0."""
        dataset = make_synthetic_dataset(seed=42)
        cfg = HindcastConfig(n_boot=20, boot_seed=99)
        result = run_hindcast(dataset.dates, dataset.precip_by_biome, dataset.enso, cfg)
        h1 = [e for e in result.by_biome_horizon if e.horizon == 1]
        assert len(h1) == 3
        assert all(e.skill > 0 for e in h1)
        savanna_h1 = next(e for e in h1 if e.biome == "savanna")
        assert savanna_h1.skill > 0.05

    def test_pit_histogram_sums_to_one(self):
        pits = [0.05, 0.15, 0.5, 0.95, 0.5]
        fractions = pit_histogram_fractions(pits, n_bins=10)
        assert sum(fractions) == pytest.approx(1.0)
        assert fractions[5] == pytest.approx(0.4)


class TestBlockBootstrap:
    def test_deterministic_with_seed(self):
        model = [1.0, 2.0, 1.5, 3.0, 2.5, 1.0, 2.0, 4.0]
        clim = [3.0, 3.0, 3.0, 3.0, 3.0, 3.0, 3.0, 3.0]
        years = [2020, 2020, 2021, 2021, 2022, 2022, 2023, 2023]
        ci_a = block_bootstrap_skill_ci(model, clim, years, seed=123, n_boot=100)
        ci_b = block_bootstrap_skill_ci(model, clim, years, seed=123, n_boot=100)
        assert ci_a == ci_b
        assert ci_a[0] <= ci_a[1]

    def test_skill_entry_ci_is_deterministic(self):
        dataset = make_synthetic_dataset(seed=42)
        cfg = HindcastConfig(n_boot=50, boot_seed=555, min_train_months=120, origin_step_months=12)
        result_a = run_hindcast(dataset.dates, dataset.precip_by_biome, dataset.enso, cfg)
        result_b = run_hindcast(dataset.dates, dataset.precip_by_biome, dataset.enso, cfg)
        assert result_a.by_biome_horizon == result_b.by_biome_horizon


# ---------------------------------------------------------------------------
# 3. Fixture sintética y JSON honesto
# ---------------------------------------------------------------------------


class TestSyntheticFixture:
    def test_fixture_is_deterministic_and_positive(self):
        ds_a = make_synthetic_dataset(seed=42)
        ds_b = make_synthetic_dataset(seed=42)
        assert len(ds_a.dates) == 300
        for biome in ds_a.biome_names:
            assert np.allclose(ds_a.precip_by_biome[biome], ds_b.precip_by_biome[biome])
            assert bool(np.all(ds_a.precip_by_biome[biome] > 0))
        assert np.allclose(ds_a.enso, ds_b.enso)


class TestDemoJson:
    def test_demo_json_labels_synthetic_source(self, tmp_path: Path):
        out = tmp_path / "baseline_metrics_real.json"
        payload = run_demo(out)
        assert payload["source"] == "synthetic_fixture"
        assert out.exists()
        on_disk = json.loads(out.read_text(encoding="utf-8"))
        assert on_disk["source"] == "synthetic_fixture"
        assert on_disk["source"] != "real"
        assert on_disk["n_fechas"] == 300
        assert len(on_disk["fixture_sha256"]) == 64
        assert len(on_disk["config_sha256"]) == 64
        int(on_disk["fixture_sha256"], 16)  # es hexadecimal válido
        assert on_disk["train_eval"]["n_origins"] > 0
        assert on_disk["train_eval"]["rule"].startswith("train = fechas < origin")
        assert on_disk["horizons_months"] == [1, 3, 6, 12, 24]
        assert {e["horizon"] for e in on_disk["by_biome_horizon"]} == {1, 3, 6, 12, 24}
