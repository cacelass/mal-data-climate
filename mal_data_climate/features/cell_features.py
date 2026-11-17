"""Tabla de features por celda, determinista y sin fuga temporal.

Construye la tabla de trabajo de ``ghana_cells`` (celda x features) a partir
de la climatologia CHIRPS por celda y, si estan disponibles, la topografia
(DEM) y el agua superficial (JRC GSW). Es la misma tabla que el EDA calculo en
el notebook 0-1, pero como funcion pura y reproducible:

* mismo input -> mismo output (sin aleatoriedad en la ruta real);
* filas ordenadas por ``(lat, lon)`` y columnas en un orden fijo;
* un manifiesto con el sha256 del Parquet para detectar cambios.

Cuando no hay datos reales (checkout purgado), ``build`` cae a una muestra
sintetica pequena y **etiquetada como tal** (``ghana_cells.synthetic.parquet``
y ``source: "synthetic"`` en el manifiesto), para que ``make features`` siga
siendo ejecutable y determinista. Los datos reales siempre tienen prioridad.

    python -m mal_data_climate.features.cell_features
    python -m mal_data_climate.features.cell_features --source real
"""

from __future__ import annotations

import argparse
import hashlib
import json
from dataclasses import dataclass
from pathlib import Path
from typing import Sequence

import numpy as np
import pandas as pd

from mal_data_climate.data.parquet import MONTH_COLUMNS, write_parquet
from mal_data_climate.utils.paths import INTERIM_DATA_DIR, PROCESSED_DATA_DIR, RAW_DATA_DIR

#: Version del esquema de la tabla de features. Se sube cuando cambia una
#: columna y el manifiesto viejo deja de ser comparable.
SCHEMA_VERSION = 1

#: Columnas del interim que consume el constructor.
CLIMATOLOGY_COLUMNS = ("lat", "lon", *MONTH_COLUMNS, "precip_anual_mm", "precip_mean_mm_dia", "precip_max_month_mm")

#: Orden y nombre exacto de las 27 columnas de ``ghana_cells``.
CELL_FEATURE_COLUMNS = (
    "lat",
    "lon",
    *MONTH_COLUMNS,
    "precip_anual_mm",
    "precip_mean_mm_dia",
    "precip_max_month_mm",
    "elev_mean_m",
    "gsw_occurrence_max",
    "precip_month_mean_mm",
    "precip_month_std_mm",
    "cv_seasonal",
    "month_max_precip",
    "month_max_precip_num",
    "humid_season_length_months",
    "is_sink",
    "oni_mean_1981_2024",
)

#: Nombres de fichero que produce el constructor.
REAL_FILENAME = "ghana_cells.parquet"
SYNTHETIC_FILENAME = "ghana_cells.synthetic.parquet"
MANIFEST_FILENAME = "features_manifest.json"

#: Entradas reales que necesita la ruta ``source="real"``.
def _real_paths() -> dict[str, Path]:
    return {
        "climatology_parquet": INTERIM_DATA_DIR / "ghana_chirps_cell_climatology.parquet",
        "climatology_csv": INTERIM_DATA_DIR / "ghana_chirps_cell_climatology.csv",
        "dem": RAW_DATA_DIR / "dem" / "ghana_dem_glo30.tif",
        "gsw": RAW_DATA_DIR / "jrc_gsw" / "ghana_gsw_occurrence.tif",
        "oni": RAW_DATA_DIR / "enso" / "oni.csv",
    }


# ─────────────────────────────────────────────────────────────────────────────
#  Topografia: mascara de depresiones
# ─────────────────────────────────────────────────────────────────────────────
def _shift(grid: np.ndarray, di: int, dj: int) -> np.ndarray:
    """Copia desplazada ``(di, dj)`` rellenando con NaN fuera de la malla."""
    out = np.full_like(grid, np.nan, dtype="float64")
    n_rows, n_cols = grid.shape
    dst_i = slice(max(0, -di), n_rows - max(0, di))
    src_i = slice(max(0, di), n_rows - max(0, -di))
    dst_j = slice(max(0, -dj), n_cols - max(0, dj))
    src_j = slice(max(0, dj), n_cols - max(0, -dj))
    out[dst_i, dst_j] = grid[src_i, src_j]
    return out


