"""Tests de los derivados en Parquet con ZSTD y de la vista larga (GLOBAL-008)."""

from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd
import pyarrow.parquet as pq
import pytest

from mal_data_climate.data import parquet as parquet_module


def _tabla_ancha() -> pd.DataFrame:
    """Tabla sintetica con la forma de `ghana_cells` (lat, lon, month_*, derivadas)."""
    rng = np.random.RandomState(8)
    data: dict[str, object] = {
        "lat": np.linspace(4.5, 11.5, 8),
        "lon": np.linspace(-3.5, 1.5, 8),
    }
    for month, column in enumerate(parquet_module.MONTH_COLUMNS, start=1):
        values = rng.rand(8) * 100
        values[month % 4 == 0] = np.nan
        data[column] = values
    data["precip_anual_mm"] = rng.rand(8) * 2000
    data["is_sink"] = (rng.rand(8) > 0.5).astype("int8")
    return pd.DataFrame(data)


def test_write_parquet_usa_zstd_y_conserva_los_valores(tmp_path: Path) -> None:
    frame = _tabla_ancha()
    target = tmp_path / "cells.parquet"

    written = parquet_module.write_parquet(frame, target)

    assert written == target.stat().st_size
    assert target.exists()
    metadata = pq.ParquetFile(target).metadata
    assert metadata is not None
    compressions = {metadata.row_group(0).column(i).compression for i in range(metadata.num_columns)}
    assert compressions == {"ZSTD"}
    pd.testing.assert_frame_equal(pd.read_parquet(target), frame)


def test_to_long_conserva_las_doce_columnas_mensuales() -> None:
    frame = _tabla_ancha()

    long = parquet_module.to_long(frame)

    assert list(long.columns) == ["cell_id", "lat", "lon", "month", "value"]
    assert len(long) == len(frame) * 12
    assert sorted(long["month"].unique().tolist()) == list(range(1, 13))
    assert long["cell_id"].nunique() == len(frame)

    back = long.pivot(index="cell_id", columns="month", values="value")
    for month, column in enumerate(parquet_module.MONTH_COLUMNS, start=1):
        np.testing.assert_allclose(back[month].to_numpy(), frame[column].to_numpy(), equal_nan=True)


def test_to_long_exige_las_columnas_mensuales() -> None:
    with pytest.raises(KeyError, match="month"):
        parquet_module.to_long(pd.DataFrame({"lat": [1.0], "lon": [2.0]}))


def test_cli_migra_csv_a_parquet_y_a_largo(tmp_path: Path) -> None:
    frame = _tabla_ancha()
    source = tmp_path / "cells.csv"
    target = tmp_path / "cells.parquet"
    long_target = tmp_path / "cells_long.parquet"
    frame.to_csv(source, index=False)

    assert parquet_module.main([str(source), str(target), "--long", str(long_target)]) == 0

    pd.testing.assert_frame_equal(pd.read_parquet(target), pd.read_csv(source), check_dtype=False)
    long = pd.read_parquet(long_target)
    assert len(long) == len(frame) * 12
    assert list(long.columns) == ["cell_id", "lat", "lon", "month", "value"]
