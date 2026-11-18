"""Indice de prioridad de depresiones (CLIMATE-010).

Combina el inventario estatico de depresiones (sinks del DEM) con la
activacion climatologica historica para producir un ranking "top-N depresiones
hotspot" por region. Es un producto estatico x media historica: no necesita
proyeccion y es accionable ya para larvicidas dirigidos.

    python -m mal_data_climate.ml.priority_index
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

from mal_data_climate.data.parquet import write_parquet
from mal_data_climate.utils.paths import MODELS_DIR, PROCESSED_DATA_DIR


def compute_priority_index(
    cells: pd.DataFrame,
    *,
    top_n: int | None = None,
    region: str = "Ghana",
) -> pd.DataFrame:
    """Ranking de depresiones por prioridad (mayor primero).

    ``cells`` debe traer las columnas de ``ghana_cells`` (al menos
    ``is_sink``, ``humid_season_length_months``, ``gsw_occurrence_max``,
    ``elev_mean_m``, ``lat``, ``lon``). El inventario estatico son las celdas
    marcadas como sink.
    """
    required = {"is_sink", "humid_season_length_months", "gsw_occurrence_max", "elev_mean_m", "lat", "lon"}
    missing = required - set(cells.columns)
    if missing:
        raise ValueError(f"tabla de celdas incompleta: faltan {sorted(missing)}")

    sinks = cells[cells["is_sink"]].copy().reset_index(drop=True)
    if sinks.empty:
        return pd.DataFrame(columns=["depresion_id", "region", "lat", "lon", "indice_prioridad", "prob_activacion_historica"])

    sinks["depresion_id"] = np.arange(1, len(sinks) + 1)
    sinks["region"] = region
    sinks["prob_activacion_historica"] = (sinks["humid_season_length_months"].astype(float) / 12.0).clip(0.0, 1.0)
    elev = sinks["elev_mean_m"].astype(float).fillna(sinks["elev_mean_m"].median())
    gsw = sinks["gsw_occurrence_max"].astype(float).fillna(0.0)
    sinks["indice_prioridad"] = sinks["prob_activacion_historica"] * (gsw + 1.0) / (elev.abs() + 1.0)

    out = (
        sinks[["depresion_id", "region", "lat", "lon", "indice_prioridad", "prob_activacion_historica"]]
        .sort_values("indice_prioridad", ascending=False, kind="stable")
        .reset_index(drop=True)
    )
    if top_n is not None and top_n > 0:
        out = out.head(top_n).reset_index(drop=True)
    return out


def _load_cells() -> pd.DataFrame:
    real = PROCESSED_DATA_DIR / "ghana_cells.parquet"
    synth = PROCESSED_DATA_DIR / "ghana_cells.synthetic.parquet"
    if real.exists():
        return pd.read_parquet(real)
    if synth.exists():
        return pd.read_parquet(synth)
    from mal_data_climate.features.cell_features import build as build_features

    result = build_features(source="synthetic", verbose=False)
    return pd.read_parquet(result.path)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="python -m mal_data_climate.ml.priority_index",
        description="Ranking de depresiones por prioridad (inventario estatico x activacion historica).",
    )
    parser.add_argument("--top-n", type=int, default=None)
    parser.add_argument("--output-dir", type=Path, default=None)
    args = parser.parse_args(argv)

    destination = Path(args.output_dir) if args.output_dir is not None else PROCESSED_DATA_DIR
    destination.mkdir(parents=True, exist_ok=True)

    cells = _load_cells()
    ranking = compute_priority_index(cells, top_n=args.top_n)

    parquet_path = destination / "depression_priority_index.parquet"
    csv_path = destination / "depression_priority_index.csv"
    write_parquet(ranking, parquet_path)
    ranking.to_csv(csv_path, index=False)

    manifest = {
        "rows": int(len(ranking)),
        "columns": list(ranking.columns),
        "top_n": args.top_n,
    }
    (destination / "depression_priority_index.manifest.json").write_text(json.dumps(manifest, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(f"priority index: {len(ranking)} depresiones -> {parquet_path}")
    return 0


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
