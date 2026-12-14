"""Tests de RES-001: derivadas topográficas y niveles de depresión.

Todo es sintético y determinista. La degradación grácil se prueba
agregando el DEM de 30 m por bloques: las derivadas han de seguir
siendo finitas en las celdas válidas y ningún nivel puede inventar
hábitat-potencial a resolución gruesa.
"""

from __future__ import annotations

import numpy as np
import pytest

from mal_data_climate.features import terrain_derived as td

CELL = 30.0


def _plane(n_rows: int = 9, n_cols: int = 9, *, east_per_col: float = 0.0, south_per_row: float = 0.0) -> np.ndarray:
    rows = np.arange(n_rows, dtype=np.float64)[:, None]
    cols = np.arange(n_cols, dtype=np.float64)[None, :]
    return 100.0 + east_per_col * cols + south_per_row * rows


def _counts(levels: np.ndarray) -> dict[int, int]:
    values, counts = np.unique(levels, return_counts=True)
    return {int(v): int(c) for v, c in zip(values.tolist(), counts.tolist(), strict=True)}


def _derived_from_arrays(
    *,
    slope: float,
    profile: float,
    plan: float,
    twi: float,
    accumulation_cells: float,
    distance_m: float,
    local_low: bool,
    cellsize: float = CELL,
) -> td.TerrainDerived:
    """``TerrainDerived`` de una sola celda repetida, para probar las reglas a mano."""
    shape = (1, 1)

    def arr(value: float) -> np.ndarray:
        return np.full(shape, value, dtype=np.float64)

    return td.TerrainDerived(
        slope_tan=arr(slope),
        profile_curvature=arr(profile),
        plan_curvature=arr(plan),
        topographic_wetness_index=arr(twi),
        flow_accumulation_cells=arr(accumulation_cells),
        drainage_mask=np.array([[True]]),
        distance_to_drainage_m=arr(distance_m),
        connected_to_edge=np.array([[True]]),
        drainage_connectivity_fraction=1.0,
        local_low_mask=np.array([[local_low]]),
        valid_mask=np.array([[True]]),
        cellsize=cellsize,
    )


# ---------------------------------------------------------------------------
# Pendiente de Horn y validación
# ---------------------------------------------------------------------------


class TestSlopeHorn:
    def test_plano_inclinado_al_este(self) -> None:
        dem = _plane(east_per_col=15.0)  # 15 m por celda de 30 m -> tan(beta)=0.5
        slope = td.slope_horn(dem, CELL)
        assert np.allclose(slope, 0.5)

    def test_plano_inclinado_al_sur(self) -> None:
        dem = _plane(south_per_row=-6.0)  # desciende hacia el sur (filas abajo)
        slope = td.slope_horn(dem, CELL)
        assert np.allclose(slope, 0.2)

    def test_llano_slope_cero(self) -> None:
        assert np.allclose(td.slope_horn(_plane(), CELL), 0.0)

    def test_no_muta_la_entrada_y_propaga_nodata(self) -> None:
        dem = _plane(east_per_col=3.0)
        dem[4, 4] = np.nan
        original = dem.copy()
        slope = td.slope_horn(dem, CELL)
        assert np.array_equal(dem, original, equal_nan=True)
        # Horn necesita la plantilla 3x3 completa: el hueco y su vecindad son NaN.
        assert np.isnan(slope[4, 4])
        assert np.isnan(slope[3, 4])
        assert np.isfinite(slope[0, 0])
        assert np.isfinite(slope[8, 8])

    @pytest.mark.parametrize("cellsize", [0.0, -30.0, float("nan"), float("inf")])
    def test_cellsize_invalido(self, cellsize: float) -> None:
        with pytest.raises(ValueError, match="cellsize"):
            td.slope_horn(_plane(), cellsize)

    def test_dem_no_2d(self) -> None:
        with pytest.raises(ValueError, match="2D"):
            td.slope_horn(np.zeros(5), CELL)


# ---------------------------------------------------------------------------
# Curvaturas
# ---------------------------------------------------------------------------


