"""Tests de Atlantic Niño CAN/EAN + barrera primaveral (CLIMATE-014).

Deterministas (semillas fijas) y rápidos: todo sintético etiquetado.
"""

from pathlib import Path

import numpy as np
import pytest

from mal_data_climate.ml.eani_cani import (
    BARRIER_LABEL,
    NON_BARRIER_LABEL,
    OBSERVED_MODEL_NAMES,
    SPRING_BARRIER_MONTHS,
    ATL3_BOX,
    CAN_BOX,
    EAN_BOX,
    SSTBox,
    box_mean_anomaly,
    compute_atlantic_nino_indices,
    eani_cani_from_pcs,
    estimate_atlantic_nino_eofs,
    estimate_barrier_transition_matrices,
    estimate_monthly_transition_matrices,
    evaluate_observed_walk_forward,
    evaluate_synthetic_walk_forward,
    evaluate_walk_forward,
    evaluate_walk_forward_models,
    load_oistt_monthly,
    main,
    make_synthetic_atlantic_fixture,
    seasonal_mean,
    sst_anomalies,
    validate_transition_matrices,
)


def _grid() -> tuple[np.ndarray, np.ndarray]:
    lats = np.array([-4.0, -3.0, -1.0, 0.0, 1.0, 3.0, 4.0])
    lons = np.array([-24.0, -20.0, -17.5, -12.0, -5.0, 0.0, 5.0, 12.0])
    return lats, lons


# --- Cajas -------------------------------------------------------------------


def test_published_atl3_box_and_proxy_centres() -> None:
    # ATL3 es la caja publicada por Xing et al. (20°W-0°, 3°S-3°N).
    assert (ATL3_BOX.lon_min, ATL3_BOX.lon_max, ATL3_BOX.lat_min, ATL3_BOX.lat_max) == (-20.0, 0.0, -3.0, 3.0)
    # CAN: centrado en -17.5°, dentro del «~20°W-15°W» descrito en el paper.
    assert -20.0 <= (CAN_BOX.lon_min + CAN_BOX.lon_max) / 2.0 <= -15.0
    # EAN: cuenca oriental hasta la costa del Golfo de Guinea.
    assert EAN_BOX.lon_max > ATL3_BOX.lon_max
    assert EAN_BOX.lat_min == ATL3_BOX.lat_min == -3.0
    assert SPRING_BARRIER_MONTHS == (3, 4, 5)


def test_sstbox_validation() -> None:
    with pytest.raises(ValueError):
        SSTBox("bad", 0.0, -10.0, -3.0, 3.0)
    with pytest.raises(ValueError):
        SSTBox("bad", -190.0, 0.0, -3.0, 3.0)
    with pytest.raises(ValueError):
        SSTBox("bad", -10.0, 0.0, 3.0, -3.0)
    with pytest.raises(ValueError):
        SSTBox("bad", -10.0, float("nan"), -3.0, 3.0)


# --- Medias de caja ----------------------------------------------------------


def test_box_mean_recovers_regional_constants() -> None:
    lats, lons = _grid()
    field = np.zeros((3, lats.size, lons.size))
    # CAN [-25,-10]x[-3,3]: +2 ; EAN [-10,10]x[-3,3]: -1 ; resto: +7
    can = ((lons >= -25) & (lons <= -10))[None, :] & ((lats >= -3) & (lats <= 3))[:, None]
    ean = ((lons >= -10) & (lons <= 10))[None, :] & ((lats >= -3) & (lats <= 3))[:, None]
    field[:, can] = 2.0
    field[:, ean] = -1.0  # en el solape (-10 exacto no está en la retícula) manda EAN
    far = ~can & ~ean
    field[:, far] = 7.0
    # Variación puramente temporal en todo el campo.
    field[1] += 0.5
    field[2] -= 1.0

    np.testing.assert_allclose(box_mean_anomaly(field, lats, lons, CAN_BOX), [2.0, 2.5, 1.0])
    np.testing.assert_allclose(box_mean_anomaly(field, lats, lons, EAN_BOX), [-1.0, -0.5, -2.0])
    # ATL3 [-20,0]: mezcla CAN (lon -20,-17.5,-12) y EAN (-5,0) con peso cos(lat) igual por fila.
    expected_atl3 = (3 * 2.0 + 2 * -1.0) / 5.0
    np.testing.assert_allclose(box_mean_anomaly(field[:1], lats, lons, ATL3_BOX), [expected_atl3])


