"""Tests de OBS-001 (capa de observación S1/DW por depresión).

Todas las fixtures son **sintéticas etiquetadas** (arrays construidos en el
test): verifican onset, persistencia con revisita irregular, activaciones,
fracciones, suelo de detección y matriz de desacuerdo GSW vs temporal.
Sin red: el lector COG real se ejercita con un opener falso inyectado.
No son validación contra observaciones reales.
"""

from __future__ import annotations

from datetime import date, timedelta

import numpy as np
import pytest

from mal_data_climate.ml.s1_observations import (
    DSWX_MIN_AREA_M2,
    DSWX_MIN_WIDTH_M,
    RANDRIAMIHAJA_DETECTION_FLOOR_M2,
    SLINSKI_DETECTION_FLOOR_M2,
    ObservationConfig,
    WaterSeries,
    classify_water_band,
    compute_disagreement,
    compute_observation_layer,
    find_wet_runs,
    load_series_with_reader,
    main,
    make_cog_series_reader,
    polygon_water_fraction_series,
    run_demo,
    static_reader,
)


def _dates(start: date, offsets_days: list[int]) -> tuple[date, ...]:
    return tuple(start + timedelta(days=int(o)) for o in offsets_days)


def _one_polygon_grid(
    wet_indices: list[int],
    *,
    n_obs: int,
    invalid_indices: list[int] | None = None,
    shape: tuple[int, int] = (4, 4),
) -> tuple[np.ndarray, tuple[date, ...], np.ndarray, np.ndarray]:
    """Fixture sintética: rejilla 4x4 = una sola depresión (etiqueta 1)."""
    labels = np.ones(shape, dtype=np.int64)
    dates = _dates(date(2025, 1, 1), [6 * i for i in range(n_obs)])
    water = np.zeros((n_obs, *shape), dtype=bool)
    for idx in wet_indices:
        water[idx, :, :] = True
    valid = np.ones((n_obs, *shape), dtype=bool)
    for idx in invalid_indices or []:
        valid[idx, :, :] = False
    return labels, dates, water, valid


# --- Indicadores con revisita irregular --------------------------------------


def test_onset_persistence_activations_and_fractions_irregular_revisit() -> None:
    # Observaciones cada 6 días; la de índice 2 es inválida (sin pase útil).
    # Racha 1: húmeda en offsets 0, 6, (12 inválida), 18 -> cota inferior
    # (18 - 0) + 1 = 19 días. Racha 2: offsets 30 y 36 -> 7 días.
    labels, dates, water, valid = _one_polygon_grid([0, 1, 3, 5, 6], n_obs=9, invalid_indices=[2])
    # Ajustar fechas a offsets explícitos con huecos reales (6d salvo el salto):
    dates = _dates(date(2025, 1, 1), [0, 6, 12, 18, 24, 30, 36, 42, 48])
    cfg = ObservationConfig(water_fraction_threshold=0.5, min_area_m2=0.0, min_width_m=0.0)
    records = compute_observation_layer(labels, dates, water, valid=valid, config=cfg)
    assert len(records) == 1
    rec = records[0]
    assert rec.detection_status == "detected"
    assert rec.onset_date == dates[0]
    assert rec.max_persistence_days == 19
    assert rec.n_activations == 2
    # Span = 48 días -> 48/365.25 años.
    assert rec.activations_per_year == pytest.approx(2 / (48 / 365.25))
    # Válidas: 8 (la 2 es inválida); húmedas: 5.
    assert rec.n_valid_observations == 8
    assert rec.n_wet_observations == 5
    assert rec.wet_fraction == pytest.approx(5 / 8)
    assert rec.mean_water_fraction == pytest.approx(5 / 8)
    assert rec.temporal_water is True