class TestCurvatures:
    def test_plano_curvaturas_cero(self) -> None:
        dem = _plane(east_per_col=1.0, south_per_row=2.0)
        profile, plan = td.curvatures(dem, CELL)
        assert np.allclose(profile, 0.0)
        assert np.allclose(plan, 0.0)

    def test_cubeta_parabolica_concava_y_convergente(self) -> None:
        n = 31
        coords = (np.arange(n, dtype=np.float64) - 15.0) * CELL
        east, south = np.meshgrid(coords, coords)
        dem = 0.001 * (east**2 + south**2)  # paraboloides: r=t=0.002
        profile, plan = td.curvatures(dem, CELL)
        # A un píxel al este del fondo: perfil (a lo largo de la pendiente) y
        # plan (convergente) negativos con la convención documentada.
        assert profile[15, 16] < 0
        assert plan[15, 16] < 0
        assert np.isfinite(profile).all()
        assert np.isfinite(plan).all()

    def test_cresta_convexa_en_perfil(self) -> None:
        n = 31
        coords = (np.arange(n, dtype=np.float64) - 15.0) * CELL
        east, _south = np.meshgrid(coords, coords)
        dem = 100.0 - 0.001 * east**2  # cresta orientada N-S
        profile, _plan = td.curvatures(dem, CELL)
        assert profile[15, 16] > 0

    def test_fondo_plano_curvatura_cero_no_infinita(self) -> None:
        dem = _plane()  # todo llano: dirección indefinida -> 0.0 documentado
        profile, plan = td.curvatures(dem, CELL)
        assert np.allclose(profile, 0.0)
        assert np.allclose(plan, 0.0)

    def test_wrappers_coinciden(self) -> None:
        dem = td.synthetic_dem(seed=1, n_rows=20, n_cols=20)
        profile, plan = td.curvatures(dem, CELL)
        assert np.array_equal(td.profile_curvature(dem, CELL), profile)
        assert np.array_equal(td.plan_curvature(dem, CELL), plan)


# ---------------------------------------------------------------------------
# Flujo D8, acumulación y TWI
# ---------------------------------------------------------------------------


class TestFlow:
    def test_acumulacion_en_plano_hacia_el_este(self) -> None:
        dem = _plane(east_per_col=-3.0)  # desciende hacia el este
        accumulation = td.flow_accumulation(dem, CELL)
        # Cada fila drena en línea recta hacia el este: 1, 2, ..., n_cols.
        assert accumulation[4, 0] == pytest.approx(1.0)
        assert accumulation[4, 8] == pytest.approx(9.0)
        assert np.allclose(accumulation[:, 8], 9.0)

    def test_acumulacion_se_detiene_en_cubeta(self) -> None:
        dem = _plane(east_per_col=-1.0)
        dem[4, 4] -= 20.0  # mínimo local artificial
        accumulation = td.flow_accumulation(dem, CELL)
        # El mínimo recibe de su vecindad y no entrega a nadie: es un sumidero D8.
        assert accumulation[4, 4] > 1.0
        assert not td.downstream_reaches_edge(dem, CELL)[4, 4]

    def test_llano_acumula_solo_la_propria_celda(self) -> None:
        accumulation = td.flow_accumulation(_plane(), CELL)
        assert np.allclose(accumulation, 1.0)

    def test_nodata_es_nan_y_no_recibe(self) -> None:
        dem = _plane(east_per_col=-3.0)
        dem[:, 4] = np.nan  # zanja nodata que corta las filas
        accumulation = td.flow_accumulation(dem, CELL)
        assert np.isnan(accumulation[:, 4]).all()
        assert accumulation[4, 3] == pytest.approx(4.0)  # no cruza el nodata
        assert accumulation[4, 5] == pytest.approx(1.0)


class TestTWI:
    def test_twi_crece_aguas_abajo_en_el_mismo_plano(self) -> None:
        dem = _plane(east_per_col=-3.0)
        twi = td.topographic_wetness_index(dem, CELL)
        assert np.isfinite(twi).all()
        assert twi[4, 8] > twi[4, 0]  # misma pendiente, más área específica

    def test_twi_llano_finito_por_suelo_de_pendiente(self) -> None:
        twi = td.topographic_wetness_index(_plane(), CELL)
        expected = float(np.log(CELL / 1e-3))  # a = 1 celda * 30 m; tan(beta) -> suelo
        assert np.allclose(twi, expected)

    def test_twi_min_slope_invalido(self) -> None:
        with pytest.raises(ValueError, match="min_slope_tan"):
            td.topographic_wetness_index(_plane(), CELL, min_slope_tan=0.0)


# ---------------------------------------------------------------------------
# Drenaje, distancia y conectividad
# ---------------------------------------------------------------------------