def sink_mask(dem: np.ndarray, min_valid_neighbors: int = 1) -> np.ndarray:
    """Celdas cuya elevacion es estrictamente menor que la de sus vecinos.

    Reproduce la definicion del EDA: una celda es ``sink`` si tiene al menos
    ``min_valid_neighbors`` vecinos validos (de los 8) y **ninguno** de ellos
    es menor o igual que ella. Los vecinos fuera de la malla o con NaN no
    entran en la comparacion; las celdas sin dato nunca son ``sink``.
    """
    grid = np.asarray(dem, dtype="float64")
    valid = ~np.isnan(grid)
    is_sink = valid.copy()
    n_valid = np.zeros(grid.shape, dtype="int16")
    for di in (-1, 0, 1):
        for dj in (-1, 0, 1):
            if di == 0 and dj == 0:
                continue
            neighbor = _shift(grid, di, dj)
            has_value = ~np.isnan(neighbor)
            n_valid += has_value.astype("int16")
            is_sink &= ~(has_value & (neighbor <= grid))
    return is_sink & (n_valid >= min_valid_neighbors)


# ─────────────────────────────────────────────────────────────────────────────
#  Constructor puro
# ─────────────────────────────────────────────────────────────────────────────
def _attach_grid(
    cells: pd.DataFrame,
    grid: np.ndarray,
    grid_lat: np.ndarray,
    grid_lon: np.ndarray,
    column: str,
    dtype: str,
) -> pd.Series:
    """Cruza ``grid`` con la rejilla por (lat, lon) redondeados a 6 decimales.

    El redondeo es obligatorio: el roundtrip por CSV altera los ultimos bits
    del float y un lookup exacto dejaba cientos de celdas sin cruzar.
    """
    array = np.asarray(grid)
    if array.shape != (len(grid_lat), len(grid_lon)):
        raise ValueError(
            f"{column}: la rejilla tiene forma {array.shape} y se esperaba "
            f"({len(grid_lat)}, {len(grid_lon)})"
        )
    static_index = pd.MultiIndex.from_arrays(
        [
            np.repeat(np.round(np.asarray(grid_lat, dtype="float64"), 6), len(grid_lon)),
            np.tile(np.round(np.asarray(grid_lon, dtype="float64"), 6), len(grid_lat)),
        ]
    )
    cell_index = pd.MultiIndex.from_arrays(
        [
            np.round(cells["lat"].to_numpy(dtype="float64"), 6),
            np.round(cells["lon"].to_numpy(dtype="float64"), 6),
        ]
    )
    position = static_index.get_indexer(cell_index)
    values = np.full(len(cells), np.nan, dtype="float64")
    found = position >= 0
    values[found] = array.ravel()[position[found]]
    if dtype == "bool":
        return pd.Series(np.nan_to_num(values, nan=0.0).astype(bool), index=cells.index, name=column)
    return pd.Series(values.astype(dtype), index=cells.index, name=column)


