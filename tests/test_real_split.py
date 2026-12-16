"""Tests VAL-004: split literal 2000-2018 / 2019-2024 sobre la serie real 2000-2024.

Todo offline: el split y la anti-fuga se prueban con series sinteticas; los
tests sobre datos reales (cache CHIRPS, ONI, DEM/GSW) se saltan con motivo si
el fichero no esta en el entorno (CI sin data/).
"""

from __future__ import annotations

from dataclasses import replace

import numpy as np
import pandas as pd
import pytest

from mal_data_climate.evaluation.hindcast import HindcastConfig, HindcastResult
from mal_data_climate.evaluation.real_data import (
    GHANA_BBOX,
    RealPrecipDataset,
    default_cache_dir,
    grid_latitudes,
)
from mal_data_climate.evaluation.real_split import (
    GATE_SKILL,
    N_EVAL_MONTHS,
    N_TRAIN_MONTHS,
    SPLIT_EVAL_START,
    SPLIT_TRAIN_END,
    VAL003_OVERALL_SKILL,
    band_context_from_grids,
    build_literal_payload,
    default_dem_path,
    default_gsw_path,
    default_oni_csv,
    horizon_entries,
    literal_config,
    literal_split,
    load_literal_series,
    overall_entry,
    run_literal_hindcast,
    static_band_context,
)
from mal_data_climate.evaluation.walk_forward import BoolArray, FloatArray, generate_origins

_HAS_REAL_SERIES = default_cache_dir().exists() and default_oni_csv().exists()
_HAS_STATIC = default_dem_path().exists() and default_gsw_path().exists()


def _synthetic_dataset(n_months: int = N_TRAIN_MONTHS + N_EVAL_MONTHS) -> RealPrecipDataset:
    """Serie mensual determinista con estacionalidad, sin datos reales."""
    dates = pd.date_range("2000-01-01", periods=n_months, freq="MS")
    months = np.array([int(m) for m in dates.month], dtype=np.float64)
    base = 100.0 + 20.0 * np.sin(2.0 * np.pi * (months - 5.0) / 12.0)
    precip: dict[str, FloatArray] = {band: base.astype(np.float64) for band in ("coastal", "forest", "savanna")}
    mask: BoolArray = np.zeros(n_months, dtype=bool)
    return RealPrecipDataset(
        dates=dates,
        precip_by_biome=precip,
        imputed_by_biome={band: mask for band in precip},
        missing_months=(),
        file_sha256={},
        bbox=GHANA_BBOX,
        grid_shape=(140, 100),
        latitudes=grid_latitudes(GHANA_BBOX, 140),
    )


def _fast_literal_config() -> HindcastConfig:
    """Split literal (min_train=228) con horizontes de VAL-002/003 y bootstrap corto."""
    return HindcastConfig(min_train_months=N_TRAIN_MONTHS, origin_step_months=12, n_boot=10, boot_seed=7)


@pytest.fixture(scope="module")
def synthetic_run() -> tuple[RealPrecipDataset, HindcastResult, HindcastConfig]:
    dataset = _synthetic_dataset()
    enso = np.zeros(len(dataset.dates), dtype=np.float64)
    config = _fast_literal_config()
    return dataset, run_literal_hindcast(dataset, enso, config), config


class TestLiteralSplit:
    def test_228_train_72_eval(self):
        dates = pd.date_range("2000-01-01", "2024-12-01", freq="MS")
        split = literal_split(dates)
        assert split.n_train == 228
        assert split.n_eval == 72
        assert dates[split.train_mask][-1] == pd.Timestamp(SPLIT_TRAIN_END)
        assert dates[split.eval_mask][0] == pd.Timestamp(SPLIT_EVAL_START)
        assert not bool(np.any(split.train_mask & split.eval_mask))

    def test_rejects_unsorted_dates(self):
        dates = pd.DatetimeIndex([pd.Timestamp("2000-02-01"), pd.Timestamp("2000-01-01")])
        with pytest.raises(ValueError, match="crecientes"):
            literal_split(dates)

    def test_origins_start_at_eval_boundary(self):
        origins = list(generate_origins(N_TRAIN_MONTHS + N_EVAL_MONTHS, min_train=N_TRAIN_MONTHS, max_horizon=24, step=3))
        dates = pd.date_range("2000-01-01", periods=N_TRAIN_MONTHS + N_EVAL_MONTHS, freq="MS")
        assert origins[0] == N_TRAIN_MONTHS
        assert dates[origins[0]] == pd.Timestamp(SPLIT_EVAL_START)
        assert origins[-1] == N_TRAIN_MONTHS + N_EVAL_MONTHS - 24

    def test_config_keeps_val002_horizons(self):
        config = literal_config()
        assert config.horizons == (1, 3, 6, 12, 24)
        assert config.min_train_months == N_TRAIN_MONTHS
        assert config.origin_step_months == 3


