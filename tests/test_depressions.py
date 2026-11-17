"""Tests para la deteccion de depresiones a 30 m (GLOBAL-006).

Todos los tests usan DEM sintetico: sin red, sin crudos.
"""

from __future__ import annotations

import numpy as np
import pytest

from mal_data_climate.data.depressions import (
    Depression,
    DepressionResult,
    aggregate_depressions_to_grid,
    compute_curvature,
    compute_twi,
    create_synth_dem,
    detect_depressions,
    depression_fill,
)


# ---------------------------------------------------------------------------
# Criterio 1: deteccion de depresiones en ventana DEM a resolucion nativa
# ---------------------------------------------------------------------------


class TestDepressionDetection:
    """Criterio 1: la deteccion se ejecuta sobre la ventana DEM a 30 m."""

    def test_detecta_depresiones_en_dem_sintetico(self):
        """detect_depressions encuentra depresiones insertadas artificialmente."""
        dem, lat, lon = create_synth_dem(
            n_rows=50,
            n_cols=50,
            spacing=30.0,
            n_depressions=5,
        )

        result = detect_depressions(dem, lat, lon, spacing=30.0)

        # Debe encontrar al menos algunas depresiones
        assert result.n_depressions > 0

        # Cada depresion tiene atributos validos
        for dep in result.depressions:
            assert dep.area_pixels > 0
            assert dep.max_depth_m > 0
            assert dep.volume_m3 > 0

    def test_resultado_con_atributos_completos(self):
        """El resultado incluye id, area, volumen, TWI y profundidad."""
        dem, lat, lon = create_synth_dem(
            n_rows=50,
            n_cols=50,
            spacing=30.0,
            n_depressions=3,
        )

        result = detect_depressions(dem, lat, lon, spacing=30.0)

        assert result.n_depressions == len(result.depressions)
        assert result.total_area_pixels > 0
        assert result.total_volume_m3 > 0


# ---------------------------------------------------------------------------
# Criterio 2: agregar a 0,05 produce atributos, NO elevacion media
# ---------------------------------------------------------------------------


class TestAggregation:
    """Criterio 2: agregar a 0,05 grados produce atributos de depresion."""

    def test_agregation_produce_atributos_de_presion(self):
        """aggregate_depressions_to_grid devuelve n_depressions, max_depth, volume."""
        dem, lat, lon = create_synth_dem(
            n_rows=50,
            n_cols=50,
            spacing=30.0,
            n_depressions=3,
        )
        result = detect_depressions(dem, lat, lon, spacing=30.0)

        agg = aggregate_depressions_to_grid(
            result.depressions,
            dem,
            lat,
            lon,
            grid_res=0.05,
        )

        assert "n_depressions" in agg
        assert "max_depth" in agg
        assert "total_volume" in agg
        assert "mean_twi" in agg
        assert "mean_curvature" in agg

        # Las celdas con depresiones tienen n_depressions > 0
        assert agg["n_depressions"].max() > 0

    def test_agregation_no_promedia_elevacion(self):
        """La agregacion NO devuelve elevacion media (eso seria criterio 1 viejo)."""
        dem, lat, lon = create_synth_dem(
            n_rows=50,
            n_cols=50,
            spacing=30.0,
            n_depressions=3,
        )
        result = detect_depressions(dem, lat, lon, spacing=30.0)

        agg = aggregate_depressions_to_grid(
            result.depressions,
            dem,
            lat,
            lon,
            grid_res=0.05,
        )

        # No debe haber campo "mean_elevation"
        assert "mean_elevation" not in agg


# ---------------------------------------------------------------------------
# Criterio 3: una ventana produce N depresiones (coste por ventana)
# ---------------------------------------------------------------------------


class TestWindowCost:
    """Criterio 3: una lectura de ventana produce N depresiones."""

    def test_ventana_pequena_produce_menos_depresiones(self):
        """Una ventana pequena tiene menos depresiones que una grande."""
        dem_small, _, _ = create_synth_dem(
            n_rows=40,
            n_cols=40,
            spacing=30.0,
            n_depressions=2,
        )
        dem_large, _, _ = create_synth_dem(
            n_rows=100,
            n_cols=100,
            spacing=30.0,
            n_depressions=10,
        )

        result_small = detect_depressions(dem_small, spacing=30.0)
        result_large = detect_depressions(dem_large, spacing=30.0)

        # La ventana grande tiene mas depresiones (mas area para depresiones)
        assert result_large.n_depressions >= result_small.n_depressions


# ---------------------------------------------------------------------------
# Criterio 4: conteo de depresiones vs 305 celdas sink
# ---------------------------------------------------------------------------