def test_box_mean_nan_ignores_land_and_all_nan_is_nan() -> None:
    lats, lons = _grid()
    field = np.full((2, lats.size, lons.size), 3.0)
    # Tierra (NaN) en la mitad oriental de fechas[0]; todo NaN en fechas[1] dentro de la caja.
    in_ean = ((lons >= -10) & (lons <= 10))[None, :] & ((np.abs(lats) <= 3))[:, None]
    field[0][:, lons >= 0] = np.nan
    field[1][in_ean] = np.nan
    out = box_mean_anomaly(field, lats, lons, EAN_BOX)
    assert out[0] == pytest.approx(3.0)
    assert np.isnan(out[1])


def test_box_mean_descending_lat_and_0360_longitudes() -> None:
    lats, lons = _grid()
    rng = np.random.default_rng(0)
    field = rng.normal(20.0, 1.0, size=(4, lats.size, lons.size))
    expected = box_mean_anomaly(field, lats, lons, EAN_BOX)
    flipped = box_mean_anomaly(field[:, ::-1, :], lats[::-1], lons, EAN_BOX)
    lons360 = np.where(lons < 0, lons + 360.0, lons)
    wrapped = box_mean_anomaly(field, lats, lons360, EAN_BOX)
    np.testing.assert_allclose(flipped, expected)
    np.testing.assert_allclose(wrapped, expected)


def test_box_mean_empty_box_and_bad_shapes_raise() -> None:
    lats, lons = _grid()
    field = np.zeros((2, lats.size, lons.size))
    far_box = SSTBox("nowhere", 100.0, 110.0, 40.0, 50.0)
    with pytest.raises(ValueError):
        box_mean_anomaly(field, lats, lons, far_box)
    with pytest.raises(ValueError):
        box_mean_anomaly(np.zeros((2, lats.size)), lats, lons, EAN_BOX)
    with pytest.raises(ValueError):
        box_mean_anomaly(field, lats[:-1], lons, EAN_BOX)


# --- Anomalías / periodo base común ------------------------------------------


def _synthetic_sst_with_zero_mean_signal() -> tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray, np.ndarray]:
    """SST = climatología(mes, celda) + señal de caja con media 0 por mes en la base."""
    lats, lons = _grid()
    n_years = 4
    months = np.tile(np.arange(1, 13), n_years)
    years = np.repeat(2000 + np.arange(n_years), 12)
    clim = 25.0 + 2.0 * np.sin(2 * np.pi * (np.arange(1, 13) - 3) / 12.0)[:, None, None] + 0.1 * lats[None, :, None] - 0.05 * lons[None, None, :]
    clim_full = np.broadcast_to(clim, (12, lats.size, lons.size))
    # Señal anual por caja con suma cero sobre los 4 años base, por construcción.
    a_ean = np.array([-1.5, -0.5, 0.5, 1.5])
    a_can = np.array([1.0, -1.0, 1.0, -1.0])
    year_idx = np.repeat(np.arange(n_years), 12)
    ean_mask = ((lons >= -10) & (lons <= 10))[None, :] & ((np.abs(lats) <= 3))[:, None]
    can_mask = ((lons >= -25) & (lons < -10))[None, :] & ((np.abs(lats) <= 3))[:, None]
    field = clim_full[months - 1].copy()
    field += a_ean[year_idx][:, None, None] * ean_mask[None]
    field += a_can[year_idx][:, None, None] * can_mask[None]
    signal_ean = a_ean[year_idx]
    signal_can = a_can[year_idx]
    return field, months, years, signal_ean, signal_can


def test_sst_anomalies_recover_signal_with_common_baseline() -> None:
    field, months, years, sig_ean, sig_can = _synthetic_sst_with_zero_mean_signal()
    lats, lons = _grid()
    anom = sst_anomalies(field, months, years, (2000, 2003))
    np.testing.assert_allclose(box_mean_anomaly(anom, lats, lons, EAN_BOX), sig_ean, atol=1e-9)
    np.testing.assert_allclose(box_mean_anomaly(anom, lats, lons, CAN_BOX), sig_can, atol=1e-9)
    # Fuera de la banda de cajas la anomalía es cero (solo climatología).
    band = np.abs(lats) <= 3
    outside = anom[:, ~band, :]
    np.testing.assert_allclose(outside, 0.0, atol=1e-9)


