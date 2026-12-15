"""Tests VAL-001 ronda 2: loader real CHIRPS (cache .npy) + ONI CPC.

Todo offline: agregacion/gaps/ONI se prueban con arrays y texto sinteticos
pequenos. El test sobre la cache real se salta con motivo si la cache no
esta en el entorno (p. ej. CI sin data/).
"""

from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from mal_data_climate.evaluation.hindcast import HindcastConfig
from mal_data_climate.evaluation.real_data import (
    LAT_BANDS,
    RealPrecipDataset,
    align_enso,
    biome_monthly_means,
    build_real_payload,
    default_cache_dir,
    fill_gaps_past_only,
    filter_imputed_cases,
    grid_latitudes,
    load_real_precip,
    parse_cpc_oni_text,
)
from mal_data_climate.evaluation.walk_forward import BoolArray, FloatArray

GHANA_BBOX: tuple[float, float, float, float] = (-3.5, 4.5, 1.5, 11.5)


class TestGridAndBands:
    def test_grid_latitudes_descending_centres(self):
        lat = grid_latitudes(GHANA_BBOX, 140)
        assert len(lat) == 140
        assert lat[0] == pytest.approx(11.475)
        assert lat[-1] == pytest.approx(4.525)
        assert bool(np.all(np.diff(lat) < 0))

    def test_band_bounds_are_explicit_latitudes(self):
        assert LAT_BANDS == (
            ("coastal", -90.0, 6.0),
            ("forest", 6.0, 8.5),
            ("savanna", 8.5, 90.0),
        )

    def test_biome_monthly_means_small_array(self):
        # Filas de norte a sur: savanna (10, 9), forest (7, 6), coastal (5, 4).
        lat = np.array([10.0, 9.0, 7.0, 6.0, 5.0, 4.0], dtype=np.float64)
        grid = np.array(
            [
                [10.0, 20.0],
                [30.0, np.nan],
                [40.0, 40.0],
                [50.0, 70.0],
                [80.0, 80.0],
                [np.nan, np.nan],
            ],
            dtype=np.float64,
        )
        means = biome_monthly_means(grid, lat)
        assert means["savanna"] == pytest.approx(20.0)  # (10+20+30)/3, NaN ignorado
        assert means["forest"] == pytest.approx(50.0)  # (40+40+50+70)/4
        assert means["coastal"] == pytest.approx(80.0)  # fila del mar en NaN ignorada

    def test_biome_monthly_means_all_nan_band_is_nan(self):
        lat = np.array([10.0, 5.0], dtype=np.float64)
        grid = np.array([[np.nan], [3.0]], dtype=np.float64)
        means = biome_monthly_means(grid, lat)
        assert np.isnan(means["savanna"])
        assert means["coastal"] == pytest.approx(3.0)


class TestGapFillingPastOnly:
    def test_locf_uses_only_past_values(self):
        values = np.array([1.0, np.nan, 3.0, np.nan, np.nan], dtype=np.float64)
        filled, mask = fill_gaps_past_only(values)
        # El hueco de indice 1 se rellena con el pasado (1.0), no con el
        # futuro (3.0): interpolacion solo dentro del pasado.
        assert filled.tolist() == [1.0, 1.0, 3.0, 3.0, 3.0]
        assert mask.tolist() == [False, True, False, True, True]

    def test_leading_nan_cannot_be_filled_from_past(self):
        with pytest.raises(ValueError, match="sin pasado"):
            fill_gaps_past_only(np.array([np.nan, 1.0], dtype=np.float64))


class TestCpcOniParsing:
    _TEXT = (
        " SEAS  YR   TOTAL   ANOM\n"
        "  DJF 2000  25.01  -1.32\n"
        "  JFM 2000  25.36  -1.20\n"
        "  FMA 2000  25.88  -1.12\n"
        "  MAM 2000  26.24  -1.08\n"
        "  AMJ 2000  26.50  -0.90\n"
        "  MJJ 2000  26.70  -0.84\n"
        "  JJA 2000  26.30  -0.90\n"
        "  JAS 2000  25.97  -0.94\n"
        "  ASO 2000  25.75  -1.00\n"
        "  SON 2000  25.55  -1.13\n"
        "  OND 2000  25.40  -1.20\n"
        "  NDJ 2000  25.20  -1.40\n"
        "  DJF 2001 -999.99 -999.99\n"
    )

    def test_triad_assigned_to_centre_month(self):
        frame = parse_cpc_oni_text(self._TEXT)
        assert len(frame) == 12
        jan = frame[(frame["year"] == 2000) & (frame["month"] == 1)]
        dec = frame[(frame["year"] == 2000) & (frame["month"] == 12)]
        assert float(jan["oni"].iloc[0]) == pytest.approx(-1.32)  # DJF -> enero
        assert float(dec["oni"].iloc[0]) == pytest.approx(-1.40)  # NDJ -> diciembre
        # El centinela -999.99 no entra como dato.
        assert not bool((frame["year"] == 2001).any())

    def test_align_enso_missing_month_raises(self):
        frame = parse_cpc_oni_text(self._TEXT)
        dates = pd.date_range("2000-01-01", "2000-03-01", freq="MS")
        aligned = align_enso(frame, dates)
        assert aligned.tolist() == pytest.approx([-1.32, -1.20, -1.12])
        with pytest.raises(ValueError, match="sin ONI"):
            align_enso(frame, pd.date_range("2001-01-01", periods=1, freq="MS"))


