"""Tests de HYDRO-001 (balance hídrico de depresiones).

Todas las fixtures son **sintéticas** (arrays construidos en el test):
verifican ecuaciones, cierre de balance, persistencia, recuperación de
calibración en modelo perfecto y determinismo Monte Carlo. No son
validación contra observaciones reales — no hay SoilGrids/GSW en el repo.
"""

from __future__ import annotations

import numpy as np
import pytest

from mal_data_climate.ml.hydrology import (
    DailyForcing,
    DepressionGeometry,
    HydrologyParameters,
    SoilParameters,
    calibrate_infiltration_multiplier,
    calibrate_persistence,
    classify_texture,
    extraterrestrial_radiation_mj,
    find_persistence_events,
    green_ampt_daily_increment_mm,
    hargreaves_et_mm,
    main,
    monte_carlo_persistence,
    penman_monteith_et_mm,
    persistence_days_after,
    run_demo,
    scs_runoff_mm,
    simulate,
)


def _geometry(**overrides: float) -> DepressionGeometry:
    kwargs: dict[str, float] = {"area_m2": 500.0, "max_depth_m": 0.5, "catchment_area_m2": 1500.0, "slope_pct": 3.0}
    kwargs.update(overrides)
    return DepressionGeometry(**kwargs)  # type: ignore[arg-type]


def _single_event_forcing(n_days: int = 40, rain_day: int = 2, rain_mm: float = 40.0, et_mm: float = 4.0) -> DailyForcing:
    """Fixture sintética: un evento de lluvia y ET constante explícita."""
    precip = np.zeros(n_days)
    precip[rain_day] = rain_mm
    return DailyForcing(precip_mm=precip, et_mm=np.full(n_days, et_mm))


# --- Geometría ---------------------------------------------------------------


def test_geometry_volume_depth_roundtrip() -> None:
    geo = _geometry()
    for depth in (0.0, 0.05, 0.2, 0.5):
        volume = geo.volume_at_depth_m(depth)
        assert geo.depth_at_volume_m3(volume) == pytest.approx(depth)
    assert geo.volume_at_depth_m(0.0) == 0.0
    assert geo.volume_at_depth_m(0.5) == pytest.approx(geo.max_volume_m3)
    # Más allá del desborde se trunca a la capacidad.
    assert geo.volume_at_depth_m(2.0) == pytest.approx(geo.max_volume_m3)
    assert geo.surface_area_at_depth_m(0.5) == pytest.approx(500.0)
    assert geo.surface_area_at_depth_m(0.0) == 0.0


def test_geometry_validation() -> None:
    with pytest.raises(ValueError):
        DepressionGeometry(area_m2=0.0, max_depth_m=0.5)
    with pytest.raises(ValueError):
        DepressionGeometry(area_m2=10.0, max_depth_m=-1.0)
    with pytest.raises(ValueError):
        DepressionGeometry(area_m2=10.0, max_depth_m=0.5, area_exponent=-0.1)


# --- ET ----------------------------------------------------------------------


def test_hargreaves_known_value_and_monotonicity() -> None:
    # 0.0023*(25+17.8)*sqrt(10)*(20/2.45) ≈ 2.54 mm/día
    assert hargreaves_et_mm(30.0, 20.0, 20.0) == pytest.approx(2.54, rel=0.02)
    assert hargreaves_et_mm(30.0, 20.0, 40.0) > hargreaves_et_mm(30.0, 20.0, 20.0)
    assert hargreaves_et_mm(30.0, 20.0, 20.0) > hargreaves_et_mm(25.0, 20.0, 20.0)
    # Rango térmico nulo → 0; frío extremo → truncado a 0, nunca negativo.
    assert hargreaves_et_mm(20.0, 20.0, 20.0) == 0.0
    assert hargreaves_et_mm(-30.0, -31.0, 20.0) == 0.0
    with pytest.raises(ValueError):
        hargreaves_et_mm(30.0, 20.0, -1.0)