def test_compute_indices_same_base_means_zero_by_calendar_month() -> None:
    field, months, years, _, _ = _synthetic_sst_with_zero_mean_signal()
    lats, lons = _grid()
    indices = compute_atlantic_nino_indices(field, lats, lons, months, years, (2000, 2003))
    for series in (indices.eani, indices.cani, indices.atl3):
        for month in range(1, 13):
            assert float(np.mean(series[months == month])) == pytest.approx(0.0, abs=1e-9)


def test_sst_anomalies_month_absent_from_baseline_raises() -> None:
    field, months, years, _, _ = _synthetic_sst_with_zero_mean_signal()
    with pytest.raises(ValueError):
        sst_anomalies(field, months, years, (2010, 2011))  # base vacía
    with pytest.raises(ValueError):
        sst_anomalies(field, np.where(months == 1, 13, months), years, (2000, 2003))
    # Febrero presente desde 2001 pero ausente en el año base 2000 → indefinido.
    months_gap = months.copy()
    keep = ~((years == 2000) & (months_gap == 2))
    with pytest.raises(ValueError):
        sst_anomalies(field[keep], months_gap[keep], years[keep], (2000, 2000))


def test_eani_cani_from_pcs_matches_paper_definition() -> None:
    pc1 = np.array([2.0, 0.0, -1.0])
    pc3 = np.array([1.0, -1.0, 2.0])
    eani, cani = eani_cani_from_pcs(pc1, pc3)
    np.testing.assert_allclose(eani, (pc1 + pc3) / np.sqrt(2.0))
    np.testing.assert_allclose(cani, (pc1 - pc3) / np.sqrt(2.0))
    # EANI + CANI = √2·PC1 (la descomposición conserva PC1, cf. Zhang et al.).
    np.testing.assert_allclose(eani + cani, np.sqrt(2.0) * pc1)
    with pytest.raises(ValueError):
        eani_cani_from_pcs(np.zeros(3), np.zeros(2))
    with pytest.raises(ValueError):
        eani_cani_from_pcs(np.array([np.nan, 0.0]), np.zeros(2))


def test_seasonal_mean_complete_years_only() -> None:
    months = np.tile(np.arange(1, 13), 3)
    years = np.repeat([2001, 2002, 2003], 12)
    series = months.astype(float) + 10.0 * (years - 2001)
    ann_years, mj = seasonal_mean(series, months, years, (5, 6))
    assert ann_years.tolist() == [2001, 2002, 2003]
    np.testing.assert_allclose(mj, [5.5, 15.5, 25.5])
    none_june_2003 = ~((years == 2003) & (months == 6))
    with pytest.raises(ValueError):
        seasonal_mean(series[none_june_2003], months[none_june_2003], years[none_june_2003], (5, 6))  # 2003 sin junio
    with pytest.raises(ValueError):
        seasonal_mean(series, months, years, (5, 5))


# --- Transición estacional / barrera primaveral -------------------------------


def _phases_and_months_march_sticky() -> tuple[np.ndarray, np.ndarray]:
    """Patrón de 5 años: en origen marzo El Niño persiste; el resto revierte."""
    phases: list[int] = []
    months: list[int] = []
    for _year in range(5):
        for month in range(1, 13):
            months.append(month)
            if month == 3:
                phases.append(2)  # origen de la transición 2→? (abril también 2 abajo)
            elif month == 4:
                phases.append(2)
            else:
                phases.append(1)
    return np.array(phases), np.array(months)


def test_monthly_matrices_stochastic_and_counts() -> None:
    phases, months = _phases_and_months_march_sticky()
    mats = estimate_monthly_transition_matrices(phases, months, alpha=1.0)
    assert mats.shape == (12, 3, 3)
    validate_transition_matrices(mats)
    np.testing.assert_allclose(mats.sum(axis=2), np.ones((12, 3)))
    # Origen marzo (índice 2): pares 2→2 cinco veces → fila 2 = (1,1,6)/8 con Dirichlet α=1.
    np.testing.assert_allclose(mats[2, 2], np.array([1.0, 1.0, 6.0]) / 8.0)
    # Origen abril (índice 3): pares 2→1 cinco veces → fila 2 = (1,6,1)/8.
    np.testing.assert_allclose(mats[3, 2], np.array([1.0, 6.0, 1.0]) / 8.0)
    # Origen enero: 1→1 (ene→feb..) y 1→2 en dic→ene ya contado en diciembre;
    # fila 1 en enero: 1→1 cinco veces → (1,6,1)/8.
    np.testing.assert_allclose(mats[0, 1], np.array([1.0, 6.0, 1.0]) / 8.0)


