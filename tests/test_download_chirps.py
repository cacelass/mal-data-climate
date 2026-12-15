"""Tests de CHIRPS: URLs, NetCDF y tablas (offline salvo los marcados)."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Callable

import numpy as np
import pandas as pd
import pytest
import xarray as xr

from mal_data_climate.data.download import base as base_module
from mal_data_climate.data.download import chirps as chirps_module
from mal_data_climate.data.download.base import AOI_GHANA, sha256_file
from mal_data_climate.data.download.chirps import (
    CHIRPS_ATTRIBUTION,
    CHIRPS_DAILY_UNITS,
    CHIRPS_LICENSE,
    CHIRPS_MONTHLY_UNITS,
    CHIRPS_NODATA,
    MonthCache,
    chirps_cell_table,
    chirps_daily_url,
    chirps_monthly_mm_per_day,
    chirps_monthly_url,
    chirps_regional_series,
    download_chirps_daily,
    download_chirps_monthly,
    read_chirps_monthly,
    read_chirps_window,
)
from mal_data_climate.data.download.cli import main


def _make_dataset(n_times: int = 24, n_rows: int = 3, n_cols: int = 4) -> xr.Dataset:
    """NetCDF sintetico con la misma estructura que escribe la descarga."""
    rng = np.random.default_rng(0)
    values = rng.uniform(1.0, 10.0, size=(n_times, n_rows, n_cols)).astype("float32")
    values[0, 0, 0] = np.nan
    times = np.array([np.datetime64(f"{2020 + i // 12:04d}-{i % 12 + 1:02d}-01") for i in range(n_times)])
    dataset = xr.Dataset(
        {"precip": (("time", "lat", "lon"), values)},
        coords={
            "time": times,
            "lat": np.array([11.475, 11.425, 11.375]),
            "lon": np.array([-3.475, -3.425, -3.375, -3.325]),
        },
        attrs={"Conventions": "CF-1.8", "units": CHIRPS_MONTHLY_UNITS},
    )
    dataset["precip"].attrs["units"] = CHIRPS_MONTHLY_UNITS
    return dataset


# ─────────────────────────────────────────────────────────────────────────────
#  URLs
# ─────────────────────────────────────────────────────────────────────────────
# Ruta vigente CHIRPS/v2.0: la historica CHIRPS-2.0 responde 404 (verificado 2026-12-15, DATA-011).
def test_chirps_monthly_url() -> None:
    url = chirps_monthly_url(1981, 1)
    assert url == "https://data.chc.ucsb.edu/products/CHIRPS/v2.0/global_monthly/cogs/chirps-v2.0.1981.01.cog"


def test_chirps_daily_url() -> None:
    url = chirps_daily_url(2024, 12, 31)
    assert url == "https://data.chc.ucsb.edu/products/CHIRPS/v2.0/global_daily/cogs/p05/2024/chirps-v2.0.2024.12.31.cog"


def test_chirps_nodata_is_minus_9999() -> None:
    assert CHIRPS_NODATA == -9999.0


# ─────────────────────────────────────────────────────────────────────────────
#  NetCDF y tablas
# ─────────────────────────────────────────────────────────────────────────────
def test_read_chirps_monthly_roundtrip(tmp_path: Path) -> None:
    path = tmp_path / "chirps.nc"
    _make_dataset().to_netcdf(path, format="NETCDF4", engine="netcdf4")

    dataset = read_chirps_monthly(path)
    assert dataset.sizes["time"] == 24
    assert dataset.sizes["lat"] == 3
    assert dataset.sizes["lon"] == 4
    assert dataset.attrs["Conventions"] == "CF-1.8"
    assert dataset["precip"].attrs["units"] == CHIRPS_MONTHLY_UNITS
    assert np.isnan(dataset["precip"].values[0, 0, 0])


def test_chirps_cell_table_columns_and_rows() -> None:
    dataset = _make_dataset()
    table = chirps_cell_table(dataset)

    assert list(table.columns) == ["lon", "lat", "month", "precip_mean_mm", "precip_min_mm", "precip_max_mm", "precip_std_mm", "precip_mean_mm_per_day", "n_years"]
    # 12 meses x 12 celdas
    assert len(table) == 12 * 12
    assert sorted(table["month"].unique()) == list(range(1, 13))
    assert table["n_years"].max() == 2


def test_chirps_cell_table_ignores_nan() -> None:
    dataset = _make_dataset(n_times=24)
    table = chirps_cell_table(dataset)
    first = table[(table["month"] == 1) & (table["lat"] == 11.475) & (table["lon"] == -3.475)]
    assert len(first) == 1
    # el primer mes de la celda (0,0) tiene un NaN en 2020 -> un año menos
    assert first.iloc[0]["n_years"] == 1


def test_chirps_regional_series() -> None:
    dataset = _make_dataset()
    series = chirps_regional_series(dataset)

    assert list(series.columns) == ["year", "month", "precip_mm", "precip_mm_per_day", "p10_mm", "p50_mm", "p90_mm", "n_cells"]
    assert len(series) == 24
    assert series.iloc[0]["year"] == 2020
    assert series.iloc[0]["month"] == 1
    assert series.iloc[0]["n_cells"] == 11
    assert series["p10_mm"].iloc[0] <= series["p50_mm"].iloc[0] <= series["p90_mm"].iloc[0]


def test_chirps_regional_series_is_a_dataframe() -> None:
    assert isinstance(chirps_regional_series(_make_dataset()), pd.DataFrame)


# ─────────────────────────────────────────────────────────────────────────────
#  Unidades: el mensual es la acumulacion del mes, no la media diaria
# ─────────────────────────────────────────────────────────────────────────────
def test_chirps_monthly_mm_per_day_divides_by_the_days_of_each_month() -> None:
    """El helper divide por 28/29/30/31 dias segun el mes."""
    times = np.array(
        [
            np.datetime64("2024-02-01"),  # bisiesto: 29 dias
            np.datetime64("2023-02-01"),  # no bisiesto: 28 dias
            np.datetime64("2023-04-01"),  # 30 dias
            np.datetime64("2023-01-01"),  # 31 dias
        ]
    )
    values = np.array([[[29.0]], [[28.0]], [[30.0]], [[31.0]]], dtype="float32")
    dataset = xr.Dataset(
        {"precip": (("time", "lat", "lon"), values)},
        coords={"time": times, "lat": [5.5], "lon": [-0.2]},
    )

    per_day = chirps_monthly_mm_per_day(dataset)

    assert np.allclose(per_day.values.ravel(), [1.0, 1.0, 1.0, 1.0])
    assert per_day.dims == ("time", "lat", "lon")


def test_chirps_monthly_mm_per_day_keeps_nan() -> None:
    """Las celdas sin dato siguen sin dato tras la conversion."""
    dataset = _make_dataset(n_times=2)
    dataset["precip"].values[0, 0, 0] = np.nan

    per_day = chirps_monthly_mm_per_day(dataset)

    assert np.isnan(per_day.values[0, 0, 0])
    assert not np.isnan(per_day.values[1, 0, 0])


def test_chirps_monthly_is_the_accumulated_total_not_the_daily_mean() -> None:
    """La convencion del mensual: el valor es la SUMA del mes (en mm).

    Si alguien vuelve a guardar la media diaria en el mensual, este test
    falla: la tasa diaria pasaria a ser el propio valor del mes.
    """
    times = np.array([np.datetime64("2023-01-01"), np.datetime64("2023-06-01"), np.datetime64("2023-11-01")])
    # acumulados mensuales reales de una celda de Accra (mm): 10,28 / 184,94 / 87,32
    values = np.array([[[10.28]], [[184.94]], [[87.32]]], dtype="float32")
    dataset = xr.Dataset(
        {"precip": (("time", "lat", "lon"), values)},
        coords={"time": times, "lat": [5.525], "lon": [-0.225]},
        attrs={"units": CHIRPS_MONTHLY_UNITS},
    )

    series = chirps_regional_series(dataset)

    # el total mensual se conserva tal cual
    assert np.allclose(series["precip_mm"].values, [10.28, 184.94, 87.32])
    # y la tasa diaria es el total partido por los dias del mes
    assert np.allclose(series["precip_mm_per_day"].values, [10.28 / 31, 184.94 / 30, 87.32 / 30])
    # el mensual NO es la media diaria: multiplicar por los dias devuelve el total
    assert not np.allclose(series["precip_mm"].values, series["precip_mm_per_day"].values)


def test_download_chirps_monthly_writes_the_monthly_accumulation_units(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    """El NetCDF mensual se escribe en mm (acumulacion), no en mm/dia."""
    calls: list[str] = []
    monkeypatch.setattr(chirps_module, "read_chirps_window", _fake_reader(calls))
    monkeypatch.setattr(chirps_module, "write_manifest_entry", lambda *args, **kwargs: tmp_path / "manifest.json")
    out = tmp_path / "chirps.nc"

    download_chirps_monthly([2023], AOI_GHANA.bbox, out, workers=1, months=[1, 2], cache_dir=tmp_path / "cache")

    dataset = read_chirps_monthly(out)
    assert dataset["precip"].attrs["units"] == "mm"
    assert CHIRPS_MONTHLY_UNITS == "mm"
    assert CHIRPS_DAILY_UNITS == "mm/day"
    assert "acumul" in dataset.attrs["comment"].lower()
    # el valor del mes es el acumulado, no la media diaria
    assert np.nanmax(dataset["precip"].values) > 1.0
    assert np.nanmax(chirps_monthly_mm_per_day(dataset).values) < np.nanmax(dataset["precip"].values)


# ─────────────────────────────────────────────────────────────────────────────
#  Cache reanudable (offline)
# ─────────────────────────────────────────────────────────────────────────────
def _fake_reader(calls: list[str]) -> Callable[[str, tuple[float, float, float, float]], np.ndarray]:
    """Lector de ventana falso que cuenta las llamadas al servidor."""

    def reader(url: str, bbox: tuple[float, float, float, float]) -> np.ndarray:
        calls.append(url)
        return np.full((140, 100), 1.5, dtype="float32")

    return reader


def test_chirps_cache_avoids_a_second_download(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    """Con el .npy del mes en el cache no se vuelve a pedir al servidor."""
    calls: list[str] = []
    monkeypatch.setattr(chirps_module, "read_chirps_window", _fake_reader(calls))
    cache = tmp_path / "cache"

    download_chirps_monthly([1981], AOI_GHANA.bbox, tmp_path / "a.nc", workers=2, months=[1, 2], cache_dir=cache)
    assert len(calls) == 2
    assert (cache / "chirps_monthly_1981_01.npy").exists()
    assert (cache / "chirps_monthly_1981_02.npy").exists()

    # Segundo fichero de salida: los meses vienen del cache, no del servidor.
    download_chirps_monthly([1981], AOI_GHANA.bbox, tmp_path / "b.nc", workers=2, months=[1, 2], cache_dir=cache)
    assert len(calls) == 2


def test_chirps_cache_write_is_atomic(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    """La escritura del .npy es atomica: no queda ningun .part."""
    calls: list[str] = []
    monkeypatch.setattr(chirps_module, "read_chirps_window", _fake_reader(calls))
    cache = tmp_path / "cache"

    download_chirps_monthly([1981], AOI_GHANA.bbox, tmp_path / "a.nc", workers=1, months=[3], cache_dir=cache)

    stored = cache / "chirps_monthly_1981_03.npy"
    assert stored.exists()
    assert list(cache.glob("*.part")) == []
    values = np.load(stored)
    assert values.shape == (140, 100)
    assert values.dtype == np.float32


def test_chirps_resumes_after_a_failure(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    """Si el proceso se corta, al reejecutarlo no repite los meses ya bajados."""
    calls: list[str] = []

    def failing(url: str, bbox: tuple[float, float, float, float]) -> np.ndarray:
        calls.append(url)
        if len(calls) > 1:
            raise RuntimeError("se corto la conexion")
        return np.full((140, 100), 1.5, dtype="float32")

    monkeypatch.setattr(chirps_module, "read_chirps_window", failing)
    cache = tmp_path / "cache"

    with pytest.raises(RuntimeError, match="se corto la conexion"):
        download_chirps_monthly([1981], AOI_GHANA.bbox, tmp_path / "a.nc", workers=1, months=[1, 2], cache_dir=cache)

    assert (cache / "chirps_monthly_1981_01.npy").exists()

    calls.clear()
    monkeypatch.setattr(chirps_module, "read_chirps_window", _fake_reader(calls))
    download_chirps_monthly([1981], AOI_GHANA.bbox, tmp_path / "a.nc", workers=1, months=[1, 2], cache_dir=cache)

    assert len(calls) == 1  # solo se vuelve a pedir el mes que faltaba


def test_chirps_force_ignores_the_cache(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    """--force invalida el cache: se vuelve a pedir todo al servidor."""
    calls: list[str] = []
    monkeypatch.setattr(chirps_module, "read_chirps_window", _fake_reader(calls))
    cache = tmp_path / "cache"
    out = tmp_path / "a.nc"

    download_chirps_monthly([1981], AOI_GHANA.bbox, out, workers=1, months=[1], cache_dir=cache)
    assert len(calls) == 1

    download_chirps_monthly([1981], AOI_GHANA.bbox, out, workers=1, months=[1], cache_dir=cache, force=True)
    assert len(calls) == 2


def test_chirps_without_cache_reads_the_server(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    calls: list[str] = []
    monkeypatch.setattr(chirps_module, "read_chirps_window", _fake_reader(calls))
    cache = tmp_path / "cache"

    download_chirps_monthly([1981], AOI_GHANA.bbox, tmp_path / "a.nc", workers=1, months=[1], cache_dir=cache)
    download_chirps_monthly([1981], AOI_GHANA.bbox, tmp_path / "b.nc", workers=1, months=[1], cache_dir=cache, use_cache=False)

    assert len(calls) == 2


def test_month_cache_discards_another_aoi(tmp_path: Path) -> None:
    """El cache es de un AOI: si cambia, los meses de antes no valen."""
    cache = MonthCache(tmp_path / "cache", AOI_GHANA.bbox)
    cache.prepare()
    cache.save(1981, 1, np.ones((140, 100), dtype="float32"))
    assert cache.load(1981, 1) is not None

    other = MonthCache(tmp_path / "cache", (0.0, 0.0, 1.0, 1.0))
    other.prepare()

    assert other.load(1981, 1) is None
    assert not (tmp_path / "cache" / "chirps_monthly_1981_01.npy").exists()


def test_cli_force_invalidates_the_chirps_cache(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    """--force no solo rehace el NetCDF: invalida tambien el cache de los meses."""
    calls: list[str] = []
    monkeypatch.setattr(chirps_module, "read_chirps_window", _fake_reader(calls))
    monkeypatch.setattr(chirps_module, "default_cache_dir", lambda: tmp_path / "cache")
    monkeypatch.setattr(chirps_module, "write_manifest_entry", lambda *args, **kwargs: tmp_path / "manifest.json")
    out = tmp_path / "chirps.nc"
    args = ["--materialize", "--dataset", "chirps", "--years", "1981", "--months", "1", "--out", str(out), "--workers", "1"]

    assert main(args) == 0
    assert len(calls) == 1

    assert main([*args, "--force"]) == 0
    assert len(calls) == 2


# ─────────────────────────────────────────────────────────────────────────────
#  Diario: manifiesto y CLI (offline)
# ─────────────────────────────────────────────────────────────────────────────
def test_download_chirps_daily_writes_the_manifest_entry(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    """El NetCDF diario queda registrado en el manifiesto: sha256, licencia y fecha."""
    calls: list[str] = []
    monkeypatch.setattr(chirps_module, "read_chirps_window", _fake_reader(calls))
    monkeypatch.setattr(base_module, "manifest_path", lambda: tmp_path / "manifest.json")
    out = tmp_path / "ghana_chirps_daily_2023_2024.nc"

    download_chirps_daily([2023], AOI_GHANA.bbox, out, workers=1, months=[1])

    entry = json.loads((tmp_path / "manifest.json").read_text(encoding="utf-8"))["chirps_daily"]
    assert entry["sha256"] == sha256_file(out)
    assert entry["license"] == CHIRPS_LICENSE
    assert entry["attribution"] == CHIRPS_ATTRIBUTION
    assert entry["retrieved_at"]
    assert entry["bbox"] == list(AOI_GHANA.bbox)


def test_download_chirps_daily_on_disk_registers_the_manifest_without_downloading(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    """Si el NetCDF ya esta en disco, su entrada del manifiesto se regenera sin bajar nada."""
    calls: list[str] = []
    monkeypatch.setattr(chirps_module, "read_chirps_window", _fake_reader(calls))
    monkeypatch.setattr(base_module, "manifest_path", lambda: tmp_path / "manifest.json")
    out = tmp_path / "ghana_chirps_daily_2023_2024.nc"
    out.write_bytes(b"netcdf de mentira")

    download_chirps_daily([2023], AOI_GHANA.bbox, out, workers=1, months=[1, 2])

    assert calls == []  # no se ha pedido nada al servidor
    entry = json.loads((tmp_path / "manifest.json").read_text(encoding="utf-8"))["chirps_daily"]
    assert entry["sha256"] == sha256_file(out)
    assert entry["bytes"] == out.stat().st_size


def test_cli_list_mentions_the_daily_dataset(capsys: pytest.CaptureFixture[str]) -> None:
    assert main(["--list"]) == 0
    output = capsys.readouterr().out
    assert "ghana_chirps_daily_2023_2024.nc" in output


def test_cli_daily_dataset_uses_its_own_default_years(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    """--dataset chirps_daily baja 2023-2024 por defecto (no 1981-2024 como el mensual)."""
    captured: dict[str, Any] = {}

    def fake_daily(years, bbox, out_path, workers, *, months=(), force=False, progress=print):
        captured["years"] = list(years)
        captured["out"] = Path(out_path)
        return Path(out_path)

    monkeypatch.setattr(chirps_module, "download_chirps_daily", fake_daily)
    out = tmp_path / "daily.nc"

    assert main(["--materialize", "--dataset", "chirps_daily", "--out", str(out)]) == 0
    assert captured["years"] == [2023, 2024]


# ─────────────────────────────────────────────────────────────────────────────
#  Integracion (requiere red) — no corre en `make test`
# ─────────────────────────────────────────────────────────────────────────────
@pytest.mark.integration
def test_download_chirps_monthly_real(tmp_path: Path) -> None:
    """Un mes real de CHIRPS: la ventana del AOI son 140x100 y no hay -9999 en Ghana."""
    bbox = (-3.5, 4.5, 1.5, 11.5)
    out = tmp_path / "chirps_1981_01.nc"

    download_chirps_monthly([1981], bbox, out, workers=4, months=[1], cache_dir=tmp_path / "cache")

    dataset = read_chirps_monthly(out)
    assert dataset.sizes["time"] == 1
    assert dataset.sizes["lat"] == 140
    assert dataset.sizes["lon"] == 100
    values = dataset["precip"].values
    assert not np.isnan(values).all()
    assert np.nanmax(values) < 500.0  # mm acumulados en el mes
    assert dataset["precip"].attrs["units"] == "mm"


@pytest.mark.integration
def test_read_chirps_window_real() -> None:
    data = read_chirps_window(chirps_monthly_url(1981, 1), (-3.5, 4.5, 1.5, 11.5))
    assert data.shape == (140, 100)
    assert not np.isnan(data).all()
