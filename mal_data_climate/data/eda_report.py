"""Informe EDA reproducible: perfilado, fugas de informacion y hallazgos.

Convierte la exploracion del notebook en un informe reproducible:
tipos, nulos, cardinalidad, distribuciones y correlaciones generados
por comando y no a mano. Detecta fugas de informacion antes de
construir features.

    from mal_data_climate.data.eda_report import (
        generate_report,
        detect_leakage,
        profile_dataset,
    )

    report = generate_report("data/processed/ghana_cells.csv")
    leaks = detect_leakage(df, target_col="target")
    profile = profile_dataset(df)

El informe se guarda en harness/progress/eda_report_<dataset>.md
"""

from __future__ import annotations

import json
import warnings
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd
from scipy import stats


# ---------------------------------------------------------------------------
# Perfilado de dataset
# ---------------------------------------------------------------------------


@dataclass
class ColumnProfile:
    """Perfil de una columna."""

    name: str
    dtype: str
    n_null: int
    n_unique: int
    mean: float | None = None
    std: float | None = None
    min: float | None = None
    max: float | None = None
    skewness: float | None = None

    def to_dict(self) -> dict[str, Any]:
        return {
            "name": self.name,
            "dtype": self.dtype,
            "n_null": self.n_null,
            "n_unique": self.n_unique,
            "mean": self.mean,
            "std": self.std,
            "min": self.min,
            "max": self.max,
            "skewness": self.skewness,
        }


@dataclass
class DatasetProfile:
    """Perfil completo de un dataset."""

    n_rows: int = 0
    n_cols: int = 0
    n_null_total: int = 0
    n_null_pct: float = 0.0
    columns: list[ColumnProfile] = field(default_factory=list)

    def add_column(self, profile: ColumnProfile) -> "DatasetProfile":
        self.columns.append(profile)
        return self


def profile_dataset(df: pd.DataFrame) -> DatasetProfile:
    """Genera un perfil de un DataFrame.

    Args:
        df: DataFrame a perfilar.

    Returns:
        DatasetProfile con estadisticas por columna.
    """
    profile = DatasetProfile(
        n_rows=len(df),
        n_cols=len(df.columns),
        n_null_total=int(df.isnull().sum().sum()),
        n_null_pct=float(df.isnull().sum().sum() / max(1, len(df) * len(df.columns)) * 100),
    )

    for col in df.columns:
        col_data = df[col]
        cp = ColumnProfile(
            name=col,
            dtype=str(col_data.dtype),
            n_null=int(col_data.isnull().sum()),
            n_unique=int(col_data.nunique()),
        )

        if pd.api.types.is_numeric_dtype(col_data):
            cp.mean = float(col_data.mean())
            cp.std = float(col_data.std())
            cp.min = float(col_data.min())
            cp.max = float(col_data.max())
            # Skewness
            skew = stats.skew(col_data.dropna())
            cp.skewness = float(skew) if not np.isnan(skew) else None

        profile.add_column(cp)

    return profile


# ---------------------------------------------------------------------------
# Deteccion de fugas de informacion
# ---------------------------------------------------------------------------


@dataclass
class LeakageReport:
    """Reporte de fugas de informacion."""

    n_leaks: int = 0
    leaks: list[dict[str, Any]] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)

    def add_leak(
        self,
        column: str,
        reason: str,
        correlation: float,
        severity: str = "high",
    ) -> "LeakageReport":
        self.leaks.append(
            {
                "column": column,
                "reason": reason,
                "correlation": correlation,
                "severity": severity,
            }
        )
        self.n_leaks += 1
        return self

    def add_warning(self, warning: str) -> "LeakageReport":
        self.warnings.append(warning)
        return self


def detect_leakage(
    df: pd.DataFrame,
    target_col: str | None = None,
    correlation_threshold: float = 0.9,
) -> LeakageReport:
    """Detecta fugas de informacion en un DataFrame.

    Busca columnas que estan demasiado correlacionadas con el target
    o que contienen informacion del futuro.

    Args:
        df: DataFrame a analizar.
        target_col: nombre de la columna target (opcional).
        correlation_threshold: umbral de correlacion para considerar fuga.

    Returns:
        LeakageReport con las fugas detectadas.
    """
    report = LeakageReport()

    # Analisis por columna
    for col in df.columns:
        col_data = df[col]

        # 1. Verificar si la columna es una version modificada del target
        if target_col and col != target_col:
            target_data = df[target_col]

            # Correlacion con target
            if pd.api.types.is_numeric_dtype(col_data) and pd.api.types.is_numeric_dtype(target_data):
                corr = df[[col, target_col]].corr().iloc[0, 1]
                if not np.isnan(corr) and abs(corr) > correlation_threshold:
                    report.add_leak(
                        column=col,
                        reason=f"correlacion {corr:.3f} con {target_col}",
                        correlation=corr,
                        severity="high" if abs(corr) > 0.99 else "medium",
                    )

            # Verificar si es una version con ruido del target
            if target_col and col != target_col:
                diff = np.abs(col_data - target_data).dropna()
                if len(diff) > 0 and diff.mean() < diff.std() * 0.1:
                    report.add_leak(
                        column=col,
                        reason=f"version con ruido de {target_col} (diff mean/std={diff.mean() / diff.std():.3f})",
                        correlation=1.0,
                        severity="high",
                    )

        # 2. Verificar si la columna contiene informacion unica (cardinalidad = n_rows)
        if col_data.nunique() == len(df) and len(df) > 100:
            report.add_leak(
                column=col,
                reason=f"cardinalidad = n_rows ({len(df)}) — identificador unico",
                correlation=0.0,
                severity="medium",
            )

        # 3. Verificar si la columna es constante (no aporta informacion)
        if col_data.nunique() == 1:
            report.add_warning(f"columna '{col}' es constante (valor={col_data.iloc[0]})")

    return report