def test_monthly_matrices_unobserved_month_is_uniform() -> None:
    phases = np.array([1, 1, 2, 2, 1, 0])
    months = np.array([1, 2, 3, 4, 5, 6])
    mats = estimate_monthly_transition_matrices(phases, months, alpha=0.5)
    # Diciembre (índice 11) nunca es origen: uniforme.
    np.testing.assert_allclose(mats[11], np.full((3, 3), 1 / 3))
    with pytest.raises(ValueError):
        estimate_monthly_transition_matrices(phases, months, alpha=0.0)
    with pytest.raises(ValueError):
        estimate_monthly_transition_matrices(phases, months[:-1])
    with pytest.raises(ValueError):
        estimate_monthly_transition_matrices(np.array([1, 3]), np.array([1, 2]))


def test_barrier_matrices_split_by_origin_month() -> None:
    phases, months = _phases_and_months_march_sticky()
    mats = estimate_barrier_transition_matrices(phases, months, alpha=1.0)
    assert set(mats) == {BARRIER_LABEL, NON_BARRIER_LABEL}
    validate_transition_matrices(mats)
    # Barrera MAM: orígenes mar (2→2), abr (2→1), may (1→1, may→jun es 1) ×5 años.
    # Fila 2 (desde El Niño): 2→2 ×5, 2→1 ×5 → (1, 6, 6)/13.
    np.testing.assert_allclose(mats[BARRIER_LABEL][2], np.array([1.0, 6.0, 6.0]) / 13.0)
    # Resto: desde El Niño solo ene..feb? diciembre es 1→1; origen dic cuenta 1→1.
    # Fila 2 en resto: sin pares 2→* fuera de MAM → uniforme con Dirichlet.
    np.testing.assert_allclose(mats[NON_BARRIER_LABEL][2], np.array([1 / 3, 1 / 3, 1 / 3]))


def test_validate_transition_matrices_rejects_non_stochastic() -> None:
    bad = {BARRIER_LABEL: np.array([[0.5, 0.5, 0.5]] * 3), NON_BARRIER_LABEL: np.eye(3)}
    with pytest.raises(ValueError):
        validate_transition_matrices(bad)
    with pytest.raises(ValueError):
        validate_transition_matrices(np.zeros((12, 3, 3)))
    with pytest.raises(ValueError):
        validate_transition_matrices(np.zeros((3, 2)))
    ok = validate_transition_matrices(np.tile(np.eye(3), (12, 1, 1)))
    assert isinstance(ok, np.ndarray) and ok.shape == (12, 3, 3)


# --- Walk-forward --------------------------------------------------------------


def _annual_walkforward_data(seed: int = 7, n_years: int = 40) -> tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray, np.ndarray]:
    rng = np.random.default_rng(seed)
    years = 2000 + np.arange(n_years)
    ean = rng.normal(0.0, 1.0, n_years)
    can = rng.normal(0.0, 1.0, n_years)
    nino = rng.normal(0.0, 1.0, n_years)
    atl3 = 0.5 * ean + 0.5 * can + rng.normal(0.0, 0.15, n_years)
    target = 160.0 + 20.0 * ean + 8.0 * nino + rng.normal(0.0, 22.0, n_years)
    return years, target, ean, atl3, nino


def test_walk_forward_eani_beats_atl3_on_labelled_annual_data() -> None:
    years, target, ean, atl3, nino = _annual_walkforward_data()
    result = evaluate_walk_forward(years, target, ean, atl3, nino, min_train_years=15)
    assert result.test_years.tolist() == years[15:].tolist()
    assert result.crpss_eani_nino34 > result.crpss_atl3_nino34 > 0.0
    assert result.delta_crpps > 0.02
    assert result.crps_climatology > result.crps_atl3_nino34 > result.crps_eani_nino34
    np.testing.assert_allclose(result.crps_eani_nino34, float(np.mean(result.crps_eani_nino34_by_year)))