def test_extraterrestrial_radiation_equator_vs_pole() -> None:
    equator_equinox = extraterrestrial_radiation_mj(0.0, 80)
    assert 35.0 < equator_equinox < 42.0
    # En solsticio de invierno boreal el polo norte recibe ~0.
    assert extraterrestrial_radiation_mj(90.0, 355) == pytest.approx(0.0, abs=1.0)
    with pytest.raises(ValueError):
        extraterrestrial_radiation_mj(0.0, 366)


def test_penman_monteith_simplified_behaviour() -> None:
    base = penman_monteith_et_mm(28.0, 20.0, relative_humidity_frac=0.6, wind_mps=2.0)
    assert base > 0.0
    assert penman_monteith_et_mm(28.0, 30.0) > base  # más radiación → más ET
    assert penman_monteith_et_mm(28.0, 20.0, relative_humidity_frac=0.95) < base  # aire húmedo → menos ET
    assert penman_monteith_et_mm(28.0, 20.0, wind_mps=6.0) > base  # más viento → más ET
    with pytest.raises(ValueError):
        penman_monteith_et_mm(28.0, 20.0, relative_humidity_frac=1.5)


def test_et_resolution_precedence_and_fallback() -> None:
    n = 6
    precip = np.zeros(n)
    temps = {"temp_max_c": np.full(n, 34.0), "temp_min_c": np.full(n, 24.0)}
    # et_mm explícita gana sobre temperaturas.
    explicit = DailyForcing(precip_mm=precip, et_mm=np.full(n, 2.0), **temps)  # type: ignore[arg-type]
    np.testing.assert_allclose(explicit.resolve_et_mm(), 2.0)
    # Sin et_mm: Hargreaves desde temperaturas (> 0 en trópico cálido).
    from_temps = DailyForcing(precip_mm=precip, latitude_deg=5.0, **temps)  # type: ignore[arg-type]
    assert np.all(from_temps.resolve_et_mm() > 0.5)
    # Rs + temperaturas → Penman-Monteith.
    with_rs = DailyForcing(precip_mm=precip, solar_radiation_mj=np.full(n, 22.0), **temps)  # type: ignore[arg-type]
    assert np.all(with_rs.resolve_et_mm() > 0.5)
    # Sin nada: constante por defecto.
    fallback = DailyForcing(precip_mm=precip, default_et_mm=3.5)
    np.testing.assert_allclose(fallback.resolve_et_mm(), 3.5)


# --- Suelo, SCS-CN, Green-Ampt ------------------------------------------------


def test_scs_runoff_known_values() -> None:
    # CN=80: S=63.5, Ia=12.7; P=50 → (37.3)²/(37.3+63.5) ≈ 13.80 mm
    assert scs_runoff_mm(50.0, 80.0) == pytest.approx(13.80, rel=0.01)
    assert scs_runoff_mm(10.0, 80.0) == 0.0  # bajo Ia
    assert scs_runoff_mm(0.0, 80.0) == 0.0
    assert scs_runoff_mm(50.0, 95.0) > scs_runoff_mm(50.0, 70.0)  # CN mayor → más escorrentía
    with pytest.raises(ValueError):
        scs_runoff_mm(10.0, 10.0)


def test_soil_effective_parameters_and_precedence() -> None:
    explicit = SoilParameters(texture_class="sand", ks_mm_day=7.5, cn=55.0)
    assert explicit.effective_ks_mm_day() == 7.5
    assert explicit.effective_cn() == 55.0
    # CN por defecto crece de suelos arenosos (A) a arcillosos (D).
    assert SoilParameters(texture_class="sand").effective_cn() < SoilParameters(texture_class="clay").effective_cn()
    assert SoilParameters(texture_class="sand").effective_ks_mm_day() > SoilParameters(texture_class="clay_loam").effective_ks_mm_day()
    # Fracciones (tipo SoilGrids): mezcla geométrica entre extremos.
    from_fracs = SoilParameters.from_fractions(sand_frac=0.9, clay_frac=0.05)
    assert from_fracs.resolved_texture() == "sand"
    assert 1000.0 < from_fracs.effective_ks_mm_day() < 7128.0
    assert classify_texture(0.1, 0.7) == "clay"
    assert classify_texture(0.4, 0.2) == "loam"