def test_missing_pass_does_not_break_but_long_gap_does() -> None:
    labels, _, water, valid = _one_polygon_grid([0, 2], n_obs=3)
    valid[1, :, :] = False  # pase intermedio inválido: no rompe la racha
    dates_short = _dates(date(2025, 1, 1), [0, 6, 12])
    cfg = ObservationConfig(water_fraction_threshold=0.5, min_area_m2=0.0, min_width_m=0.0, max_gap_days_for_continuity=32)
    rec = compute_observation_layer(labels, dates_short, water, valid=valid, config=cfg)[0]
    assert rec.n_activations == 1
    assert rec.max_persistence_days == 13  # (12 - 0) + 1, cota inferior inclusiva

    # Mismos pases húmedos pero separados 40 días > continuidad máxima (32):
    # no se infiere agua continua entre pases tan lejanos -> dos activaciones.
    dates_long = _dates(date(2025, 1, 1), [0, 20, 40])
    rec2 = compute_observation_layer(labels, dates_long, water, valid=valid, config=cfg)[0]
    assert rec2.n_activations == 2
    assert rec2.max_persistence_days == 1

    runs = find_wet_runs(dates_long, [True, None, True], max_gap_days=32)
    assert len(runs) == 2
    runs_gap_ok = find_wet_runs(dates_short, [True, None, True], max_gap_days=32)
    assert len(runs_gap_ok) == 1
    assert runs_gap_ok[0].duration_days == 13


def test_never_wet_detected_polygon_has_zero_not_none_indicators() -> None:
    labels, dates, water, valid = _one_polygon_grid([], n_obs=4)
    cfg = ObservationConfig(min_area_m2=0.0, min_width_m=0.0)
    rec = compute_observation_layer(labels, dates, water, valid=valid, config=cfg)[0]
    assert rec.detection_status == "detected"
    assert rec.onset_date is None
    assert rec.max_persistence_days == 0
    assert rec.n_activations == 0
    assert rec.activations_per_year == 0.0
    assert rec.wet_fraction == 0.0
    assert rec.mean_water_fraction == 0.0
    assert rec.temporal_water is False
    assert rec.proxy_agreement is None  # sin GSW no hay categoría de acuerdo


def test_fraction_threshold_and_valid_coverage_gate_missing() -> None:
    # Polígono de 10 píxeles; t0: 1/10 agua (seco al umbral 0.5);
    # t1: sólo 3/10 píxeles válidos (< cobertura mínima) -> observación ausente;
    # t2: 8/10 agua (húmedo).
    labels = np.ones((2, 5), dtype=np.int64)
    dates = _dates(date(2025, 3, 1), [0, 6, 12])
    water = np.zeros((3, 2, 5), dtype=bool)
    water[0, 0, 0] = True
    valid = np.ones((3, 2, 5), dtype=bool)
    valid[1, :, :] = False
    valid[1, 0, :3] = True
    water[1, 0, :3] = True
    water[2, :, :] = True
    water[2, 1, 3:] = False
    series = polygon_water_fraction_series(labels, water, valid, 1, min_valid_fraction=0.5)
    assert series[0] == pytest.approx(0.1)
    assert series[1] is None
    assert series[2] == pytest.approx(0.8)

    cfg = ObservationConfig(water_fraction_threshold=0.5, min_area_m2=0.0, min_width_m=0.0)
    rec = compute_observation_layer(labels, dates, water, valid=valid, config=cfg)[0]
    assert rec.onset_date == dates[2]
    assert rec.n_valid_observations == 2
    assert rec.n_wet_observations == 1


# --- Suelo de detección -------------------------------------------------------


def test_below_detection_by_area_and_by_width_never_invented() -> None:
    # DSWx-S1 por defecto: >3 ha y >200 m de ancho.
    labels = np.zeros((10, 10), dtype=np.int64)
    labels[0:2, 0:2] = 1  # 4 píxeles * 900 m² = 0.36 ha -> below por área (y ancho)
    labels[0:10, 3:7] = 2  # 40 píxeles = 3.6 ha, ancho 4*30=120 m -> below por ancho
    dates = _dates(date(2024, 1, 1), [0, 6, 12])
    water = np.zeros((3, 10, 10), dtype=bool)
    water[:, labels > 0] = True  # agua sintética en ambas: aun así no se inventa nada
    records = compute_observation_layer(labels, dates, water, pixel_area_m2=900.0)
    assert [r.detection_status for r in records] == ["below_detection", "below_detection"]
    assert "area_below_min_detectable" in records[0].below_detection_reasons
    assert records[1].below_detection_reasons == ("width_below_min_detectable",)
    for rec in records:
        assert rec.onset_date is None
        assert rec.max_persistence_days is None
        assert rec.n_activations is None
        assert rec.activations_per_year is None
        assert rec.wet_fraction is None
        assert rec.mean_water_fraction is None
        assert rec.temporal_water is None
        assert rec.proxy_agreement == "below_detection"