def test_walk_forward_is_causal_future_target_does_not_change_past() -> None:
    years, target, ean, atl3, nino = _annual_walkforward_data()
    base = evaluate_walk_forward(years, target, ean, atl3, nino, min_train_years=15)
    tampered = target.copy()
    tampered[-1] += 500.0  # «futuro» respecto a todos los splits salvo el último
    after = evaluate_walk_forward(years, tampered, ean, atl3, nino, min_train_years=15)
    np.testing.assert_allclose(base.mu_eani_nino34[:-1], after.mu_eani_nino34[:-1])
    np.testing.assert_allclose(base.crps_atl3_nino34_by_year[:-1], after.crps_atl3_nino34_by_year[:-1])
    assert base.mu_eani_nino34[-1] == pytest.approx(after.mu_eani_nino34[-1])  # el último mu no usa su y


def test_walk_forward_validation() -> None:
    years, target, ean, atl3, nino = _annual_walkforward_data()
    with pytest.raises(ValueError):
        evaluate_walk_forward(years[::-1].copy(), target, ean, atl3, nino)
    with pytest.raises(ValueError):
        evaluate_walk_forward(years, target[:-1], ean, atl3, nino)
    with pytest.raises(ValueError):
        evaluate_walk_forward(years, target, ean, atl3, nino, min_train_years=4)
    with pytest.raises(ValueError):
        evaluate_walk_forward(years, target, ean, atl3, nino, min_train_years=years.size)


# --- Fixture sintética y demo ----------------------------------------------------


def test_synthetic_fixture_shapes_labels_and_determinism() -> None:
    fx1 = make_synthetic_atlantic_fixture(n_years=25, seed=123)
    fx2 = make_synthetic_atlantic_fixture(n_years=25, seed=123)
    np.testing.assert_array_equal(fx1.sst, fx2.sst)
    assert fx1.sst.shape == (300, fx1.latitudes.size, fx1.longitudes.size)
    assert fx1.rainfall_jjas.shape == (25,)
    assert fx1.months[:12].tolist() == list(range(1, 13))
    with pytest.raises(ValueError):
        make_synthetic_atlantic_fixture(n_years=5)


def test_synthetic_fixture_indices_recover_latent_signal() -> None:
    fx = make_synthetic_atlantic_fixture()
    indices = compute_atlantic_nino_indices(
        fx.sst, fx.latitudes, fx.longitudes, fx.months, fx.years,
        baseline_years=(int(fx.annual_years[0]), int(fx.annual_years[-1])),
    )
    _, eani_mj = seasonal_mean(indices.eani, fx.months, fx.years, (5, 6))
    _, atl3_mj = seasonal_mean(indices.atl3, fx.months, fx.years, (5, 6))
    corr_ean_latent = float(np.corrcoef(eani_mj, fx.latent_eani)[0, 1])
    corr_ean_rain = float(np.corrcoef(eani_mj, fx.rainfall_jjas)[0, 1])
    corr_atl3_rain = float(np.corrcoef(atl3_mj, fx.rainfall_jjas)[0, 1])
    assert corr_ean_latent > 0.8  # la caja EAN recupera el latente plantado
    assert corr_ean_rain > corr_atl3_rain  # y bate a ATL3 contra la lluvia construida


def test_synthetic_walk_forward_delta_crpps_exceeds_threshold() -> None:
    # Umbral del backlog: ΔCRPSS ≥ +0.02 en JJAS contra ATL3+Niño3.4.
    # OJO: la fixture lleva la señal EAN plantada; esto prueba la maquinaria, no skill real.
    result = evaluate_synthetic_walk_forward()
    assert result.delta_crpps > 0.02
    assert result.crpss_eani_nino34 > result.crpss_atl3_nino34
    assert result.crps_climatology > result.crps_atl3_nino34 > result.crps_eani_nino34
    assert result.test_years.size == 25  # 40 años − 15 de entrenamiento mínimo


def test_demo_main_runs_and_reports_literal_delta(capsys: pytest.CaptureFixture[str]) -> None:
    assert main(["--demo"]) == 0
    out = capsys.readouterr().out
    assert "SINTETICA" in out
    assert "DeltaCRPSS literal:" in out
    assert "EANI" in out and "ATL3" in out
    assert "barrera primaveral" in out
    assert main([]) == 0
    assert main(["--demo", "--real"]) == 2


# --- EOF del Atlántico tropical (ronda 2, maquinaria) -------------------------


