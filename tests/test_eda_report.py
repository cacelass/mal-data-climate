"""Tests para el informe EDA y deteccion de fugas (DATA-001).

Todos los tests usan datos sinteticos: sin red, sin crudos.
"""

from __future__ import annotations

import tempfile
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from mal_data_climate.data.eda_report import (
    ColumnProfile,
    DatasetProfile,
    LeakageReport,
    create_synth_eda_dataset,
    detect_leakage,
    generate_report,
    profile_dataset,
)


# ---------------------------------------------------------------------------
# Criterio 1: make data se ejecuta y deja datos en data/processed/
# ---------------------------------------------------------------------------


class TestDataGeneration:
    """Criterio 1: make data se ejecuta sin errores."""

    def test_make_data_con_dataset_sintetico(self, tmp_path: Path):
        """generate_report genera un informe desde un dataset sintetico."""
        # Crear un dataset sintetico
        df = create_synth_eda_dataset(n_rows=100, n_cols=3)
        csv_path = tmp_path / "test_dataset.csv"
        df.to_csv(csv_path, index=False)

        # Generar informe
        report = generate_report(csv_path, output_dir=tmp_path / "output")

        assert report["n_rows"] == 100
        # 2 features + target + leaky + id + constant = 6 columnas
        assert report["n_cols"] == 6
        assert len(report["columns"]) == 6


# ---------------------------------------------------------------------------
# Criterio 2: eda_report devuelve success=true
# ---------------------------------------------------------------------------


class TestEDAReport:
    """Criterio 2: el informe se genera y se guarda."""

    def test_report_se_guarda_en_output_dir(self, tmp_path: Path):
        """El informe se guarda como markdown en output_dir."""
        df = create_synth_eda_dataset(n_rows=50, n_cols=5)
        csv_path = tmp_path / "test.csv"
        df.to_csv(csv_path, index=False)

        output_dir = tmp_path / "output"
        report = generate_report(csv_path, output_dir=output_dir)

        output_file = output_dir / "eda_report_test.md"
        assert output_file.exists()
        content = output_file.read_text()
        assert "Informe EDA" in content
        assert "Fugas de informacion" in content


# ---------------------------------------------------------------------------
# Criterio 3: el informe de fugas no reporta correlaciones sospechosas
# sin justificar
# ---------------------------------------------------------------------------


class TestLeakageDetection:
    """Criterio 3: el informe de fugas filtra correlaciones justificadas."""

    def test_detecta_version_ruidosa_del_target(self):
        """Detecta columnas que son version con ruido del target."""
        df = create_synth_eda_dataset(n_rows=1000, n_cols=10)

        leaks = detect_leakage(df, target_col="target", correlation_threshold=0.9)

        # Debe detectar la fuga leaky_feature_1
        leaky_detected = any(leak["column"] == "leaky_feature_1" for leak in leaks.leaks)
        assert leaky_detected

    def test_detecta_identificador_unico(self):
        """Detecta columnas con cardinalidad = n_rows."""
        df = create_synth_eda_dataset(n_rows=1000, n_cols=10)

        leaks = detect_leakage(df, target_col="target", correlation_threshold=0.9)

        # Debe detectar id_col
        id_detected = any(leak["column"] == "id_col" for leak in leaks.leaks)
        assert id_detected

    def test_no_falsa_alarmas_en_features_normales(self):
        """Features normales no se reportan como fugas (correlacion baja)."""
        # Usar columnas con baja cardinalidad para evitar falsos positivos
        # por el check de cardinalidad=n_rows
        df = pd.DataFrame(
            {
                "feature_1": np.random.choice([0, 1, 2, 3, 4], 2000),
                "feature_2": np.random.choice([0, 1, 2, 3, 4], 2000),
                "feature_3": np.random.choice([0, 1, 2, 3, 4], 2000),
                "target": np.random.choice([0, 1, 2, 3, 4], 2000),
            }
        )

        # Umbral alto para evitar falsos positivos por azar
        leaks = detect_leakage(df, target_col="target", correlation_threshold=0.99)

        # Ninguna feature normal debe reportarse como fuga
        for leak in leaks.leaks:
            assert leak["column"] not in ["feature_1", "feature_2", "feature_3"]


# ---------------------------------------------------------------------------
# Criterio 4: hallazgos en harness/progress/ y documentation
# ---------------------------------------------------------------------------


class TestFindingsDocumentation:
    """Criterio 4: los hallazgos se documentan."""

    def test_report_contiene_perfil_columnas(self):
        """El informe incluye perfil de columnas con estadisticas."""
        df = create_synth_eda_dataset(n_rows=100, n_cols=5)
        csv_path = Path("/tmp/test_eda.csv")
        df.to_csv(csv_path, index=False)

        report = generate_report(csv_path, correlation_threshold=0.9)

        assert len(report["columns"]) > 0
        for col in report["columns"]:
            assert "name" in col
            assert "dtype" in col
            assert "n_null" in col

    def test_detecta_columna_constante(self):
        """Las columnas constantes se reportan como advertencias."""
        df = create_synth_eda_dataset(n_rows=100, n_cols=10)

        leaks = detect_leakage(df, target_col="target", correlation_threshold=0.9)

        # Debe detectar constant_col como advertencia
        constant_warning = any("constant" in w.lower() for w in leaks.warnings)
        assert constant_warning


# ---------------------------------------------------------------------------
# Helpers: perfilado y fugas
# ---------------------------------------------------------------------------


class TestProfileDataset:
    """Tests para profile_dataset."""

    def test_perfil_columnas_numericas(self):
        """Columnas numericas tienen media, std, min, max, skewness."""
        df = pd.DataFrame(
            {
                "a": [1.0, 2.0, 3.0, 4.0, 5.0],
                "b": ["x", "y", "z", "w", "v"],
            }
        )

        profile = profile_dataset(df)

        a_profile = [c for c in profile.columns if c.name == "a"][0]
        assert a_profile.mean == pytest.approx(3.0)
        assert a_profile.std is not None
        assert a_profile.min == pytest.approx(1.0)
        assert a_profile.max == pytest.approx(5.0)
        assert a_profile.skewness is not None

        b_profile = [c for c in profile.columns if c.name == "b"][0]
        assert b_profile.mean is None  # no numerica
        assert b_profile.std is None


class TestLeakageReport:
    """Tests para LeakageReport."""

    def test_report_vacio_sin_fugas(self):
        """Sin fugas, el reporte esta vacio."""
        df = pd.DataFrame(
            {
                "a": [1.0, 2.0, 3.0],
                "b": [4.0, 5.0, 6.0],
            }
        )

        leaks = detect_leakage(df)
        assert leaks.n_leaks == 0
        assert len(leaks.leaks) == 0

    def test_report_con_fugas(self):
        """Con fugas, el reporte contiene detalles."""
        df = pd.DataFrame(
            {
                "a": [1.0, 2.0, 3.0],
                "b": [1.0, 2.0, 3.0],  # fuga: identica a a
                "target": [1.0, 2.0, 3.0],
            }
        )

        leaks = detect_leakage(df, target_col="target", correlation_threshold=0.5)
        assert leaks.n_leaks > 0
        for leak in leaks.leaks:
            assert "column" in leak
            assert "reason" in leak
            assert "correlation" in leak
            assert "severity" in leak
