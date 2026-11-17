"""Forcing interanual con dimension de miembro para conservar coherencia espacial.

Aplastar el ensemble a cuantiles por celda destruye la coherencia espacial.
Este modulo conserva la dimension miembro (id del ano-analog) para que un
consumidor pueda reconstruir un escenario coherente eligiendo un id.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd
import pyarrow.parquet as pq

from mal_data_climate.data.analog import enso_phase
from mal_data_climate.data.parquet import COMPRESSION, write_parquet


REQUIRED_COLUMNS = (
    "member_id",
    "enso_phase",
    "cell_id",
    "lat",
    "lon",
    "month",
    "precip_mm",
)


def _ensure_member_ids(member_ids: list[int] | np.ndarray | None) -> np.ndarray:
    if member_ids is None:
        raise ValueError("member_ids es obligatorio")
    ids = np.asarray(member_ids)
    if ids.ndim != 1:
        raise ValueError("member_ids debe ser un array 1D")
    return ids


def build_forcing_interannual(
    ensemble: np.ndarray,
    *,
    member_ids: list[int] | np.ndarray,
    enso_phase_by_member: list[str] | np.ndarray | str | None = None,
    bbox: tuple[float, float, float, float] | None = None,
    grid_shape: tuple[int, int] | None = None,
    lats: np.ndarray | None = None,
    lons: np.ndarray | None = None,
    cell_ids: np.ndarray | None = None,
) -> pd.DataFrame:
    """Construye el producto forcing_interannual en formato largo.

    ensemble: array con shape (n_members, ...) que representa el campo por miembro.
              Si tiene forma (n_members, n_months, n_lat, n_lon) o (n_members, n_lat*n_lon*n_months)
              o más simple (n_members, n_cells*n_months) se intenta aplanar coherentemente.
              Lo esencial: para cada miembro se deben conservar todas sus celdas/meses.
    """
    ensemble_arr = np.asarray(ensemble)
    if ensemble_arr.ndim < 2:
        raise ValueError("ensemble necesita al menos 2 dimensiones")

    member_ids_arr = _ensure_member_ids(member_ids)
    n_members = int(ensemble_arr.shape[0])
    if len(member_ids_arr) != n_members:
        raise ValueError("member_ids debe tener longitud igual al numero de miembros")

    if enso_phase_by_member is None:
        enso_phase_by_member_arr = np.array(["unknown"] * n_members, dtype=object)
    elif isinstance(enso_phase_by_member, str):
        enso_phase_by_member_arr = np.array([enso_phase_by_member] * n_members, dtype=object)
    else:
        enso_phase_by_member_arr = np.asarray(enso_phase_by_member)
        if len(enso_phase_by_member_arr) != n_members:
            raise ValueError("enso_phase debe tener longitud igual al numero de miembros")

    # Determinar forma espacial/temporal
    if grid_shape is not None and len(grid_shape) == 2:
        n_lat, n_lon = int(grid_shape[0]), int(grid_shape[1])
        n_cells = n_lat * n_lon
        if ensemble_arr.ndim == 4:
            n_months = int(ensemble_arr.shape[1])
            # (n_members, n_months, n_lat, n_lon)
            values = ensemble_arr.reshape(n_members, n_months, n_cells)
        elif ensemble_arr.ndim == 3:
            # (n_members, n_months, n_cells) or similar
            # intentar detectar
            if ensemble_arr.shape[2] == n_cells:
                n_months = int(ensemble_arr.shape[1])
                values = ensemble_arr
            elif ensemble_arr.shape[1] % 12 == 0:
                # (n_members, 12, n_lat*n_lon) asumido
                n_months = int(ensemble_arr.shape[1]) if ensemble_arr.shape[1] <= 12 else 12
                # mejor caso: shape (n_m, 12, n_c)
                values = ensemble_arr.reshape(n_members, n_months, n_cells)
            else:
                raise ValueError("forma de ensemble no reconocida")
        elif ensemble_arr.ndim == 2:
            total = ensemble_arr.shape[1]
            if total % 12 == 0:
                n_months = 12
                n_cells = total // 12
                values = ensemble_arr.reshape(n_members, n_months, n_cells)
            else:
                # asumir (n_members, n_cells) con 1 mes? no esperado; pero ser generico
                raise ValueError("forma de ensemble no reconocida para grid_shape")
        else:
            raise ValueError("forma de ensemble no reconocida")
    else:
        # Sin grid_shape, intentar inferir de formas comunes
        if ensemble_arr.ndim == 4:
            n_members_e, n_months, n_lat, n_lon = ensemble_arr.shape
            n_cells = n_lat * n_lon
            values = ensemble_arr.reshape(n_members, n_months, n_cells)
        elif ensemble_arr.ndim == 3:
            n_members_e, dim1, dim2 = ensemble_arr.shape
            # podría ser (n_m, 12, n_c)
            if dim1 == 12:
                n_months = 12
                n_cells = dim2
                values = ensemble_arr
            else:
                # asumir (n_m, n_c, n_months?) poco común; mejor probar
                n_months = dim2
                n_cells = dim1
                values = np.moveaxis(ensemble_arr, -1, 1)
        elif ensemble_arr.ndim == 2:
            total = ensemble_arr.shape[1]
            if total % 12 == 0:
                n_months = 12
                n_cells = total // 12
                values = ensemble_arr.reshape(n_members, n_months, n_cells)
                n_lat = int(np.sqrt(n_cells)) if int(np.sqrt(n_cells)) ** 2 == n_cells else n_cells
                n_lon = 1 if int(np.sqrt(n_cells)) ** 2 != n_cells else int(np.sqrt(n_cells))
            else:
                raise ValueError("forma de ensemble no reconocida")
        else:
            raise ValueError("forma de ensemble no reconocida")

    if lats is None or lons is None:
        if grid_shape is not None and len(grid_shape) == 2:
            n_lat_g, n_lon_g = grid_shape[0], grid_shape[1]
            # crear coordenadas por defecto si no se dan
            if lats is None:
                lats = np.linspace(-90, 90, n_lat_g)
            if lons is None:
                lons = np.linspace(-180, 180, n_lon_g)
        else:
            # intentar inferir
            if "n_lat" not in locals() or "n_lon" not in locals():
                # cuadrada aproximada
                side = int(np.sqrt(n_cells))
                n_lat = side
                n_lon = n_cells // side if side * (n_cells // side) == n_cells else side
            else:
                pass
            if lats is None:
                lats = np.linspace(-90, 90, n_lat)
            if lons is None:
                lons = np.linspace(-180, 180, n_lon)

    if cell_ids is None:
        cell_ids_arr = np.arange(n_cells, dtype="int64")
    else:
        cell_ids_arr = np.asarray(cell_ids).ravel()
        if len(cell_ids_arr) != n_cells:
            raise ValueError("cell_ids debe tener longitud igual al numero de celdas")

    # Construir coordenadas por celda
    lon_grid, lat_grid = np.meshgrid(np.asarray(lons).ravel(), np.asarray(lats).ravel())
    lon_flat = lon_grid.ravel()
    lat_flat = lat_grid.ravel()
    if len(lat_flat) != n_cells:
        # ajustar
        if len(lat_flat) > n_cells:
            lat_flat = lat_flat[:n_cells]
            lon_flat = lon_flat[:n_cells]
        else:
            # pad si necesario
            pass

    records = []
    for m in range(n_members):
        mid = int(member_ids_arr[m])
        mphase = str(enso_phase_by_member_arr[m])
        for c in range(n_cells):
            cid = int(cell_ids_arr[c]) if c < len(cell_ids_arr) else int(c)
            lat_c = float(lat_flat[c]) if c < len(lat_flat) else 0.0
            lon_c = float(lon_flat[c]) if c < len(lon_flat) else 0.0
            for month in range(1, n_months + 1):
                precip = float(values[m, month - 1, c])
                records.append(
                    {
                        "member_id": mid,
                        "enso_phase": mphase,
                        "cell_id": cid,
                        "lat": lat_c,
                        "lon": lon_c,
                        "month": int(month),
                        "precip_mm": precip,
                    }
                )

    df = pd.DataFrame.from_records(records)
    # Asegurar esquema estable
    for col in REQUIRED_COLUMNS:
        if col not in df.columns:
            raise ValueError(f"falta columna {col}")
    df = df[list(REQUIRED_COLUMNS)].copy()
    return df


def reconstruct_member(product: pd.DataFrame, member_id: int | str) -> np.ndarray:
    """Reconstruye un campo espacialmente coherente a partir de un id de miembro.

    Lee todas las celdas de ese miembro (no una por celda sorteada).
    Devuelve un array 2D espacialmente coherente.
    """
    if not isinstance(product, pd.DataFrame):
        raise TypeError("product debe ser un DataFrame")
    try:
        # intentar convertir a int si es string numérico
        if isinstance(member_id, str) and member_id.lstrip("-").isdigit():
            mid = int(member_id)
        elif isinstance(member_id, (int, np.integer)):
            mid = int(member_id)
        else:
            mid = member_id  # type: ignore[assignment]
    except Exception:
        mid = member_id  # type: ignore[assignment]
    sub = product[product["member_id"] == mid].copy()
    if sub.empty:
        # probar sin conversión
        sub = product[product["member_id"] == member_id].copy()
    if sub.empty:
        raise ValueError(f"no hay datos para member_id {member_id}")

    n_months = int(sub["month"].nunique()) if "month" in sub.columns else 12
    n_cells = int(sub["cell_id"].nunique()) if "cell_id" in sub.columns else len(sub) // n_months
    # El producto guarda una fila por (member_id, cell_id, month)
    # Para reconstruir campo original tipo (n_months, n_cells) en orden de celdas por cell_id,
    # hay que pivotar: para cada mes tomar valores de todas las celdas en orden cell_id
    sub_sorted = sub.sort_values(["cell_id", "month"], kind="stable")
    values = sub_sorted["precip_mm"].to_numpy(dtype=float)
    if n_cells * n_months == len(values):
        # Datos organizados por celda: (cell0,m1..m12, cell1,m1..m12, ...)
        # Para obtener (mes, celda) hay que reordenar
        arr_by_cell = values.reshape(n_cells, n_months)
        arr = arr_by_cell.T  # (n_months, n_cells)
        return arr  # type: ignore[no-any-return]
    arr = values.reshape(n_months, -1)
    return arr  # type: ignore[no-any-return]


def write_forcing_parquet(product: pd.DataFrame, path: Path | str) -> int:
    """Escribe el producto en Parquet+ZSTD usando el helper de parquet.py."""
    return write_parquet(product, path, compression=COMPRESSION)


def read_forcing_parquet(path: Path | str) -> pd.DataFrame:
    """Lee el producto forcing desde Parquet."""
    return pd.read_parquet(path)


def size_bytes(path: Path | str) -> int:
    p = Path(path)
    return p.stat().st_size