def _planted_eof_field() -> tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray, np.ndarray]:
    """Anomalías = cuenca·1 + meridional·dipoloNS + zonal·dipoloEO + ruido.

    Varianzas decrecientes por construcción (1.2² > 0.8² > 0.6²) para que
    SVD ordene PC1≈cuenca, PC2≈meridional, PC3≈zonal; una esquina es
    tierra (NaN) para ejercitar el descarte de celdas.
    """
    rng = np.random.default_rng(3)
    lats = np.arange(-9.0, 10.0, 1.5)
    lons = np.arange(-39.0, 21.0, 3.0)
    n_time = 240
    basin = rng.normal(0.0, 1.2, n_time)
    meridional = rng.normal(0.0, 0.8, n_time)
    zonal = rng.normal(0.0, 0.6, n_time)
    p_meridional = np.where(lats < 0, -1.0, 1.0)[:, None] * np.ones((1, lons.size))
    p_zonal = np.where(lons < -10.0, -1.0, 1.0)[None, :] * np.ones((lats.size, 1))
    field = (
        basin[:, None, None]
        + meridional[:, None, None] * p_meridional[None, :, :]
        + zonal[:, None, None] * p_zonal[None, :, :]
        + rng.normal(0.0, 0.05, (n_time, lats.size, lons.size))
    )
    land = (lats > 7.0)[:, None] & (lons > 15.0)[None, :]
    field[:, land] = np.nan  # esquina de tierra
    return field, lats, lons, basin, zonal


def test_eof_estimator_recovers_planted_modes_and_paper_combination() -> None:
    field, lats, lons, basin, zonal = _planted_eof_field()
    eofs = estimate_atlantic_nino_eofs(field, lats, lons)
    assert eofs.eof1_pattern.shape == (lats.size, lons.size)
    assert eofs.n_cells_used < field.shape[1] * field.shape[2]  # la esquina NaN se descarta
    assert 0.0 < eofs.variance_fraction_pc3 < eofs.variance_fraction_pc1 < 1.0
    assert float(np.corrcoef(eofs.pc1, basin)[0, 1]) > 0.8  # PC1 ≈ modo cuenca (orientado +)
    basin_n = basin / float(np.std(basin))
    zonal_n = zonal / float(np.std(zonal))
    # El combinador del paper sobre las PCs recuperadas ≈ (cuenca ± zonal)/√2 plantado.
    assert float(np.corrcoef(eofs.eani_eof, (basin_n + zonal_n) / np.sqrt(2.0))[0, 1]) > 0.85
    assert float(np.corrcoef(eofs.cani_eof, (basin_n - zonal_n) / np.sqrt(2.0))[0, 1]) > 0.85
    np.testing.assert_allclose(eofs.eani_eof + eofs.cani_eof, np.sqrt(2.0) * eofs.pc1)


def test_eof_estimator_validation() -> None:
    field, lats, lons, _basin, _zonal = _planted_eof_field()
    with pytest.raises(ValueError):
        estimate_atlantic_nino_eofs(field[:5], lats, lons)  # < 6 meses
    with pytest.raises(ValueError):
        estimate_atlantic_nino_eofs(field[:, :-1, :], lats, lons)  # coords no coinciden
    with pytest.raises(ValueError):
        estimate_atlantic_nino_eofs(np.full_like(field, np.nan), lats, lons)  # sin celdas utilizables


# --- Walk-forward multimodelo: CANI entra como covariable ---------------------


def test_walk_forward_models_cani_drives_and_enters_models() -> None:
    rng = np.random.default_rng(11)
    n_years = 40
    years = 2000 + np.arange(n_years)
    ean = rng.normal(0.0, 1.0, n_years)
    can = rng.normal(0.0, 1.0, n_years)
    nino = rng.normal(0.0, 1.0, n_years)
    atl3 = 0.5 * ean + 0.5 * can + rng.normal(0.0, 0.15, n_years)
    target = 150.0 + 18.0 * can + rng.normal(0.0, 20.0, n_years)  # manda el CAN, no el EAN
    predictors = {
        "atl3_nino34": np.column_stack([atl3, nino]),
        "cani_nino34": np.column_stack([can, nino]),
        "eani_cani_nino34": np.column_stack([ean, can, nino]),
    }
    result = evaluate_walk_forward_models(years, target, predictors, reference_model="atl3_nino34", min_train_years=15)
    assert result.model_names == ("atl3_nino34", "cani_nino34", "eani_cani_nino34")
    assert result.delta_crpps_vs_reference["atl3_nino34"] == pytest.approx(0.0)
    assert result.crpss_by_model["cani_nino34"] == max(result.crpss_by_model.values())
    assert result.delta_crpps_vs_reference["cani_nino34"] > 0.0
    assert result.delta_crpps_vs_reference["cani_nino34"] == pytest.approx(
        result.crpss_by_model["cani_nino34"] - result.crpss_by_model["atl3_nino34"]
    )