class TestDrainageDistanceConnectivity:
    def test_red_y_distancias_en_plano_al_este(self) -> None:
        dem = _plane(east_per_col=-3.0)
        mask = td.drainage_mask(dem, CELL, threshold_cells=9)
        assert mask[:, 8].all()
        assert not mask[:, :8].any()

        distance = td.distance_to_drainage(dem, CELL, threshold_cells=9)
        assert distance[4, 8] == pytest.approx(0.0)
        assert distance[4, 7] == pytest.approx(CELL)
        assert distance[4, 0] == pytest.approx(8 * CELL)

    def test_sin_celdas_de_drenaje_distancia_nan(self) -> None:
        dem = _plane(east_per_col=-3.0)
        distance = td.distance_to_drainage(dem, CELL, threshold_cells=10_000)
        assert np.isnan(distance).all()
        assert td.drainage_connectivity_fraction(dem, CELL, threshold_cells=10_000) == 0.0

    def test_conectividad_plano_que_sale_por_el_borde(self) -> None:
        dem = _plane(east_per_col=-3.0)
        assert td.downstream_reaches_edge(dem, CELL).all()
        assert td.connectivity_fraction(dem, CELL, threshold_cells=9) == pytest.approx(1.0)

    def test_conectividad_llano_interior_no_sale(self) -> None:
        connected = td.downstream_reaches_edge(_plane(), CELL)
        assert not connected[4, 4]  # sin receptor interior
        assert connected[0, 0]  # el borde cuenta como salida del ráster

    def test_umbral_invalido(self) -> None:
        with pytest.raises(ValueError, match="threshold_cells"):
            td.drainage_mask(_plane(), CELL, threshold_cells=0)


# ---------------------------------------------------------------------------
# Clasificador: reglas nivel a nivel (arrays hechos a mano)
# ---------------------------------------------------------------------------


class TestClassifierRules:
    def _level(self, derived: td.TerrainDerived) -> td.DepressionLevel:
        return td.DepressionLevel(int(td.classify_depressions(derived)[0, 0]))

    def test_v_convexa_y_pendiente_no_es_depresion_topografica(self) -> None:
        derived = _derived_from_arrays(slope=0.5, profile=0.01, plan=0.01, twi=3.0, accumulation_cells=1.0, distance_m=0.0, local_low=False)
        assert self._level(derived) is td.DepressionLevel.NONE

    def test_concava_pero_pendiente_solo_topografica(self) -> None:
        derived = _derived_from_arrays(slope=0.10, profile=-0.01, plan=-0.01, twi=3.0, accumulation_cells=1.0, distance_m=0.0, local_low=False)
        assert self._level(derived) is td.DepressionLevel.TOPOGRAPHIC_DEPRESSION

    def test_llana_concava_sin_acumulacion_es_potencial(self) -> None:
        derived = _derived_from_arrays(slope=0.03, profile=-0.01, plan=0.0, twi=3.0, accumulation_cells=1.0, distance_m=0.0, local_low=True)
        assert self._level(derived) is td.DepressionLevel.POTENTIAL_DEPRESSION

    def test_acumulacion_sin_proximidad_a_drenaje_no_es_habitat(self) -> None:
        derived = _derived_from_arrays(
            slope=0.01,
            profile=-0.01,
            plan=-0.01,
            twi=10.0,
            accumulation_cells=1_000.0,
            distance_m=1_000.0,
            local_low=True,
        )
        assert self._level(derived) is td.DepressionLevel.ACCUMULATION_DEPRESSION

    def test_habitat_potencial_cumple_todas_las_puertas(self) -> None:
        derived = _derived_from_arrays(
            slope=0.01,
            profile=-0.01,
            plan=-0.01,
            twi=10.0,
            accumulation_cells=1_000.0,
            distance_m=60.0,
            local_low=True,
        )
        assert self._level(derived) is td.DepressionLevel.HABITAT_POTENTIAL

    def test_habitat_suprimido_a_resolucion_gruesa_aunque_sea_llano(self) -> None:
        # Misma celda candidata, pero cellsize=300 m: la guarda de resolución
        # degrada a ACCUMULATION, nunca inventa el nivel superior.
        derived = _derived_from_arrays(
            slope=0.01,
            profile=-0.01,
            plan=-0.01,
            twi=10.0,
            accumulation_cells=10.0,
            distance_m=60.0,
            local_low=True,
            cellsize=300.0,
        )
        # acumulación_celdas=10 a 300 m = 900_000 m² >= umbral: acumulación sí.
        assert self._level(derived) is td.DepressionLevel.ACCUMULATION_DEPRESSION

    def test_umbrales_invalidos(self) -> None:
        with pytest.raises(ValueError, match="habitat_max_cellsize_m"):
            td.DepressionThresholds(habitat_max_cellsize_m=0.0)


# ---------------------------------------------------------------------------
# DEM completo, niveles anidados y degradación grácil
# ---------------------------------------------------------------------------