class TestLiteralHindcast:
    def test_all_origins_and_targets_in_eval(self, synthetic_run: tuple[RealPrecipDataset, HindcastResult, HindcastConfig]):
        _dataset, result, _config = synthetic_run
        eval_start = pd.Timestamp(SPLIT_EVAL_START)
        assert result.cases
        assert all(c.origin_date >= eval_start for c in result.cases)
        assert all(c.target_date >= eval_start for c in result.cases)

    def test_rejects_origins_inside_train(self):
        dataset = _synthetic_dataset()
        enso = np.zeros(len(dataset.dates), dtype=np.float64)
        with pytest.raises(ValueError, match="split literal"):
            run_literal_hindcast(dataset, enso, HindcastConfig(min_train_months=120, n_boot=5))

    def test_perturbing_future_does_not_change_origin_forecast(self, synthetic_run: tuple[RealPrecipDataset, HindcastResult, HindcastConfig]):
        dataset, base, config = synthetic_run
        cut = N_TRAIN_MONTHS  # primer origen del split literal
        perturbed_precip = {band: values.copy() for band, values in dataset.precip_by_biome.items()}
        for values in perturbed_precip.values():
            values[cut:] += 500.0
        perturbed_enso = np.full(len(dataset.dates), 3.0, dtype=np.float64)
        perturbed_dataset = replace(dataset, precip_by_biome=perturbed_precip)
        perturbed = run_literal_hindcast(perturbed_dataset, perturbed_enso, config)
        origin = dataset.dates[cut]
        base_cases = [c for c in base.cases if c.origin_date == origin]
        perturbed_cases = [c for c in perturbed.cases if c.origin_date == origin]
        assert len(base_cases) == len(perturbed_cases) == 15
        for before, after in zip(base_cases, perturbed_cases, strict=True):
            assert before.mu_model == pytest.approx(after.mu_model)
            assert before.sigma_model == pytest.approx(after.sigma_model)
            assert before.mu_clim == pytest.approx(after.mu_clim)
            assert before.sigma_clim == pytest.approx(after.sigma_clim)

    def test_overall_entry_arithmetic(self, synthetic_run: tuple[RealPrecipDataset, HindcastResult, HindcastConfig]):
        _dataset, result, config = synthetic_run
        overall = overall_entry(result, config)
        assert overall["n"] == len(result.cases)
        expected = 1.0 - float(overall["crps_model"]) / float(overall["crps_clim"])
        assert float(overall["skill"]) == pytest.approx(expected)
        assert float(overall["ci_low"]) <= float(overall["ci_high"])

    def test_horizon_entries_cover_all_horizons(self, synthetic_run: tuple[RealPrecipDataset, HindcastResult, HindcastConfig]):
        _dataset, result, _config = synthetic_run
        entries = horizon_entries(result)
        assert [entry["horizon"] for entry in entries] == [1, 3, 6, 12, 24]
        assert sum(int(entry["n"]) for entry in entries) == len(result.cases)

    def test_payload_structure(self, synthetic_run: tuple[RealPrecipDataset, HindcastResult, HindcastConfig]):
        dataset, result, config = synthetic_run
        payload = build_literal_payload(dataset, result, config=config)
        assert payload["source"] == "real"
        split = payload["split"]
        assert isinstance(split, dict)
        assert split["train"]["n_months"] == N_TRAIN_MONTHS  # type: ignore[index]
        assert split["eval"]["n_months"] == N_EVAL_MONTHS  # type: ignore[index]
        entries = payload["by_biome_horizon"]
        assert isinstance(entries, list)
        assert len(entries) == 15
        comparison = payload["val003_comparison"]
        assert isinstance(comparison, dict)
        assert comparison["overall_skill_val003"] == VAL003_OVERALL_SKILL
        assert comparison["gate_skill"] == GATE_SKILL
        pit = payload["calibration_pit_histogram_10bins"]
        assert isinstance(pit, dict)
        counts = pit["counts"]
        assert isinstance(counts, list)
        overall = payload["overall"]
        assert isinstance(overall, dict)
        assert sum(counts) == overall["n"]