def test_walk_forward_models_validation() -> None:
    years, target, ean, atl3, nino = _annual_walkforward_data()
    good = {"atl3_nino34": np.column_stack([atl3, nino])}
    with pytest.raises(ValueError):
        evaluate_walk_forward_models(years, target, good, reference_model="eani_nino34")
    with pytest.raises(ValueError):
        evaluate_walk_forward_models(years, target, {"atl3_nino34": atl3[:-1]}, reference_model="atl3_nino34")
    bad = atl3.copy()
    bad[3] = np.nan
    with pytest.raises(ValueError):
        evaluate_walk_forward_models(years, target, {"atl3_nino34": bad}, reference_model="atl3_nino34")


# --- Walk-forward observado: plumbing offline sobre la fixture ----------------


def test_observed_walk_forward_plumbing_on_synthetic_fixture() -> None:
    fx = make_synthetic_atlantic_fixture(n_years=25, seed=5)
    year_idx = np.repeat(np.arange(fx.annual_years.size), 12)
    precip_monthly = np.where(np.isin(fx.months, (6, 7, 8, 9)), fx.rainfall_jjas[year_idx] / 4.0, 5.0)
    results = evaluate_observed_walk_forward(
        fx.sst,
        fx.latitudes,
        fx.longitudes,
        fx.months,
        fx.years,
        fx.nino34,
        {"band": precip_monthly},
        fx.months,
        fx.years,
        min_train_years=10,
    )
    result = results["band"]
    assert result.model_names == OBSERVED_MODEL_NAMES
    assert "cani_nino34" in result.delta_crpps_vs_reference  # CANI no queda huérfano
    assert "eani_cani_nino34" in result.delta_crpps_vs_reference
    assert result.test_years.tolist() == fx.annual_years[10:].tolist()
    assert np.all(np.isfinite(result.crps_climatology_by_year))
    for crps_values in result.crps_by_model.values():
        assert np.all(np.isfinite(crps_values))


# --- Datos reales (ronda 2): skip offline si falta SST/caché/ONI --------------

_REPO_ROOT = Path(__file__).resolve().parents[1]
_SST_PATH = _REPO_ROOT / "data" / "raw" / "sst" / "oisst_v21_monthly_atlantic_40W20E_10S10N_1982-2020.nc"
_CHIRPS_CACHE = _REPO_ROOT / "data" / "raw" / "chirps" / ".cache"
_ONI_PATH = _REPO_ROOT / "data" / "raw" / "enso" / "oni.csv"
requires_real = pytest.mark.skipif(
    not (_SST_PATH.is_file() and _CHIRPS_CACHE.is_dir() and _ONI_PATH.is_file()),
    reason="SST OISST real, caché CHIRPS u ONI ausentes: los tests de maquinaria no dependen de ellos",
)


@requires_real
def test_real_oistt_monthly_loads() -> None:
    data = load_oistt_monthly(_SST_PATH)
    assert data.sst.shape == (468, 81, 241)
    assert int(data.years.min()) == 1982
    assert int(data.years.max()) == 2020
    assert float(np.isfinite(data.sst).mean()) > 0.5  # el resto es tierra del dominio
    assert data.months[:12].tolist() == list(range(1, 13))


def test_latest_oistt_file_prefers_longest_period(tmp_path: Path) -> None:
    from mal_data_climate.ml.eani_cani import default_oistt_path, latest_oistt_file

    sst_dir = tmp_path / "data" / "raw" / "sst"
    sst_dir.mkdir(parents=True)
    assert latest_oistt_file(sst_dir) is None
    old = sst_dir / "oisst_v21_monthly_atlantic_40W20E_10S10N_1982-2020.nc"
    new = sst_dir / "oisst_v21_monthly_atlantic_40W20E_10S10N_1982-2024.nc"
    other = sst_dir / "otro_producto.nc"
    for item in (old, new, other):
        item.write_bytes(b"")
    assert latest_oistt_file(sst_dir) == new
    assert default_oistt_path(tmp_path) == new
    new.unlink()
    assert default_oistt_path(tmp_path) == old  # compatibilidad con el fichero antiguo


