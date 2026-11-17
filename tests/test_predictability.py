"""Tests para el estudio de techo de predecibilidad (CLIMATE-003).

Todos los tests usan datos sinteticos: sin red, sin crudos.
"""

from __future__ import annotations

import numpy as np
import pytest

from mal_data_climate.ml.predictability import (
    WalkForwardSplit,
    WalkForwardCV,
    BaselineResult,
    baseline_climatologia,
    baseline_combined,
    baseline_ensso,
    baseline_tendencia,
    create_synth_walkforward,
    crps_score,
    mae_score,
    rmse_score,
    run_hindcast,
    PredictabilityStudy,
)


# ---------------------------------------------------------------------------
# Criterio 1: hindcast walk-forward con split temporal estricto
# ---------------------------------------------------------------------------


class TestWalkForward:
    """Criterio 1: split temporal estricto (train <= Y-1, test = Y)."""

    def test_split_temporal_estricto(self):
        """Cada split tiene train = anos <= Y-1 y test = Y."""
        splits = WalkForwardSplit.from_range(1981, 1985)
        assert len(splits) == 4  # 1982, 1983, 1984, 1985

        # Primer split: train=[1981], test=1982
        assert splits[0].train_years == [1981]
        assert splits[0].test_year == 1982

        # Ultimo split: train=[1981..1984], test=1985
        assert splits[-1].train_years == [1981, 1982, 1983, 1984]
        assert splits[-1].test_year == 1985

        # Nunca se solapan train y test
        for s in splits:
            assert s.test_year not in s.train_years

    def test_cv_desde_array_anos(self):
        """WalkForwardCV se crea desde un array de anos."""
        years = np.array([1981, 1982, 1983, 1984, 1985])
        cv = WalkForwardCV.from_data(years)
        assert len(cv) == 4
        assert cv.start_year == 1981
        assert cv.end_year == 1985


# ---------------------------------------------------------------------------
# Criterio 2: baseline A (climatologia)
# ---------------------------------------------------------------------------


class TestBaselineClimatologia:
    """Criterio 2: predecir Y con media 1981-(Y-1)."""

    def test_climatologia_es_media(self):
        """La prediccion es la media de train."""
        y_train = np.array([10, 20, 30, 40, 50])
        pred = baseline_climatologia(y_train, n_test=3)
        expected = np.mean(y_train)  # 30.0
        assert np.allclose(pred, expected)

    def test_climatologia_n_test_variable(self):
        """Funciona con cualquier n_test."""
        y_train = np.array([10, 20, 30])
        pred = baseline_climatologia(y_train, n_test=5)
        assert len(pred) == 5
        assert np.allclose(pred, 20.0)


# ---------------------------------------------------------------------------
# Criterio 3: baseline B (ENSO)
# ---------------------------------------------------------------------------


class TestBaselineENSO:
    """Criterio 3: regresion ~ ONI lags (SON Y-1, MAM Y)."""

    def test_ensso_regresion(self):
        """La regresion captura la relacion ONI -> precip."""
        rng = np.random.RandomState(42)
        # Genera datos con relacion lineal: y = 2*ONI + 5 + ruido
        onis = rng.randn(100)
        y = 2 * onis + 5 + rng.randn(100) * 0.1

        pred = baseline_ensso(y, onis, np.array([0.5]))
        # La prediccion deberia ser positiva (2*0.5 + 5 = 6)
        assert pred[0] > 4  # cerca de 6, no de 5 (media sin ENSO)

    def test_ensso_pocos_datos(self):
        """Con <3 datos devuelve la media."""
        y = np.array([10, 20])
        onis = np.array([0.0, 1.0])
        pred = baseline_ensso(y, onis, np.array([0.5]))
        assert pred[0] == pytest.approx(15.0)  # media de [10, 20]


# ---------------------------------------------------------------------------
# Criterio 4: baseline C (tendencia)
# ---------------------------------------------------------------------------


class TestBaselineTendencia:
    """Criterio 4: recta temporal ajustada <= Y-1."""

    def test_tendencia_captura_tendencia(self):
        """La prediccion sigue la tendencia lineal."""
        years = np.array([1981, 1982, 1983, 1984, 1985])
        y = 100 + 2 * years  # tendencia positiva fuerte
        pred = baseline_tendencia(y, years, np.array([1986]))
        # Prediccion para 1986: 100 + 2*1986 = 4072
        assert pred[0] > 4000  # captura la tendencia

    def test_tendencia_pocos_datos(self):
        """Con <3 datos devuelve la media."""
        years = np.array([1981, 1982])
        y = np.array([10, 20])
        pred = baseline_tendencia(y, years, np.array([1983]))
        assert pred[0] == pytest.approx(15.0)


# ---------------------------------------------------------------------------
# Criterio 5: combined B + C
# ---------------------------------------------------------------------------