def _write_cache(tmp_path: Path, months: list[tuple[int, int]]) -> Path:
    cache = tmp_path / ".cache"
    cache.mkdir(parents=True)
    (cache / "bbox.json").write_text(json.dumps({"bbox": list(GHANA_BBOX)}) + "\n", encoding="utf-8")
    # 6 filas con el bbox de Ghana: lat ~ [10.92, 9.75, 8.58, 7.42, 6.25, 5.08]
    # -> savanna 3 filas, forest 2, coastal 1. Valor constante por mes.
    for i, (year, month) in enumerate(months):
        grid = np.full((6, 2), 10.0 * (i + 1), dtype=np.float32)
        np.save(cache / f"chirps_monthly_{year:04d}_{month:02d}.npy", grid)
    return cache


class TestLoadRealPrecip:
    def test_loads_cache_and_fills_missing_month_from_past(self, tmp_path: Path):
        cache = _write_cache(tmp_path, [(2000, 1), (2000, 2), (2000, 4)])
        dataset = load_real_precip(cache, start="2000-01-01", end="2000-04-01")
        assert list(dataset.dates.strftime("%Y-%m-%d")) == ["2000-01-01", "2000-02-01", "2000-03-01", "2000-04-01"]
        assert dataset.missing_months == ("2000-03",)
        # Marzo (hueco) se rellena con febrero (20.0), nunca con abril (30.0).
        assert dataset.precip_by_biome["savanna"].tolist() == pytest.approx([10.0, 20.0, 20.0, 30.0])
        assert dataset.imputed_by_biome["savanna"].tolist() == [False, False, True, False]
        assert set(dataset.file_sha256) == {"chirps_monthly_2000_01.npy", "chirps_monthly_2000_02.npy", "chirps_monthly_2000_04.npy"}
        assert all(len(v) == 64 for v in dataset.file_sha256.values())
        assert dataset.grid_shape == (6, 2)

    def test_missing_cache_dir_raises(self, tmp_path: Path):
        with pytest.raises(FileNotFoundError):
            load_real_precip(tmp_path / "nope", start="2000-01-01", end="2000-02-01")

    @pytest.mark.skipif(not default_cache_dir().exists(), reason="cache CHIRPS real no presente en este entorno (data/ fuera de git)")
    def test_real_cache_2000_2018(self):
        dataset = load_real_precip(default_cache_dir(), start="2000-01-01", end="2018-03-01")
        assert len(dataset.dates) == 219
        for biome in ("coastal", "forest", "savanna"):
            values = dataset.precip_by_biome[biome]
            assert bool(np.all(np.isfinite(values)))
            assert bool(np.all(values >= 0))
        # DATA-011 (2026-12-15) completo la cache CHIRPS 1981-2024: los huecos 2014-2018 ya no existen.
        assert dataset.missing_months == ()


def _small_dataset() -> RealPrecipDataset:
    dates = pd.date_range("2000-01-01", periods=36, freq="MS")
    months = np.array([int(m) for m in dates.month], dtype=np.float64)
    base = 100.0 + 20.0 * np.sin(2.0 * np.pi * (months - 5.0) / 12.0)
    precip: dict[str, FloatArray] = {b: base.astype(np.float64) for b in ("coastal", "forest", "savanna")}
    mask: BoolArray = np.zeros(len(dates), dtype=bool)
    return RealPrecipDataset(
        dates=dates,
        precip_by_biome=precip,
        imputed_by_biome={b: mask for b in precip},
        missing_months=(),
        file_sha256={},
        bbox=GHANA_BBOX,
        grid_shape=(140, 100),
        latitudes=grid_latitudes(GHANA_BBOX, 140),
    )


class TestPayloadSource:
    def _config(self) -> HindcastConfig:
        return HindcastConfig(horizons=(1, 3), min_train_months=12, origin_step_months=6, n_boot=10, boot_seed=1)

    def test_real_enso_gives_source_real(self):
        dataset = _small_dataset()
        enso = np.sin(np.arange(len(dataset.dates)) * 0.2).astype(np.float64)
        payload = build_real_payload(dataset, enso, config=self._config(), enso_is_real=True, enso_provenance={"url": "https://example.invalid/oni.ascii.txt"})
        assert payload["source"] == "real"
        assert payload["provenance"]["enso"]["url"] == "https://example.invalid/oni.ascii.txt"

    def test_synthetic_enso_fallback_is_not_labelled_real(self):
        dataset = _small_dataset()
        enso = np.sin(np.arange(len(dataset.dates)) * 0.2).astype(np.float64)
        payload = build_real_payload(dataset, enso, config=self._config(), enso_is_real=False, enso_provenance={})
        assert payload["source"] == "real_partial"


class TestFilterImputed:
    def test_cases_with_imputed_target_or_predictor_are_dropped(self):
        from mal_data_climate.evaluation.hindcast import ForecastCase, run_hindcast

        dates = pd.date_range("2000-01-01", periods=48, freq="MS")
        values = (100.0 + np.arange(48, dtype=np.float64)).astype(np.float64)
        cfg = HindcastConfig(horizons=(1,), min_train_months=12, origin_step_months=1, n_boot=5, boot_seed=3)
        result = run_hindcast(dates, {"savanna": values}, None, cfg)
        mask: BoolArray = np.zeros(len(dates), dtype=bool)
        # Imputa 2001-06 (indice 17): deben caer los casos con ese objetivo
        # y el de origen 2001-07 (su predictor es el mes imputado).
        mask[17] = True
        filtered = filter_imputed_cases(result, dates, {"savanna": mask}, cfg)
        targets = {(c.origin_date, c.target_date) for c in filtered.cases}
        assert (pd.Timestamp("2001-06-01"), pd.Timestamp("2001-06-01")) not in targets
        assert (pd.Timestamp("2001-07-01"), pd.Timestamp("2001-07-01")) not in targets
        assert len(filtered.cases) == len(result.cases) - 2
        assert isinstance(filtered.cases[0], ForecastCase)
