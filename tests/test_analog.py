"""Tests de trayectorias MC por anos-analog (CLIMATE-001).

Todo es sintetico y offline. Los tres primeros tests atacan los criterios de
aceptacion: el muestreo usa anos completos, conserva la correlacion espacial y
no subestima el P10-P90 del agregado regional.
"""

from __future__ import annotations

import numpy as np
import pytest

from mal_data_climate.data.analog import (
    ENSO_EL_NINO,
    compute_quantiles,
    enso_phase,
    get_ensemble_stats,
    regional_quantiles,
    sample_analog_ensemble,
    select_analog_years,
)


# ─────────────────────────────────────────────────────────────────────────────
#  Criterio 1: el muestreo usa anos completos, no celdas independientes
# ─────────────────────────────────────────────────────────────────────────────
def test_cada_miembro_es_un_ano_completo_del_historico():
    years = list(range(2000, 2008))
    n_years, n_months, n_lat, n_lon = len(years), 12, 4, 5
    rng = np.random.default_rng(3)
    pattern = np.arange(n_months * n_lat * n_lon, dtype=float).reshape(n_months, n_lat, n_lon) * 0.001
    fields = rng.normal(size=(n_years, n_months, n_lat, n_lon))
    fields = fields + pattern[None, :, :, :] + 10.0 * np.arange(n_years)[:, None, None, None]
    ensos = {year: [0.1] * 12 for year in years}
    ensos[years[0]] = [1.2] * 12  # el objetivo es un ano de El Nino

    ensemble = sample_analog_ensemble(
        4,
        fields,
        years=years,
        ensos=ensos,
        target_year=years[0],
        n_analog_years=n_years,
        seed=0,
    )

    assert ensemble.shape == (4, n_months, n_lat, n_lon)
    matched_years = []
    for member in ensemble:
        distance = np.abs(fields - member).max(axis=(1, 2, 3))
        index = int(np.argmin(distance))
        assert distance[index] == 0.0, "el miembro no es un ano real del historico"
        matched_years.append(years[index])

    # Sin reemplazo cuando hay menos miembros que anos-analog: no se repiten.
    assert len(set(matched_years)) == len(matched_years)
    assert set(matched_years).issubset(set(select_analog_years(n_years, target_year=years[0], years=years, ensos=ensos)))

    # Un muestreo independiente por celda no reproduce ningun ano completo.
    flat = fields.reshape(n_years, -1)
    cell_index = rng.integers(0, n_years, size=(4, flat.shape[1]))
    independent = flat[cell_index, np.arange(flat.shape[1])].reshape(4, n_months, n_lat, n_lon)
    for member in independent:
        distance = np.abs(fields - member).max(axis=(1, 2, 3))
        assert distance.min() > 0.0


def test_select_analog_years_agrupa_por_fase_enso():
    years = list(range(2000, 2010))
    ensos = {year: 0.0 for year in years}
    ensos[2002] = 1.5
    ensos[2005] = 1.2
    ensos[2007] = 0.9
    ensos[2008] = -1.3

    analogs = select_analog_years(3, target_year=2002, years=years, ensos=ensos)

    assert analogs[0] == 2002
    assert set(analogs) == {2002, 2005, 2007}
    assert enso_phase(ensos[analogs[0]]) == ENSO_EL_NINO


# ─────────────────────────────────────────────────────────────────────────────
#  Criterio 2: se conserva la correlacion espacial entre celdas vecinas
# ─────────────────────────────────────────────────────────────────────────────
def _mean_neighbour_correlation(ensemble: np.ndarray, rows: int, cols: int) -> float:
    """Correlacion media entre celdas contiguas, a lo largo de los miembros."""
    grid = ensemble.reshape(len(ensemble), rows, cols)
    pairs = [
        (grid[:, :, :-1], grid[:, :, 1:]),
        (grid[:, :-1, :], grid[:, 1:, :]),
    ]
    correlations = []
    for left, right in pairs:
        left = left.reshape(len(left), -1)
        right = right.reshape(len(right), -1)
        left = left - left.mean(axis=0)
        right = right - right.mean(axis=0)
        denominator = np.sqrt((left**2).sum(axis=0) * (right**2).sum(axis=0))
        correlations.append((left * right).sum(axis=0) / denominator)
    return float(np.concatenate(correlations).mean())