class TestBandContext:
    def test_band_means_from_small_grids(self):
        # Filas de norte a sur: savanna (10, 9), forest (7, 6), coastal (5, 4).
        lat = np.array([10.0, 9.0, 7.0, 6.0, 5.0, 4.0], dtype=np.float64)
        elevation = np.array([[100.0], [300.0], [50.0], [150.0], [0.0], [np.nan]], dtype=np.float64)
        water = np.array([[10.0], [20.0], [5.0], [15.0], [0.0], [np.nan]], dtype=np.float64)
        context = band_context_from_grids(elevation, water, lat)
        assert context["savanna"]["elevation_mean_m"] == pytest.approx(200.0)
        assert context["forest"]["elevation_mean_m"] == pytest.approx(100.0)
        assert context["coastal"]["elevation_mean_m"] == pytest.approx(0.0)
        assert context["coastal"]["water_occurrence_mean_pct"] == pytest.approx(0.0)
        assert context["savanna"]["water_occurrence_max_pct"] == pytest.approx(20.0)

    def test_shape_mismatch_raises(self):
        lat = np.array([10.0], dtype=np.float64)
        with pytest.raises(ValueError, match="shapes distintas"):
            band_context_from_grids(np.zeros((1, 2)), np.zeros((1, 3)), lat)


@pytest.fixture(scope="module")
def real_series() -> tuple[RealPrecipDataset, FloatArray]:
    if not _HAS_REAL_SERIES:
        pytest.skip("cache CHIRPS u ONI no presentes en este entorno (data/ fuera de git)")
    return load_literal_series()


class TestRealData:
    def test_series_2000_2024_sin_huecos(self, real_series: tuple[RealPrecipDataset, FloatArray]):
        dataset, enso = real_series
        assert len(dataset.dates) == N_TRAIN_MONTHS + N_EVAL_MONTHS
        assert dataset.dates[0] == pd.Timestamp("2000-01-01")
        assert dataset.dates[-1] == pd.Timestamp("2024-12-01")
        # DATA-011 completo la cache CHIRPS 1981-2024: sin huecos en 2000-2024.
        assert dataset.missing_months == ()
        assert all(int(mask.sum()) == 0 for mask in dataset.imputed_by_biome.values())
        assert bool(np.all(np.isfinite(enso)))

    def test_real_payload_gate(self, real_series: tuple[RealPrecipDataset, FloatArray]):
        dataset, enso = real_series
        config = literal_config()
        result = run_literal_hindcast(dataset, enso, config)
        payload = build_literal_payload(dataset, result, config=config)
        overall = payload["overall"]
        assert isinstance(overall, dict)
        assert overall["n"] == 255
        # El resultado real se reporta tal cual: negativo y por debajo del gate.
        assert float(overall["skill"]) < GATE_SKILL
        entries = payload["by_biome_horizon"]
        assert isinstance(entries, list)
        assert len(entries) == 15
        comparison = payload["val003_comparison"]
        assert isinstance(comparison, dict)
        assert comparison["gate_decision"] == "climatologia"
        assert comparison["gate_conclusion_changed"] is False
        pit = payload["calibration_pit_histogram_10bins"]
        assert isinstance(pit, dict)
        counts = pit["counts"]
        assert isinstance(counts, list)
        assert sum(counts) == overall["n"]

    @pytest.mark.skipif(not _HAS_STATIC, reason="DEM/GSW no presentes en este entorno (data/ fuera de git)")
    def test_static_band_context_real(self):
        context = static_band_context()
        assert set(context) == {"coastal", "forest", "savanna"}
        for entry in context.values():
            assert int(entry["n_cells"]) > 0
            assert float(entry["elevation_mean_m"]) >= 0.0
            assert 0.0 <= float(entry["water_occurrence_mean_pct"]) <= float(entry["water_occurrence_max_pct"]) <= 100.0
