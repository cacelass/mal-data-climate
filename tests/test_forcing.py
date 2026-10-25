"""Tests de forcing interanual con dimension de miembro (GLOBAL-009)."""

from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd
import pyarrow.parquet as pq

from mal_data_climate.data import forcing
from mal_data_climate.data.forcing import (
    build_forcing_interannual,
    read_forcing_parquet,
    reconstruct_member,
    write_forcing_parquet,
)
from mal_data_climate.data.parquet import write_parquet


def _make_synthetic_ensemble(n_members: int = 4, n_months: int = 12, n_lat: int = 3, n_lon: int = 4, seed: int = 123):
    rng = np.random.default_rng(seed)
    # generar con estructura espacial coherente
    base = rng.normal(loc=50.0, scale=2.0, size=(n_lat, n_lon))
    # suavizar un poco
    ensemble = np.zeros((n_members, n_months, n_lat, n_lon))
    for i in range(n_members):
        year_effect = rng.normal(loc=0.0, scale=5.0)
        member_pattern = base * (1.0 + rng.normal(0.0, 0.1))
        for m in range(n_months):
            ensemble[i, m] = member_pattern + year_effect + rng.normal(0.0, 1.0, size=(n_lat, n_lon)) + i * 3.0
    return ensemble


def test_esquema_contiene_member_id_y_enso_phase_y_coinciden_con_anos_analog():
    ensemble = _make_synthetic_ensemble(n_members=3)
    member_ids = [1982, 1997, 2015]
    enso_phases = ["el_nino", "el_nino", "neutro"]
    df = build_forcing_interannual(
        ensemble,
        member_ids=member_ids,
        enso_phase_by_member=enso_phases,
        grid_shape=(3, 4),
    )
    assert "member_id" in df.columns
    assert "enso_phase" in df.columns
    # todos los ids presentes
    assert set(df["member_id"].unique()) == set(member_ids)
    # fase asociada correcta
    for mid, phase in zip(member_ids, enso_phases):
        assert set(df[df["member_id"] == mid]["enso_phase"].unique()) == {phase}


def test_reconstruct_member_devuelve_campo_original_celda_a_celda_y_miembros_distintos():
    ensemble = _make_synthetic_ensemble(n_members=2, n_months=12, n_lat=2, n_lon=3, seed=7)
    member_ids = [2000, 2001]
    df = build_forcing_interannual(
        ensemble,
        member_ids=member_ids,
        enso_phase_by_member=["neutro", "la_nina"],
        grid_shape=(2, 3),
    )
    # reconstruir miembro 0
    rec0 = reconstruct_member(df, member_ids[0])
    # comparar con ensemble original: shape (n_months, n_lat*n_lon)
    orig0 = ensemble[0].reshape(12, 2 * 3)
    max_diff0 = float(np.max(np.abs(rec0 - orig0)))
    assert max_diff0 == 0.0

    rec1 = reconstruct_member(df, member_ids[1])
    orig1 = ensemble[1].reshape(12, 2 * 3)
    max_diff1 = float(np.max(np.abs(rec1 - orig1)))
    assert max_diff1 == 0.0

    # miembros distintos
    assert not np.allclose(rec0, rec1)
    # correlacion espacial alta intra-miembro: correlacion entre celdas a lo largo de meses alta
    c0 = rec0 - rec0.mean(axis=0)
    corr = (c0.T @ c0) / (np.sqrt((c0 ** 2).sum(axis=0))[:, None] * np.sqrt((c0 ** 2).sum(axis=0))[None, :] + 1e-18)
    offdiag = corr[~np.eye(corr.shape[0], dtype=bool)]
    assert float(np.mean(offdiag)) > 0.01  # coherente intra-miembro


def test_tamano_lineal_con_numero_de_miembros_ratio_entre_17_y_23(tmp_path: Path):
    n_lat, n_lon, n_months = 4, 5, 12
    n_cells = n_lat * n_lon
    # AOI de referencia pequeño pero realista
    ensemble_n = _make_synthetic_ensemble(n_members=10, n_months=n_months, n_lat=n_lat, n_lon=n_lon, seed=1)
    ensemble_2n = _make_synthetic_ensemble(n_members=20, n_months=n_months, n_lat=n_lat, n_lon=n_lon, seed=2)
    member_ids_n = list(range(100, 110))
    member_ids_2n = list(range(100, 120))
    df_n = build_forcing_interannual(
        ensemble_n,
        member_ids=member_ids_n,
        enso_phase_by_member=["neutro"] * 10,
        grid_shape=(n_lat, n_lon),
    )
    df_2n = build_forcing_interannual(
        ensemble_2n,
        member_ids=member_ids_2n,
        enso_phase_by_member=["neutro"] * 20,
        grid_shape=(n_lat, n_lon),
    )
    path_n = tmp_path / "forcing_n.parquet"
    path_2n = tmp_path / "forcing_2n.parquet"
    bytes_n = write_forcing_parquet(df_n, path_n)
    bytes_2n = write_forcing_parquet(df_2n, path_2n)
    ratio = bytes_2n / bytes_n if bytes_n > 0 else 0
    # debe crecer ~lineal
    assert 1.7 <= ratio <= 2.3
    # reportar bytes reales
    print(f"BYTES_N={bytes_n} BYTES_2N={bytes_2n} RATIO={ratio}")


def test_roundtrip_write_read_preserva_valores_y_esquema_zstd(tmp_path: Path):
    ensemble = _make_synthetic_ensemble(n_members=3)
    member_ids = [1983, 1998, 2016]
    df = build_forcing_interannual(
        ensemble,
        member_ids=member_ids,
        enso_phase_by_member=["el_nino", "la_nina", "neutro"],
        grid_shape=(3, 4),
    )
    path = tmp_path / "forcing.parquet"
    write_forcing_parquet(df, path)
    # leer
    df_read = read_forcing_parquet(path)
    assert list(df_read.columns) == list(df.columns)
    # valores preservados
    assert len(df_read) == len(df)
    pd.testing.assert_frame_equal(df.sort_index(axis=1), df_read.sort_index(axis=1))
    # compresion ZSTD
    pf = pq.ParquetFile(path)
    # inspeccionar metadata
    found_zstd = False
    for rg in range(pf.num_row_groups):
        rg_meta = pf.metadata.row_group(rg)
        for c in range(rg_meta.num_columns):
            col_meta = rg_meta.column(c)
            comp = col_meta.compression
            if comp and "ZSTD" in str(comp).upper():
                found_zstd = True
                break
        if found_zstd:
            break
    assert found_zstd