def test_detection_floor_is_configurable_down_to_literature_floors() -> None:
    assert DSWX_MIN_AREA_M2 == 30_000.0
    assert DSWX_MIN_WIDTH_M == 200.0
    assert SLINSKI_DETECTION_FLOOR_M2 == 10_000.0  # 1 ha: APWC falla por debajo
    assert RANDRIAMIHAJA_DETECTION_FLOOR_M2 == 400.0  # 0.04 ha: límite del método S1 por polígono
    # Una charca de 0.36 ha es invisible para el mínimo DSWx por defecto, pero
    # detectable si el llamador baja el suelo al de Randriamihaja (0.04 ha):
    labels = np.zeros((4, 4), dtype=np.int64)
    labels[0:2, 0:2] = 1
    dates = _dates(date(2024, 1, 1), [0, 6])
    water = np.zeros((2, 4, 4), dtype=bool)
    water[:, 0:2, 0:2] = True
    below = compute_observation_layer(labels, dates, water, pixel_area_m2=900.0)[0]
    assert below.detection_status == "below_detection"
    cfg = ObservationConfig(min_area_m2=RANDRIAMIHAJA_DETECTION_FLOOR_M2, min_width_m=0.0)
    detected = compute_observation_layer(labels, dates, water, pixel_area_m2=900.0, config=cfg)[0]
    assert detected.detection_status == "detected"
    assert detected.onset_date == dates[0]


# --- Matriz de desacuerdo GSW vs temporal ------------------------------------


def _disagreement_fixture() -> tuple[ObservationConfig, np.ndarray, tuple[date, ...], np.ndarray, dict[int, str], np.ndarray]:
    labels = np.zeros((12, 20), dtype=np.int64)
    labels[0:5, 0:5] = 1  # guinean: temporal húmedo, GSW alto
    labels[0:5, 6:11] = 2  # guinean: seco en ambos
    labels[0:5, 12:17] = 3  # sudan: GSW alto, temporal seco
    labels[6:11, 0:5] = 4  # sudan: temporal húmedo, GSW nulo
    labels[6, 6] = 5  # 1 píxel: below_detection (0.16 ha a 40 m/px)
    dates = _dates(date(2024, 1, 1), [0, 7, 14, 21])
    water = np.zeros((4, 12, 20), dtype=bool)
    water[:, 0:5, 0:5] = True
    water[2, 6:11, 0:5] = True
    water[:, 6, 6] = True
    gsw = np.zeros((12, 20), dtype=float)
    gsw[labels == 1] = 0.8
    gsw[labels == 2] = 0.01
    gsw[labels == 3] = 0.9
    gsw[labels == 4] = 0.0
    gsw[labels == 5] = 0.9
    biomes = {1: "guinean", 2: "guinean", 3: "sudan", 4: "sudan", 5: "guinean"}
    cfg = ObservationConfig(gsw_occurrence_threshold=0.10)
    return cfg, labels, dates, water, biomes, gsw


def test_proxy_agreement_categories_and_per_biome_rates() -> None:
    cfg, labels, dates, water, biomes, gsw = _disagreement_fixture()
    records = compute_observation_layer(
        labels, dates, water, pixel_area_m2=1600.0, config=cfg, biomes=biomes, gsw_occurrence=gsw
    )
    assert [r.proxy_agreement for r in records] == [
        "acuerdo_agua",
        "acuerdo_seco",
        "solo_GSW",
        "solo_DSWx",
        "below_detection",
    ]
    assert records[0].gsw_water is True and records[0].temporal_water is True
    assert records[2].gsw_water is True and records[2].temporal_water is False

    report = compute_disagreement(records)
    overall = report.overall
    assert overall.n_total == 5
    assert overall.n_below_detection == 1
    assert overall.n_comparable == 4  # la below_detection no entra en tasas
    assert overall.n_acuerdo_agua == 1
    assert overall.n_acuerdo_seco == 1
    assert overall.n_solo_gsw == 1
    assert overall.n_solo_dswx == 1
    assert overall.agreement_rate == pytest.approx(0.5)
    assert overall.disagreement_rate == pytest.approx(0.5)
    assert report.by_biome["guinean"].agreement_rate == pytest.approx(1.0)
    assert report.by_biome["guinean"].n_below_detection == 1
    assert report.by_biome["sudan"].agreement_rate == pytest.approx(0.0)
    assert report.by_biome["sudan"].disagreement_rate == pytest.approx(1.0)