def build_cell_features(
    climatology: pd.DataFrame,
    *,
    dem_grid: np.ndarray | None = None,
    gsw_grid: np.ndarray | None = None,
    grid_lat: np.ndarray | None = None,
    grid_lon: np.ndarray | None = None,
    oni_mean: float | None = None,
) -> pd.DataFrame:
    """Tabla ``ghana_cells`` (celda x features) a partir de la climatologia.

    ``climatology`` debe traer ``CLIMATOLOGY_COLUMNS``. Si se pasan ``dem_grid``
    y ``gsw_grid`` (con sus ejes ``grid_lat``/``grid_lon``) se anaden elevacion,
    agua superficial y la mascara de depresiones. Si falta algo, esas columnas
    quedan a NaN/False para mantener el esquema fijo de ``CELL_FEATURE_COLUMNS``.
    """
    missing = [column for column in CLIMATOLOGY_COLUMNS if column not in climatology.columns]
    if missing:
        raise ValueError(f"climatologia incompleta: faltan columnas {missing}")

    cells = climatology.loc[:, list(CLIMATOLOGY_COLUMNS)].copy()
    cells = cells.sort_values(["lat", "lon"], kind="stable", ignore_index=True)

    months = cells.loc[:, list(MONTH_COLUMNS)].astype("float64")
    month_mean = months.mean(axis=1)
    month_std = months.std(axis=1)
    cells["precip_month_mean_mm"] = month_mean
    cells["precip_month_std_mm"] = month_std
    cells["cv_seasonal"] = month_std / month_mean.replace(0.0, np.nan)
    cells["month_max_precip"] = months.idxmax(axis=1)
    cells["month_max_precip_num"] = cells["month_max_precip"].str[-2:].astype("float64")
    cells["humid_season_length_months"] = months.gt(month_mean, axis=0).sum(axis=1)

    if dem_grid is not None and grid_lat is not None and grid_lon is not None:
        cells["elev_mean_m"] = _attach_grid(cells, dem_grid, grid_lat, grid_lon, "elev_mean_m", "float64")
        cells["is_sink"] = _attach_grid(
            cells, sink_mask(dem_grid), grid_lat, grid_lon, "is_sink", "bool"
        )
    else:
        cells["elev_mean_m"] = np.nan
        cells["is_sink"] = False

    if gsw_grid is not None and grid_lat is not None and grid_lon is not None:
        cells["gsw_occurrence_max"] = _attach_grid(
            cells, gsw_grid, grid_lat, grid_lon, "gsw_occurrence_max", "float64"
        )
    else:
        cells["gsw_occurrence_max"] = np.nan

    cells["oni_mean_1981_2024"] = np.nan if oni_mean is None else float(oni_mean)

    return cells.loc[:, list(CELL_FEATURE_COLUMNS)].reset_index(drop=True)


# ─────────────────────────────────────────────────────────────────────────────
#  Entradas: reales y sinteticas
# ─────────────────────────────────────────────────────────────────────────────
def _real_inputs_available(paths: dict[str, Path] | None = None) -> bool:
    paths = paths or _real_paths()
    climatology = paths["climatology_parquet"].exists() or paths["climatology_csv"].exists()
    return bool(climatology and paths["dem"].exists() and paths["gsw"].exists() and paths["oni"].exists())


def _load_real_climatology(paths: dict[str, Path] | None = None) -> pd.DataFrame:
    paths = paths or _real_paths()
    if paths["climatology_parquet"].exists():
        return pd.read_parquet(paths["climatology_parquet"])
    if paths["climatology_csv"].exists():
        return pd.read_csv(paths["climatology_csv"])
    raise FileNotFoundError(
        f"no hay climatologia por celda en {paths['climatology_parquet']} "
        f"ni {paths['climatology_csv']}"
    )