def test_soil_validation() -> None:
    with pytest.raises(ValueError):
        SoilParameters(texture_class="lunar_regolith")
    with pytest.raises(ValueError):
        SoilParameters(sand_frac=0.8, clay_frac=0.5)
    with pytest.raises(ValueError):
        SoilParameters(ks_mm_day=0.0)
    with pytest.raises(ValueError):
        SoilParameters(cn=120.0)
    with pytest.raises(ValueError):
        SoilParameters(runoff_coefficient=1.4)


def test_runoff_coefficient_method_heuristic() -> None:
    soil = SoilParameters(texture_class="clay")
    flat = soil.effective_runoff_coefficient(slope_pct=0.5)
    steep = soil.effective_runoff_coefficient(slope_pct=15.0)
    assert 0.0 < flat < steep <= 0.95
    explicit = SoilParameters(runoff_coefficient=0.5)
    assert explicit.effective_runoff_coefficient(slope_pct=50.0) == 0.5


def test_green_ampt_daily_increment_properties() -> None:
    # F0 = 0: finito (a diferencia de la tasa instantánea) y >= Ks·dt.
    first = green_ampt_daily_increment_mm(0.0, ks_mm_day=10.0, m_mm=40.0)
    assert np.isfinite(first) and first >= 10.0
    # Con F acumulado el incremento diario decrece hacia Ks.
    later = green_ampt_daily_increment_mm(200.0, ks_mm_day=10.0, m_mm=40.0)
    assert 10.0 <= later < first
    # M = 0 → Ks·dt exacto; Ks mayor → incremento mayor.
    assert green_ampt_daily_increment_mm(5.0, 10.0, 0.0) == 10.0
    assert green_ampt_daily_increment_mm(0.0, 20.0, 40.0) > first
    with pytest.raises(ValueError):
        green_ampt_daily_increment_mm(-1.0, 10.0, 40.0)


# --- Balance diario ------------------------------------------------------------


def _low_infiltration_soil() -> SoilParameters:
    # Fixture sintética: suelo arcilloso con Ks explícita baja para observar
    # persistencia de varios días (el lecho sellado de un charco real).
    return SoilParameters(texture_class="clay_loam", ks_mm_day=2.0, suction_head_mm=200.0, delta_theta=0.3)


def test_simulation_balance_closure_and_bounds() -> None:
    forcing = _single_event_forcing(n_days=40, rain_mm=60.0)
    geo = _geometry()
    result = simulate(forcing, geo, _low_infiltration_soil())
    for step in result.steps:
        delta = step.direct_precip_m3 + step.runoff_inflow_m3 - step.et_m3 - step.infiltration_m3 - step.overflow_m3
        assert delta == pytest.approx(step.volume_end_m3 - step.volume_start_m3, rel=1e-9, abs=1e-9)
        assert 0.0 <= step.volume_end_m3 <= geo.max_volume_m3 + 1e-9
    assert result.volume_m3[-1] == 0.0  # se seca por completo al final
    assert np.all(result.depth_m[2:] >= 0.0)


def test_persistence_days_until_dry_and_activation() -> None:
    forcing = _single_event_forcing(n_days=40, rain_day=2, rain_mm=40.0, et_mm=4.0)
    result = simulate(forcing, _geometry(), _low_infiltration_soil(), HydrologyParameters(activation_threshold_m=0.01))
    # El charco se activa el día del evento y persiste varios días.
    assert result.depth_m[2] > 0.01
    days = result.persistence_after(2)
    assert days >= 3
    first_dry = 2 + days
    assert result.depth_m[first_dry] <= 0.0 or result.depth_m[first_dry] <= 0.01
    assert persistence_days_after(result.depth_m, 2, threshold_m=0.0) >= days
    events = result.persistence_events()
    assert len(events) == 1
    assert events[0].start_index == 2
    assert events[0].duration_days == days
    # Evento en día seco: persistencia 0.
    assert persistence_days_after(result.depth_m, 0, threshold_m=0.0) == 0
    found = find_persistence_events(np.array([0.0, 0.2, 0.1, 0.0, 0.3]), threshold_m=0.05)
    assert [(e.start_index, e.duration_days) for e in found] == [(1, 2), (4, 1)]