_EXTENDED_SST_PATH = _REPO_ROOT / "data" / "raw" / "sst" / "oisst_v21_monthly_atlantic_40W20E_10S10N_1982-2024.nc"
requires_real_extended = pytest.mark.skipif(
    not _EXTENDED_SST_PATH.is_file(),
    reason="SST OISST extendida a 2024 ausente en data/raw/sst/",
)


@requires_real_extended
def test_real_extended_oistt_loads_through_2024() -> None:
    from mal_data_climate.ml.eani_cani import default_oistt_path

    data = load_oistt_monthly(_EXTENDED_SST_PATH)
    assert data.sst.shape == (516, 81, 241)
    assert int(data.years.min()) == 1982
    assert int(data.years.max()) == 2024
    assert float(np.isfinite(data.sst).mean()) > 0.5
    # El defecto del loader usa el subset más reciente sin pasar ruta.
    assert default_oistt_path() == _EXTENDED_SST_PATH


@requires_real
def test_real_eof_proxy_correlations_are_finite() -> None:
    # Sin umbral de correlación afirmado: el valor observado se reporta en
    # docs/references/16-eani-cani.md; aquí solo se exige que el cálculo
    # real produzca series utilizables y varianzas ordenadas.
    data = load_oistt_monthly(_SST_PATH)
    anomalies = sst_anomalies(data.sst, data.months, data.years, (1991, 2020))
    sel = (data.years >= 1982) & (data.years <= 2018)
    eofs = estimate_atlantic_nino_eofs(anomalies[sel], data.latitudes, data.longitudes)
    assert eofs.n_cells_used > 1000
    assert 0.0 < eofs.variance_fraction_pc3 < eofs.variance_fraction_pc1 < 1.0
    proxy = compute_atlantic_nino_indices(data.sst, data.latitudes, data.longitudes, data.months, data.years, (1991, 2020))
    for proxy_series, eof_series in ((proxy.eani[sel], eofs.eani_eof), (proxy.cani[sel], eofs.cani_eof)):
        corr = float(np.corrcoef(proxy_series, eof_series)[0, 1])
        assert np.isfinite(corr)
        assert -1.0 <= corr <= 1.0


@requires_real
def test_real_observed_walk_forward_by_band_includes_cani_models() -> None:
    # Sin assert de signo del ΔCRPSS: el resultado observado (incluido si
    # es negativo) se reporta tal cual en la referencia 16; este test
    # garantiza el plumbing real por banda y que CANI entra en modelos.
    import pandas as pd

    from mal_data_climate.evaluation.real_data import align_enso, load_real_precip

    data = load_oistt_monthly(_SST_PATH)
    precip = load_real_precip(_CHIRPS_CACHE, start="2000-01-01", end="2018-03-01")
    frame = pd.read_csv(_ONI_PATH)
    sst_dates = pd.to_datetime({"year": data.years, "month": data.months, "day": np.ones(data.years.size, dtype=int)})
    oni_monthly = align_enso(frame, sst_dates)
    precip_months = np.asarray([int(d.month) for d in precip.dates], dtype=np.int64)
    precip_years = np.asarray([int(d.year) for d in precip.dates], dtype=np.int64)
    results = evaluate_observed_walk_forward(
        data.sst,
        data.latitudes,
        data.longitudes,
        data.months,
        data.years,
        oni_monthly,
        precip.precip_by_biome,
        precip_months,
        precip_years,
        precip.imputed_by_biome,
    )
    assert set(results) == {"coastal", "forest", "savanna"}
    for result in results.values():
        assert result.model_names == OBSERVED_MODEL_NAMES
        assert "cani_nino34" in result.delta_crpps_vs_reference
        assert "eani_cani_nino34" in result.delta_crpps_vs_reference
        assert result.test_years.size >= 3
        assert np.all(np.isfinite(result.crps_climatology_by_year))
        for crps_values in result.crps_by_model.values():
            assert np.all(np.isfinite(crps_values))