def synthetic_inputs(seed: int = 0, n_lat: int = 6, n_lon: int = 5) -> tuple[pd.DataFrame, np.ndarray, np.ndarray, np.ndarray, np.ndarray, float]:
    """Muestra sintetica determinista con el esquema real.

    No pretende parecerse a Ghana: sirve para que ``make features`` corra y sea
    reproducible sin datos. Se etiqueta como ``synthetic`` en el manifiesto y
    se escribe en un fichero aparte para no confundirla con la tabla real.
    """
    rng = np.random.default_rng(seed)
    lat = 11.5 - 0.05 * (np.arange(n_lat) + 0.5)
    lon = -3.5 + 0.05 * (np.arange(n_lon) + 0.5)
    seasonal = 60.0 + 180.0 * np.sin(np.pi * np.arange(12) / 11.0)

    rows: list[dict[str, float]] = []
    for i in range(n_lat):
        for j in range(n_lon):
            scale = 0.6 + 0.8 * (i / max(n_lat - 1, 1))
            values = np.clip(seasonal * scale + rng.normal(0.0, 5.0, size=12), 0.0, None).round(4)
            row: dict[str, float] = {"lat": float(round(lat[i], 6)), "lon": float(round(lon[j], 6))}
            for month, value in enumerate(values, start=1):
                row[f"month_{month:02d}"] = float(value)
            row["precip_anual_mm"] = float(round(values.sum(), 4))
            row["precip_mean_mm_dia"] = float(round(values.sum() / 365.0, 6))
            row["precip_max_month_mm"] = float(round(values.max(), 4))
            rows.append(row)

    dem = np.fromfunction(lambda i, j: 20.0 + 10.0 * i + 3.0 * j, (n_lat, n_lon), dtype="float64")
    dem[n_lat // 2, n_lon // 2] -= 15.0
    gsw = ((np.arange(n_lat)[:, None] * 17 + np.arange(n_lon)[None, :] * 11) % 101).astype("float64")

    return pd.DataFrame(rows), dem, gsw, lat, lon, 0.05


# ─────────────────────────────────────────────────────────────────────────────
#  Build + manifiesto
# ─────────────────────────────────────────────────────────────────────────────
@dataclass(frozen=True)
class FeatureBuildResult:
    """Resultado de ``build``: ruta, forma, origen y hash del artefacto."""

    path: Path
    rows: int
    columns: list[str]
    source: str
    sha256: str
    bytes: int


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


def build(
    output_dir: Path | str | None = None,
    *,
    source: str = "auto",
    seed: int = 0,
    verbose: bool = True,
) -> FeatureBuildResult:
    """Construye la tabla de features y su manifiesto.

    ``source``:
      * ``"auto"``      -> real si estan todas las entradas, si no sintetica.
      * ``"real"``      -> exige las entradas reales; falla con la lista de faltantes.
      * ``"synthetic"`` -> fuerza la muestra determinista.
    """
    destination = Path(output_dir) if output_dir is not None else PROCESSED_DATA_DIR
    destination.mkdir(parents=True, exist_ok=True)

    if source not in {"auto", "real", "synthetic"}:
        raise ValueError(f"source desconocido: {source!r} (auto | real | synthetic)")

    use_real = source == "real" or (source == "auto" and _real_inputs_available())
    if source == "real" and not _real_inputs_available():
        paths = _real_paths()
        missing = [str(path) for path in paths.values() if not path.exists()]
        raise FileNotFoundError("faltan entradas reales para 'source=real': " + ", ".join(missing))

    if use_real:
        from mal_data_climate.data.download.dem import dem_to_grid
        from mal_data_climate.data.download.enso import read_oni
        from mal_data_climate.data.download.jrc_gsw import gsw_to_grid
        from mal_data_climate.data.regions import get_region

        paths = _real_paths()
        grid = get_region("ghana").grid()
        oni = read_oni(paths["oni"])
        oni_mean = float(oni.loc[(oni["year"] >= 1981) & (oni["year"] <= 2024), "oni"].mean())
        table = build_cell_features(
            _load_real_climatology(paths),
            dem_grid=dem_to_grid(paths["dem"]),
            gsw_grid=gsw_to_grid(paths["gsw"]),
            grid_lat=grid.lat,
            grid_lon=grid.lon,
            oni_mean=oni_mean,
        )
        filename = REAL_FILENAME
    else:
        climatology, dem, gsw, lat, lon, oni_mean = synthetic_inputs(seed)
        table = build_cell_features(
            climatology,
            dem_grid=dem,
            gsw_grid=gsw,
            grid_lat=lat,
            grid_lon=lon,
            oni_mean=oni_mean,
        )
        filename = SYNTHETIC_FILENAME

    target = destination / filename
    write_parquet(table, target)
    digest = _sha256(target)
    manifest = {
        "schema_version": SCHEMA_VERSION,
        "source": "real" if use_real else "synthetic",
        "filename": filename,
        "rows": int(len(table)),
        "columns": list(table.columns),
        "sha256": digest,
        "bytes": target.stat().st_size,
    }
    (destination / MANIFEST_FILENAME).write_text(
        json.dumps(manifest, indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )
    if verbose:
        print(
            f"features: {manifest['source']} -> {target} "
            f"({manifest['rows']} filas x {len(manifest['columns'])} columnas, sha256 {digest[:12]})"
        )
    return FeatureBuildResult(
        path=target,
        rows=int(len(table)),
        columns=list(table.columns),
        source=manifest["source"],
        sha256=digest,
        bytes=target.stat().st_size,
    )


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="python -m mal_data_climate.features.cell_features",
        description="Construye la tabla de features por celda (determinista).",
    )
    parser.add_argument("--source", choices=("auto", "real", "synthetic"), default="auto")
    parser.add_argument("--output-dir", type=Path, default=None)
    parser.add_argument("--seed", type=int, default=0)
    parser.add_argument("--require-real", action="store_true", help="falla si no hay datos reales")
    args = parser.parse_args(argv)
    source = "real" if args.require_real else args.source
    build(args.output_dir, source=source, seed=args.seed)
    return 0


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