def test_no_rain_stays_dry_and_overflow_on_extreme_rain() -> None:
    dry = simulate(DailyForcing(precip_mm=np.zeros(10), et_mm=np.full(10, 5.0)), _geometry(), _low_infiltration_soil())
    assert np.all(dry.volume_m3 == 0.0)
    assert dry.persistence_events() == []

    huge = simulate(_single_event_forcing(n_days=5, rain_day=0, rain_mm=500.0), _geometry(), _low_infiltration_soil())
    assert huge.depth_m[0] == pytest.approx(_geometry().max_depth_m)
    assert huge.steps[0].overflow_m3 > 0.0


def test_infiltration_multiplier_drains_faster() -> None:
    forcing = _single_event_forcing(n_days=15, rain_day=0, rain_mm=40.0, et_mm=0.0)
    soil = _low_infiltration_soil()
    slow = simulate(forcing, _geometry(), soil, HydrologyParameters(infiltration_multiplier=0.2))
    fast = simulate(forcing, _geometry(), soil, HydrologyParameters(infiltration_multiplier=3.0))
    assert fast.volume_m3[5] < slow.volume_m3[5]
    assert fast.persistence_after(0, threshold_m=0.0) <= slow.persistence_after(0, threshold_m=0.0)


def test_coefficient_runoff_method() -> None:
    forcing = DailyForcing(precip_mm=np.array([20.0]), et_mm=np.array([0.0]))
    soil = SoilParameters(texture_class="sand", runoff_coefficient=0.5, ks_mm_day=1.0)
    geo = _geometry(catchment_area_m2=1000.0)
    result = simulate(forcing, geo, soil, HydrologyParameters(runoff_method="coefficient"))
    # 0.5 * 20 mm sobre 1000 m² = 10 m³ de entrada por escorrentía.
    assert result.steps[0].runoff_inflow_m3 == pytest.approx(10.0)


def test_forcing_validation() -> None:
    with pytest.raises(ValueError):
        DailyForcing(precip_mm=np.array([1.0, -2.0]))
    with pytest.raises(ValueError):
        DailyForcing(precip_mm=np.zeros(3), et_mm=np.zeros(4))
    with pytest.raises(ValueError):
        DailyForcing(precip_mm=np.zeros(3), et_mm=np.array([1.0, -1.0, 1.0]))
    with pytest.raises(ValueError):
        persistence_days_after(np.array([0.1]), 5)


# --- Calibración sintética (recuperación en modelo perfecto) -------------------


def _two_event_forcing() -> DailyForcing:
    """Fixture sintética: dos eventos separados por sequía total."""
    precip = np.zeros(60)
    precip[2] = 40.0
    precip[30] = 55.0
    return DailyForcing(precip_mm=precip, et_mm=np.full(60, 4.0))


def test_calibration_recovers_true_infiltration_multiplier_synthetic() -> None:
    """Recuperación con fixture sintética: NO es calibración con datos reales.

    Las «persistencias observadas» se generan con el propio modelo y un
    multiplicador conocido (0.35, incluido en la rejilla); el test verifica
    que la búsqueda en rejilla lo recupera con RMSE 0.
    """
    forcing = _two_event_forcing()
    geo = _geometry()
    soil = _low_infiltration_soil()
    truth = simulate(forcing, geo, soil, HydrologyParameters(infiltration_multiplier=0.35))
    event_indices = [2, 30]
    observed = [truth.persistence_after(i) for i in event_indices]
    assert all(d > 0 for d in observed)

    result = calibrate_infiltration_multiplier(
        forcing,
        geo,
        soil,
        observed,
        event_indices,
        infiltration_grid=[0.05, 0.15, 0.35, 0.7, 1.5],
    )
    assert result.best_infiltration_multiplier == pytest.approx(0.35)
    assert result.best_rmse_days == pytest.approx(0.0)
    assert len(result.candidates) == 5