class TestBaselineCombined:
    """Criterio 5: B + C juntas."""

    def test_combinedmezcla_ensso_y_tendencia(self):
        """La prediccion combinada esta entre ENSO y tendencia."""
        rng = np.random.RandomState(42)
        years_train = np.arange(1981, 1991)
        y = 100 + 0.5 * years_train + rng.randn(10) * 10
        onis = rng.randn(10)

        pred = baseline_combined(
            y,
            onis,
            years_train,
            np.array([1991]),
            onis * 0.8 + rng.randn(1),
        )
        # La prediccion debe estar dentro del rango de train
        assert pred[0] > y.min() - 20 and pred[0] < y.max() + 20


# ---------------------------------------------------------------------------
# Criterio 6: scoring (CRPS/RMSE)
# ---------------------------------------------------------------------------


class TestScoring:
    """Criterio 6: CRPS o RMSE, reportar por estacion x biome."""

    def test_rmse_score(self):
        """RMSE calcula correctamente."""
        y_true = np.array([1.0, 2.0, 3.0])
        y_pred = np.array([1.1, 2.1, 3.1])
        score = rmse_score(y_true, y_pred)
        expected = np.sqrt(np.mean((y_true - y_pred) ** 2))
        assert score == pytest.approx(expected)

    def test_mae_score(self):
        """MAE calcula correctamente."""
        y_true = np.array([1.0, 2.0, 3.0])
        y_pred = np.array([1.5, 2.5, 3.5])
        score = mae_score(y_true, y_pred)
        expected = np.mean(np.abs(y_true - y_pred))
        assert score == pytest.approx(expected)

    def test_crps_score_con_historico(self):
        """CRPS con historico devuelve valor razonable."""
        y_true = np.array([1.0, 2.0])
        y_pred = np.array([1.1, 2.1])
        y_hist = np.array([0.5, 1.0, 1.5, 2.0, 2.5])
        score = crps_score(y_true, y_pred, y_hist)
        # CRPS debe ser positivo
        assert score > 0

    def test_crps_score_sin_historico(self):
        """CRPS sin historico devuelve RMSE."""
        y_true = np.array([1.0, 2.0, 3.0])
        y_pred = np.array([1.1, 2.1, 3.1])
        score = crps_score(y_true, y_pred)
        expected_rmse = np.sqrt(np.mean((y_true - y_pred) ** 2))
        assert score == pytest.approx(expected_rmse)


# ---------------------------------------------------------------------------
# Criterio 7: gate pre-registrado
# ---------------------------------------------------------------------------


class TestGatePreRegistrado:
    """Criterio 7: gate pre-registrado en docs/."""

    def test_gate_umbral(self):
        """El gate tiene umbrales: <0.05 replantear, 0.05-0.12 modesto,
        0.12-0.30 sano, >0.30 alto."""
        study = PredictabilityStudy(
            splits=WalkForwardCV.from_data(np.array([1981, 1982, 1983])),
        )

        # Simula diferentes techos
        study.ceiling = 0.03
        assert study._veredicto() == "replantear: techo demasiado bajo"

        study.ceiling = 0.08
        assert study._veredicto() == "util pero modesto"

        study.ceiling = 0.20
        assert study._veredicto() == "sano"

        study.ceiling = 0.35
        assert study._veredicto() == "alto"


# ---------------------------------------------------------------------------
# Integracion: hindcast completo con datos sinteticos
# ---------------------------------------------------------------------------


class TestHindcastIntegracion:
    """Test integrador: hindcast completo con datos sinteticos."""

    def test_hindcast_run(self):
        """Ejecuta el hindcast completo y verifica que hay 4 baselines."""
        y, ensso_lags, years, station_ids = create_synth_walkforward(
            n_years=10,
            start_year=1981,
            n_celdas=10,
        )

        cv = WalkForwardCV.from_data(years)
        results = run_hindcast(y, ensso_lags, years, station_ids, cv)

        assert len(results) == 4  # A, B, C, D
        assert "A_climatologia" in results
        assert "B_ensso" in results
        assert "C_tendencia" in results
        assert "D_combined" in results

        # Cada baseline tiene metrics no vacias
        for name, result in results.items():
            assert result.rmse > 0
            assert result.mae > 0
            assert result.crps >= 0
            assert len(result.predicciones) > 0

    def test_evaluate_study(self):
        """Evalua un estudio con baselines y verifica el veredicto."""
        study = PredictabilityStudy(
            splits=WalkForwardCV.from_data(np.array([1981, 1982, 1983])),
        )
        study.add_baseline(
            "A",
            BaselineResult(
                name="A",
                rmse=10.0,
                mae=8.0,
                crps=9.0,
                predicciones=np.array([5.0]),
            ),
        )
        study.add_baseline(
            "B",
            BaselineResult(
                name="B",
                rmse=8.0,
                mae=6.0,
                crps=7.0,
                predicciones=np.array([5.0]),
            ),
        )

        result = study.evaluate()
        assert result["best_baseline"] == "B"
        assert result["ceiling"] >= 0
        assert result["veredicto"] in [
            "replantear: techo demasiado bajo",
            "util pero modesto",
            "sano",
            "alto",
        ]