def test_las_trayectorias_preservan_la_correlacion_espacial():
    n_years, rows, cols = 40, 20, 20
    years = list(range(1981, 1981 + n_years))
    rng = np.random.default_rng(11)
    # Un factor comun por ano (la senal ENSO) mas una base espacial suave y
    # ruido pequeno por celda. La correlacion entre vecinos la manda el factor
    # comun, no el ruido.
    year_effect = rng.normal(0.0, 10.0, size=n_years)
    baseline = rng.normal(50.0, 5.0, size=(rows, cols))
    fields = baseline[None, :, :] + year_effect[:, None, None] + rng.normal(0.0, 0.5, size=(n_years, rows, cols))
    flat = fields.reshape(n_years, -1)
    ensos = {year: float(year_effect[index]) for index, year in enumerate(years)}

    analog = sample_analog_ensemble(
        500,
        flat,
        years=years,
        ensos=ensos,
        n_analog_years=n_years,
        seed=1,
    )
    cell_index = rng.integers(0, n_years, size=(500, rows * cols))
    independent = flat[cell_index, np.arange(rows * cols)]

    analog_correlation = _mean_neighbour_correlation(analog, rows, cols)
    independent_correlation = _mean_neighbour_correlation(independent, rows, cols)

    assert analog_correlation > 0.8
    assert abs(independent_correlation) < 0.15


# ─────────────────────────────────────────────────────────────────────────────
#  Criterio 3: el P10-P90 regional no se subestima
# ─────────────────────────────────────────────────────────────────────────────
def test_el_p10_p90_regional_no_es_menor_que_el_individual():
    n_years, rows, cols = 44, 140, 100
    years = list(range(1981, 1981 + n_years))
    rng = np.random.default_rng(7)
    baseline = rng.normal(100.0, 20.0, size=(rows, cols))
    year_effect = rng.normal(0.0, 15.0, size=n_years)  # anomalia comun (ENSO)
    noise = rng.normal(0.0, 2.0, size=(n_years, rows, cols))
    fields = baseline[None, :, :] + year_effect[:, None, None] + noise
    flat = fields.reshape(n_years, -1)
    mask = np.ones((rows, cols), dtype=bool)

    analog = sample_analog_ensemble(
        500,
        flat,
        years=years,
        n_analog_years=n_years,
        seed=2,
    )
    cell_index = rng.integers(0, n_years, size=(500, rows * cols))
    independent = flat[cell_index, np.arange(rows * cols)]

    analog_regional = regional_quantiles(analog, mask)
    independent_regional = regional_quantiles(independent, mask)
    analog_width = float(analog_regional[2] - analog_regional[0])
    independent_width = float(independent_regional[2] - independent_regional[0])

    # La varianza comun no se cancela: el intervalo por anos es mucho mas
    # ancho que el de celdas independientes, que se hunde al promediar.
    assert analog_width >= independent_width
    assert analog_width > 10.0 * independent_width
    assert independent_width < 1.0


# ─────────────────────────────────────────────────────────────────────────────
#  Cuantiles, agregado regional y resumen
# ─────────────────────────────────────────────────────────────────────────────
def test_cuantiles_por_celda_y_resumen_regional():
    ensemble = np.arange(3 * 2 * 2 * 3, dtype=float).reshape(3, 2, 2, 3)
    mask = np.array([[True, True, False], [False, True, True]])

    quantiles = compute_quantiles(ensemble, (10, 50, 90))
    assert quantiles.shape == (3, 2, 2, 3)

    regional = regional_quantiles(ensemble, mask)
    assert regional.shape == (3, 2)

    stats = get_ensemble_stats(ensemble, region_mask=mask)
    assert stats["p10"].shape == (2, 2, 3)
    assert set(stats["regional"]) == {"p10", "p50", "p90", "std"}
    assert stats["regional"]["p10"].shape == (2,)


def test_shapes_invalidos_fallan_con_mensaje_claro():
    with pytest.raises(ValueError):
        sample_analog_ensemble(10, np.zeros(5))
    with pytest.raises(ValueError):
        sample_analog_ensemble(10, np.zeros((2, 3)), years=[2000])
    with pytest.raises(ValueError):
        regional_quantiles(np.zeros((2, 3)), np.ones(4, dtype=bool))