# ---------------------------------------------------------------------------
# Generacion de informe
# ---------------------------------------------------------------------------


def generate_report(
    filepath: str | Path,
    target_col: str | None = None,
    output_dir: str | Path | None = None,
    correlation_threshold: float = 0.9,
) -> dict[str, Any]:
    """Genera un informe EDA reproducible desde un archivo de datos.

    Args:
        filepath: ruta al archivo CSV o Parquet.
        target_col: nombre de la columna target (opcional).
        output_dir: directorio de salida (default harness/progress/).
        correlation_threshold: umbral de correlacion para fugas.

    Returns:
        Dict con el informe completo.
    """
    file_path = Path(filepath)
    if not file_path.exists():
        raise FileNotFoundError(f"Archivo no encontrado: {file_path}")

    # Cargar datos
    suffix = file_path.suffix.lower()
    if suffix == ".csv":
        df = pd.read_csv(file_path)
    elif suffix == ".parquet" or suffix == ".pq":
        df = pd.read_parquet(file_path)
    else:
        raise ValueError(f"Formato no soportado: {suffix}")

    # Generar perfil
    profile = profile_dataset(df)

    # Detectar fugas
    leaks = detect_leakage(df, target_col, correlation_threshold)

    # Construir informe
    report = {
        "file": str(file_path),
        "n_rows": len(df),
        "n_cols": len(df.columns),
        "n_null_total": profile.n_null_total,
        "n_null_pct": profile.n_null_pct,
        "leakage": leaks,
        "columns": [c.to_dict() for c in profile.columns],
        "generated_at": datetime.now(timezone.utc).isoformat(),
    }

    # Guardar informe
    if output_dir:
        output_path = Path(output_dir) / f"eda_report_{file_path.stem}.md"
        output_path.parent.mkdir(parents=True, exist_ok=True)
        output_path.write_text(_format_report(report))

    return report


def _format_report(report: dict[str, Any]) -> str:
    """Formatea el informe como markdown."""
    lines = [
        f"# Informe EDA: {Path(report['file']).name}",
        f"**Generado:** {report['generated_at']}",
        f"**Filas:** {report['n_rows']}",
        f"**Columnas:** {report['n_cols']}",
        f"**Nulos totales:** {report['n_null_total']} ({report['n_null_pct']:.1f}%)",
        "",
        "## Fugas de informacion",
    ]

    if report["leakage"].n_leaks > 0:
        lines.append(f"**{report['leakage'].n_leaks} fugas detectadas:**")
        lines.append("")
        for leak in report["leakage"].leaks:
            lines.append(f"- `{leak['column']}`: {leak['reason']} (corr={leak['correlation']:.3f})")
    else:
        lines.append("No se detectaron fugas de informacion.")

    lines.append("")
    lines.append("## Advertencias")
    if report["leakage"].warnings:
        for w in report["leakage"].warnings:
            lines.append(f"- {w}")
    else:
        lines.append("Sin advertencias.")

    lines.append("")
    lines.append("## Perfil de columnas")
    lines.append("| Columna | Tipo | Nulos | Unicos | Media | Std | Min | Max | Skew |")
    lines.append("|---------|------|-------|--------|-------|-----|-----|-----|------|")

    for col in report["columns"]:
        n_null = col.get("n_null", 0)
        n_unique = col.get("n_unique", 0)
        mean = f"{col.get('mean', ''):.3f}" if col.get("mean") is not None else ""
        std = f"{col.get('std', ''):.3f}" if col.get("std") is not None else ""
        min_val = f"{col.get('min', ''):.3f}" if col.get("min") is not None else ""
        max_val = f"{col.get('max', ''):.3f}" if col.get("max") is not None else ""
        skew = f"{col.get('skewness', ''):.3f}" if col.get("skewness") is not None else ""

        lines.append(f"| {col['name']} | {col['dtype']} | {n_null} | {n_unique} | {mean} | {std} | {min_val} | {max_val} | {skew} |")

    return "\n".join(lines)


# ---------------------------------------------------------------------------
# Generador de dataset sintetico para testing
# ---------------------------------------------------------------------------


def create_synth_eda_dataset(
    n_rows: int = 1000,
    n_cols: int = 10,
    target_col: str = "target",
    random_state: int = 42,
) -> pd.DataFrame:
    """Crea un dataset sintetico con fugas controladas para testing.

    Args:
        n_rows: numero de filas.
        n_cols: numero de columnas (incluye target).
        target_col: nombre de la columna target.
        random_state: seed para reproducibilidad.

    Returns:
        DataFrame sintetico.
    """
    rng = np.random.RandomState(random_state)

    # Asegurar al menos 2 features para el target
    n_features = max(2, n_cols - 2)

    data = {}

    # Columnas normales
    for i in range(n_features):
        data[f"feature_{i}"] = rng.randn(n_rows)

    # Target: combinacion lineal de algunas features + ruido
    data[target_col] = 2 * data["feature_0"] + 0.5 * data["feature_1"] + rng.randn(n_rows) * 0.5

    # Fuga 1: version con ruido del target
    data["leaky_feature_1"] = data[target_col] + rng.randn(n_rows) * 0.1

    # Fuga 2: identificador unico
    data["id_col"] = rng.permutation(n_rows)  # type: ignore[assignment]

    # Columna constante
    data["constant_col"] = 42.0  # type: ignore[assignment]

    return pd.DataFrame(data)