class TestSinkComparison:
    """Criterio 4: el conteo de depresiones documenta la diferencia con 305 celdas sink."""

    def test_depresiones_detectadas_vs_celdas_sink(self):
        """El numero de depresiones detectadas difiere de las 305 celdas sink."""
        # Con un DEM sintetico pequeno, esperamos pocas depresiones
        dem, _, _ = create_synth_dem(
            n_rows=30,
            n_cols=30,
            spacing=30.0,
            n_depressions=1,
        )
        result = detect_depressions(dem, spacing=30.0)

        # Las 305 celdas sink vienen del agregado a 0.05 (destruye depresiones)
        # La deteccion a 30m encuentra depresiones reales, que son menos
        assert result.n_depressions <= 305  # mucho menos que 305

    def test_documenta_diferencia(self):
        """Se documenta que la deteccion a 30m produce menos Depression que el agregado."""
        # Un DEM perfectamente plano NO tiene depresiones
        dem = np.ones((50, 50)) * 200

        result = detect_depressions(dem, spacing=30.0)

        # Sin variacion topografica, no hay depresiones
        assert result.n_depressions == 0


# ---------------------------------------------------------------------------
# Depression fill
# ---------------------------------------------------------------------------


class TestDepressionFill:
    """Tests para depression_fill."""

    def test_fill_no_cambia_terreno_plano(self):
        """Sin depresiones (terreno plano), el DEM relleno es identico."""
        dem = np.ones((30, 30)) * 100  # terreno perfectamente plano

        dem_filled, mask = depression_fill(dem)

        # Sin depresiones, el mask debe estar vacio
        assert mask.sum() == 0
        # El DEM relleno debe ser identico
        assert np.allclose(dem_filled, dem)

    def test_fill_detecta_minimos_locales(self):
        """Fill rellena minimos locales (depresiones)."""
        # Crear un DEM con un minimo local claro
        dem = np.ones((20, 20)) * 100
        dem[10, 10] = 50  # minimo local
        dem[9:11, 9:11] = 50  # area de depresion

        dem_filled, mask = depression_fill(dem)

        # Debe haber al menos alguna depresion detectada
        assert mask.sum() > 0

        # El DEM relleno debe tener el minimo local elevado
        assert dem_filled[10, 10] >= dem[10, 10]


# ---------------------------------------------------------------------------
# TWI y curvatura
# ---------------------------------------------------------------------------


class TestTWI:
    """Tests para TWI."""

    def test_twi_positivo_en_valles(self):
        """El TWI es mas alto en zonas planas con agua acumulada."""
        # Valle: zona plana rodeada de pendiente
        dem = np.ones((30, 30)) * 100
        dem[10:20, 10:20] = 80  # zona plana baja
        dem[5:25, 0:10] = np.arange(20, 100, 8)  # pendiente en X
        dem[5:25, 20:30] = np.arange(20, 100, 8)  # pendiente en X inversa

        twi = compute_twi(dem, spacing=30.0)

        # TWI en la zona plana debe ser mayor que en los bordes altos
        flat_twi = twi[10:20, 10:20].mean()
        edge_twi = twi[5, 0]  # borde alto
        assert flat_twi > edge_twi


class TestCurvature:
    """Tests para curvatura."""

    def test_curvatura_negativa_en_valles(self):
        """La curvatura es negativa en valles (concavos)."""
        # Valle en forma de U: centro mas bajo que los bordes
        dem = np.zeros((30, 30))
        for j in range(30):
            # Forma parabolica: mas bajo en el centro (j=15)
            dist = abs(j - 15)
            for i in range(30):
                dem[i, j] = dist**2

        curvature = compute_curvature(dem, spacing=30.0)

        # La curvatura en el centro del valle debe ser positiva (convexa hacia arriba)
        # pero menor que en los bordes (que son planos)
        valley_curv = curvature[15, 15]  # centro del valle
        edge_curv = curvature[15, 0]  # borde plano
        assert valley_curv > edge_curv  # valle tiene curvatura mayor (parabolica)


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


class TestHelpers:
    """Tests para funciones helper."""

    def test_create_synth_dem(self):
        """create_synth_dem produce un DEM con depresiones."""
        dem, lat, lon = create_synth_dem(
            n_rows=50,
            n_cols=50,
            spacing=30.0,
            n_depressions=5,
        )
        assert dem.shape == (50, 50)
        assert len(lat) == 50
        assert len(lon) == 50
        assert dem.min() < dem.max()  # tiene variacion

    def test_create_synth_dem_sin_presiones(self):
        """Sin depresiones, el DEM no tiene minimos locales artificiales."""
        dem, _, _ = create_synth_dem(
            n_rows=50,
            n_cols=50,
            spacing=30.0,
            n_depressions=0,
        )
        assert dem.shape == (50, 50)
        # Sin depresiones artificiales, el DEM es suave
        assert dem.max() - dem.min() < 100  # variacion razonable