def test_disagreement_with_no_gsw_has_no_comparable() -> None:
    labels, dates, water, valid = _one_polygon_grid([0], n_obs=3)
    cfg = ObservationConfig(min_area_m2=0.0, min_width_m=0.0)
    records = compute_observation_layer(labels, dates, water, valid=valid, config=cfg)
    report = compute_disagreement(records)
    assert report.overall.n_comparable == 0
    assert report.overall.agreement_rate is None


# --- Lector real inyectable (sin red) ----------------------------------------


def test_classify_water_band_pure_mapping() -> None:
    values = np.array([[1, 2, 0, 255]], dtype=np.int64)
    water, valid = classify_water_band(values, water_values={1}, nodata_values={0, 255})
    assert water.tolist() == [[True, False, False, False]]
    assert valid.tolist() == [[True, True, False, False]]
    floats = np.array([[1.0, np.nan]], dtype=float)
    water_f, valid_f = classify_water_band(floats, water_values={1})
    assert water_f.tolist() == [[True, False]]
    assert valid_f.tolist() == [[True, False]]
    with pytest.raises(ValueError, match="disjuntos"):
        classify_water_band(values, water_values={1}, nodata_values={1})


def test_injected_readers_without_network() -> None:
    series = WaterSeries(
        dates=_dates(date(2024, 1, 1), [0, 6]),
        water=np.array([[[True, False]], [[False, False]]]),
        valid=np.ones((2, 1, 2), dtype=bool),
        pixel_area_m2=900.0,
        source="inyectado-test",
    )
    assert static_reader(series)("cualquier-cosa") is series
    assert load_series_with_reader(lambda *a, **k: series) is series
    with pytest.raises(TypeError, match="WaterSeries"):
        load_series_with_reader(lambda *a, **k: object())  # type: ignore[return-value]

    class _FakeDataset:
        def __enter__(self) -> _FakeDataset:
            return self

        def __exit__(self, *exc: object) -> None:
            return None

        def read(self, band: object) -> np.ndarray:
            assert band == "WTR"
            return np.array([[1, 2], [0, 255]], dtype=np.int64)

    def _fake_opener(url: str) -> _FakeDataset:
        assert url.startswith("https://example.invalid/")
        return _FakeDataset()

    reader = make_cog_series_reader(
        band="WTR",
        water_values={1},
        nodata_values={0, 255},
        pixel_area_m2=900.0,
        opener=_fake_opener,
    )
    cog = reader(
        [
            ("https://example.invalid/a.tif", date(2024, 1, 1)),
            ("https://example.invalid/b.tif", date(2024, 1, 7)),
        ]
    )
    assert cog.water.shape == (2, 2, 2)
    assert cog.water[0].tolist() == [[True, False], [False, False]]
    assert cog.valid is not None and cog.valid[0].tolist() == [[True, True], [False, False]]
    assert cog.source.startswith("cog:")


# --- Validación ---------------------------------------------------------------


def test_validation_rejects_bad_inputs() -> None:
    labels, dates, water, valid = _one_polygon_grid([0], n_obs=3)
    bad_dates = (dates[2], dates[1], dates[0])
    with pytest.raises(ValueError, match="estrictamente creciente"):
        compute_observation_layer(labels, bad_dates, water, valid=valid)
    with pytest.raises(ValueError, match="umbral"):
        ObservationConfig(water_fraction_threshold=0.0)
    with pytest.raises(ValueError, match="umbral"):
        ObservationConfig(water_fraction_threshold=1.5)
    with pytest.raises(ValueError, match="0-1"):
        compute_observation_layer(labels, dates, water, valid=valid, gsw_occurrence=np.full((4, 4), 50.0))
    with pytest.raises(ValueError, match="enteros"):
        compute_observation_layer(labels.astype(float), dates, water, valid=valid)  # type: ignore[arg-type]
    with pytest.raises(ValueError, match="forma"):
        compute_observation_layer(labels, dates, water[:2], valid=valid)


# --- Demo ---------------------------------------------------------------------


def test_demo_labelled_synthetic_deterministic_and_main(capsys: pytest.CaptureFixture[str]) -> None:
    text = run_demo()
    assert text == run_demo()
    assert "SINTÉTICA" in text
    assert "NO es una lectura real" in text or "no es una lectura real" in text.lower()
    for token in ("acuerdo_agua=1", "acuerdo_seco=1", "solo_GSW=1", "solo_DSWx=1", "below_detection=1"):
        assert token in text
    assert main(["--demo"]) == 0
    out = capsys.readouterr().out
    assert "SINTÉTICA" in out