class TestSyntheticDemAndDegradation:
    def test_sintetico_determinista_por_semilla(self) -> None:
        assert np.array_equal(td.synthetic_dem(seed=7), td.synthetic_dem(seed=7))
        assert not np.array_equal(td.synthetic_dem(seed=7), td.synthetic_dem(seed=8))

    def test_niveles_anidados_presentes_a_30m(self) -> None:
        levels, derived = td.classify_dem(td.synthetic_dem(seed=42), CELL)
        counts = _counts(levels)
        topographic = sum(c for level, c in counts.items() if level >= int(td.DepressionLevel.TOPOGRAPHIC_DEPRESSION))
        potential = sum(c for level, c in counts.items() if level >= int(td.DepressionLevel.POTENTIAL_DEPRESSION))
        accumulation = sum(c for level, c in counts.items() if level >= int(td.DepressionLevel.ACCUMULATION_DEPRESSION))
        habitat = counts.get(int(td.DepressionLevel.HABITAT_POTENTIAL), 0)
        assert topographic >= potential >= accumulation >= habitat, f"conteos={counts}"
        assert habitat > 0, f"se esperaba algo de habitat-potencial a 30 m; conteos={counts}"
        assert set(counts) <= {int(level) for level in td.DepressionLevel}
        assert np.isfinite(derived.slope_tan).all()

    def test_agregacion_por_bloques_valores_conocidos(self) -> None:
        dem = np.arange(16, dtype=np.float64).reshape(4, 4)
        coarse, coarse_cellsize = td.block_average_dem(dem, CELL, 2)
        assert coarse_cellsize == pytest.approx(60.0)
        assert np.allclose(coarse, [[2.5, 4.5], [10.5, 12.5]])

    def test_degradacion_gratil_sin_habitat_a_resolucion_gruesa(self) -> None:
        dem = td.synthetic_dem(seed=42)
        native_levels, _native = td.classify_dem(dem, CELL)
        assert _counts(native_levels).get(int(td.DepressionLevel.HABITAT_POTENTIAL), 0) > 0

        coarse, coarse_cellsize = td.block_average_dem(dem, CELL, 8)
        assert coarse.shape == (8, 8)
        assert coarse_cellsize == pytest.approx(240.0)
        assert np.isfinite(coarse).all()
        # La media por bloques conserva la altura media (64 divisible por 8).
        assert coarse.mean() == pytest.approx(dem.mean())

        # Mismo área física de red de drenaje => umbral reescalado a celdas gruesas.
        levels, derived = td.classify_dem(coarse, coarse_cellsize, threshold_cells=1)
        counts = _counts(levels)
        # Derivadas finitas y consistentes en toda celda válida (sin nodata aquí).
        assert np.isfinite(derived.slope_tan).all()
        assert np.isfinite(derived.profile_curvature).all()
        assert np.isfinite(derived.plan_curvature).all()
        assert np.isfinite(derived.topographic_wetness_index).all()
        assert np.isfinite(derived.flow_accumulation_cells).all()
        assert np.isfinite(derived.distance_to_drainage_m).all()
        # Los niveles bajos sobreviven (no colapsa a todo NONE)…
        assert counts.get(int(td.DepressionLevel.NONE), 0) < coarse.size, f"conteos={counts}"
        assert max(counts) >= int(td.DepressionLevel.POTENTIAL_DEPRESSION), f"conteos={counts}"
        # …pero el nivel de hábitat-potencial desaparece por la guarda de resolución.
        assert counts.get(int(td.DepressionLevel.HABITAT_POTENTIAL), 0) == 0, f"conteos={counts}"
        assert max(counts) <= int(td.DepressionLevel.ACCUMULATION_DEPRESSION)

    def test_nodata_bloque_derivadas_y_niveles(self) -> None:
        dem = td.synthetic_dem(seed=3, n_rows=24, n_cols=24)
        dem[8:12, 8:12] = np.nan
        levels, derived = td.classify_dem(dem, CELL)
        assert (levels[8:12, 8:12] == int(td.DepressionLevel.NONE)).all()
        assert np.isnan(derived.slope_tan[8:12, 8:12]).all()
        # Fuera de la vecindad del nodata las derivadas son finitas.
        assert np.isfinite(derived.slope_tan[0, 0])
        assert np.isfinite(derived.topographic_wetness_index[0, 0])
        assert np.isfinite(derived.topographic_wetness_index[-1, -1])
        assert np.isfinite(derived.distance_to_drainage_m[0, 0])
        assert not np.isfinite(derived.distance_to_drainage_m[8:12, 8:12]).any()


# ---------------------------------------------------------------------------
# Demo (--demo sintético etiquetado)
# ---------------------------------------------------------------------------


class TestDemo:
    def test_main_demo_etiquetado_sintetico(self, capsys: pytest.CaptureFixture[str]) -> None:
        assert td.main(["--demo"]) == 0
        out = capsys.readouterr().out
        assert "SYNTHETIC" in out
        assert "sintético" in out
        assert "HABITAT_POTENTIAL" in out

    def test_main_sin_demo_no_inventa_resultado_real(self, capsys: pytest.CaptureFixture[str]) -> None:
        assert td.main([]) == 2
        assert "SYNTHETIC" in capsys.readouterr().out
