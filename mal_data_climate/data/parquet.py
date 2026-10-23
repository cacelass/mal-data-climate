"""Derivados en Parquet con ZSTD y vista larga de las columnas mensuales.

Los derivados del pipeline son tablas, no rasters: guardarlos como CSV paga
texto por cada numero y pierde el tipo. Parquet con ZSTD ocupa una tercera
parte, conserva el `float64` y se lee por columnas. Este modulo es el unico
sitio que sabe como se escribe un derivado.

La tabla por celda mezcla dos formas: una columna por mes (``month_01`` ..
``month_12``) y los derivados por celda. ``to_long`` pasa las doce columnas
anchas a una fila por celda-mes (``cell_id, month, value``) sin perder ni un
valor: el pivote inverso reconstruye la tabla original.

    python -m mal_data_climate.data.parquet <entrada.csv> <salida.parquet>
"""

from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path
from typing import Sequence

import numpy as np
import pandas as pd

#: Las doce columnas anchas de precipitacion mensual.
MONTH_COLUMNS = tuple(f"month_{month:02d}" for month in range(1, 13))

#: Compresion por defecto de los derivados.
COMPRESSION = "zstd"
COMPRESSION_LEVEL = 9

#: Columnas de identidad de una celda que se conservan en la vista larga.
ID_COLUMNS = ("lat", "lon")


def to_long(
    frame: pd.DataFrame,
    *,
    month_columns: Sequence[str] = MONTH_COLUMNS,
    id_columns: Sequence[str] = ID_COLUMNS,
    var_name: str = "month",
    value_name: str = "value",
) -> pd.DataFrame:
    """Pasa las columnas ``month_*`` a formato largo (``cell_id, month, value``).

    ``cell_id`` es el indice de la fila (0..n-1) y se conserva junto a ``lat``
    y ``lon`` para poder volver a la tabla ancha. El mes se guarda como entero
    (1..12), no como el nombre de la columna.
    """
    missing = [column for column in month_columns if column not in frame.columns]
    if missing:
        raise KeyError(f"faltan columnas mensuales: {missing}")

    wide = frame.copy()
    if "cell_id" not in wide.columns:
        wide.insert(0, "cell_id", np.arange(len(wide), dtype="int64"))
    identifiers = ["cell_id", *[column for column in id_columns if column in wide.columns and column != "cell_id"]]

    long = wide.melt(
        id_vars=identifiers,
        value_vars=list(month_columns),
        var_name=var_name,
        value_name=value_name,
    )
    long[var_name] = long[var_name].str.removeprefix("month_").astype("int8")
    return long.sort_values(["cell_id", var_name], kind="stable", ignore_index=True)


def write_parquet(
    frame: pd.DataFrame,
    path: Path | str,
    *,
    compression: str = COMPRESSION,
    compression_level: int = COMPRESSION_LEVEL,
) -> int:
    """Escribe un DataFrame en Parquet (atomico) y devuelve los bytes en disco.

    El fichero se escribe como ``.part`` y se renombra: una entrada esta
    entera o no esta, igual que la cache de ventanas.
    """
    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    partial = target.with_name(target.name + ".part")
    frame.to_parquet(
        partial,
        engine="pyarrow",
        compression=compression,
        compression_level=compression_level,
        index=False,
    )
    os.replace(partial, target)
    return target.stat().st_size


def migrate(csv_path: Path | str, parquet_path: Path | str, *, long_path: Path | str | None = None) -> dict[str, int]:
    """Migra un CSV a Parquet y, si se pide, escribe tambien su vista larga."""
    source = Path(csv_path)
    frame = pd.read_csv(source)
    result = {
        "rows": len(frame),
        "columns": len(frame.columns),
        "csv_bytes": source.stat().st_size,
        "parquet_bytes": write_parquet(frame, parquet_path),
    }
    if long_path is not None:
        long = to_long(frame)
        result["long_rows"] = len(long)
        result["long_bytes"] = write_parquet(long, long_path)
    return result


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="python -m mal_data_climate.data.parquet",
        description="Migra un derivado CSV a Parquet con ZSTD.",
    )
    parser.add_argument("csv", type=Path, help="CSV de entrada")
    parser.add_argument("parquet", type=Path, help="Parquet de salida")
    parser.add_argument("--long", type=Path, default=None, help="Parquet adicional con month_* en formato largo")
    args = parser.parse_args(argv)

    result = migrate(args.csv, args.parquet, long_path=args.long)
    ratio = result["csv_bytes"] / result["parquet_bytes"] if result["parquet_bytes"] else 0.0
    print(f"{args.csv} -> {args.parquet}")
    print(f"  {result['rows']} filas x {result['columns']} columnas")
    print(f"  {result['csv_bytes']:,} B CSV -> {result['parquet_bytes']:,} B Parquet ({ratio:.1f}x)")
    if args.long is not None:
        print(f"  largo: {args.long} ({result['long_rows']:,} filas, {result['long_bytes']:,} B)")
    return 0


if __name__ == "__main__":  # pragma: no cover
    sys.exit(main())