def test_calibration_two_parameters_synthetic() -> None:
    forcing = _two_event_forcing()
    geo = _geometry()
    soil = _low_infiltration_soil()
    truth = simulate(forcing, geo, soil, HydrologyParameters(infiltration_multiplier=0.5, et_multiplier=1.3))
    event_indices = [2, 30]
    observed = [truth.persistence_after(i) for i in event_indices]
    result = calibrate_persistence(
        forcing,
        geo,
        soil,
        observed,
        event_indices,
        infiltration_grid=[0.25, 0.5, 1.0],
        et_grid=[1.0, 1.3, 1.6],
    )
    assert result.best_infiltration_multiplier == pytest.approx(0.5)
    assert result.best_et_multiplier == pytest.approx(1.3)
    assert result.best_rmse_days == pytest.approx(0.0)
    assert len(result.candidates) == 9


def test_calibration_validation() -> None:
    forcing = _two_event_forcing()
    with pytest.raises(ValueError):
        calibrate_persistence(forcing, _geometry(), _low_infiltration_soil(), [3], [2, 30])
    with pytest.raises(ValueError):
        calibrate_persistence(forcing, _geometry(), _low_infiltration_soil(), [3, 4], [2, 999])


# --- Monte Carlo ---------------------------------------------------------------


def test_monte_carlo_deterministic_and_percentiles_ordered() -> None:
    forcing = _two_event_forcing()
    geo = _geometry()
    soil = _low_infiltration_soil()
    kwargs = {"n_samples": 40, "seed": 11, "event_indices": [2, 30]}
    first = monte_carlo_persistence(forcing, geo, soil, **kwargs)  # type: ignore[arg-type]
    second = monte_carlo_persistence(forcing, geo, soil, **kwargs)  # type: ignore[arg-type]
    np.testing.assert_array_equal(first.persistence_by_event, second.persistence_by_event)
    pct = first.percentiles()
    assert pct[10.0] <= pct[50.0] <= pct[90.0]
    assert first.persistence_by_event.shape == (40, 2)
    assert first.event_indices == (2, 30)


def test_monte_carlo_zero_uncertainty_equals_base_run() -> None:
    forcing = _two_event_forcing()
    geo = _geometry()
    soil = _low_infiltration_soil()
    base = HydrologyParameters(infiltration_multiplier=0.4)
    mc = monte_carlo_persistence(
        forcing,
        geo,
        soil,
        base,
        n_samples=5,
        seed=3,
        sigma_infiltration_ln=0.0,
        sigma_et_ln=0.0,
        sigma_precip_ln=0.0,
        sigma_cn=0.0,
        event_indices=[2, 30],
    )
    expected = simulate(forcing, geo, soil, base)
    for value in (2, 30):
        assert np.all(mc.persistence_by_event[:, 0 if value == 2 else 1] == expected.persistence_after(value))


def test_monte_carlo_validation_and_auto_events() -> None:
    forcing = _two_event_forcing()
    with pytest.raises(ValueError):
        monte_carlo_persistence(forcing, _geometry(), _low_infiltration_soil(), n_samples=0)
    with pytest.raises(ValueError):
        monte_carlo_persistence(forcing, _geometry(), _low_infiltration_soil(), sigma_cn=-1.0)  # type: ignore[call-arg]
    # Sin event_indices explícitos se derivan del run base.
    mc = monte_carlo_persistence(forcing, _geometry(), _low_infiltration_soil(), n_samples=3, seed=1)
    assert len(mc.event_indices) >= 1


# --- Demo sintética etiquetada ---------------------------------------------------


def test_demo_output_labelled_synthetic(capsys: pytest.CaptureFixture[str]) -> None:
    text = run_demo()
    upper = text.upper()
    assert "SINTÉTICA" in upper
    assert "NO ES VALIDACIÓN" in upper or "NO ES VALIDACION" in upper
    assert main(["--demo"]) == 0
    out = capsys.readouterr().out
    assert "SINTÉTICA" in out.upper()
