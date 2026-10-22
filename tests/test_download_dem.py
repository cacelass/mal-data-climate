"""Tests del DEM de Copernicus (offline salvo los marcados)."""

from __future__ import annotations

from pathlib import Path

import numpy as np
import pytest
import rasterio
from rasterio.transform import from_origin

from mal_data_climate.data.download import dem as dem_module
from mal_data_climate.data.download.base import Grid, StacItem
from mal_data_climate.data.download.dem import DEM_NODATA, dem_to_grid, download_dem


def _write_dem(path: Path, values: np.ndarray, transform: object, nodata: int = DEM_NODATA) -> Path:
    with rasterio.open(
        path,
        "w",
        driver="GTiff",
        width=values.shape[1],
        height=values.shape[0],
        count=1,
        dtype="int16",
        crs="EPSG:4326",
        transform=transform,
        nodata=nodata,
    ) as raster:
        raster.write(values, 1)
    return path


def test_dem_nodata_value() -> None:
    assert DEM_NODATA == -32768


def test_dem_to_grid_mean(tmp_path: Path) -> None:
    """Un DEM sintetico de 2x2 celdas se agrega a la rejilla."""
    grid = Grid(resolution=1.0, bbox=(0.0, 0.0, 2.0, 2.0))
    values = np.array([[100, 200], [300, 400]], dtype="int16")
    path = _write_dem(tmp_path / "dem.tif", values, from_origin(0.0, 2.0, 1.0, 1.0))

    result = dem_to_grid(path, grid)
    assert result.shape == (2, 2)
    assert result[0, 0] == pytest.approx(100.0)
    assert result[0, 1] == pytest.approx(200.0)
    assert result[1, 0] == pytest.approx(300.0)
    assert result[1, 1] == pytest.approx(400.0)


def test_dem_to_grid_ignores_nodata(tmp_path: Path) -> None:
    grid = Grid(resolution=1.0, bbox=(0.0, 0.0, 2.0, 2.0))
    values = np.full((4, 4), DEM_NODATA, dtype="int16")
    values[0:2, 2:4] = [[10, 20], [30, 40]]
    values[2:4, 0:2] = [[50, 60], [70, 80]]
    path = _write_dem(tmp_path / "dem.tif", values, from_origin(0.0, 2.0, 0.5, 0.5))

    result = dem_to_grid(path, grid)
    assert result[0, 1] == pytest.approx(25.0)  # media de 10, 20, 30 y 40
    assert result[1, 0] == pytest.approx(65.0)  # media de 50, 60, 70 y 80
    assert np.isnan(result[0, 0])  # celda sin un solo dato


def test_dem_to_grid_partial_cell(tmp_path: Path) -> None:
    """Una celda de la rejilla mas fina que el raster promedia lo que hay."""
    grid = Grid(resolution=0.5, bbox=(0.0, 0.0, 1.0, 1.0))
    values = np.array([[10, 20], [30, 40]], dtype="int16")
    path = _write_dem(tmp_path / "dem.tif", values, from_origin(0.0, 1.0, 0.5, 0.5))

    result = dem_to_grid(path, grid)
    assert result.shape == (2, 2)
    assert result[0, 0] == pytest.approx(10.0)
    assert result[1, 1] == pytest.approx(40.0)


def test_download_dem_skips_existing(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    """Si el mosaico ya existe no se vuelve a descargar."""

    def boom(*args: object, **kwargs: object) -> None:
        raise AssertionError("no deberia tocar la red")

    monkeypatch.setattr(dem_module, "stac_items", boom)
    existing = tmp_path / "dem.tif"
    existing.write_bytes(b"ya esta")

    assert download_dem((-1.0, 6.0, -0.5, 6.5), existing, workers=1) == existing


def test_download_dem_signs_serially(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    """Las URLs se firman en serie: en paralelo el endpoint de SAS devuelve 429."""
    items = [
        StacItem(
            item_id="tile_1",
            href="https://blob.invalid/tile_1.tif",
            transform=from_origin(-1.0, 1.0, 0.5, 0.5),
            width=2,
            height=2,
        )
    ]
    signed: list[str] = []
    captured: dict[str, object] = {}

    def fake_sign_all(hrefs: list[str]) -> list[str]:
        signed.extend(hrefs)
        return [f"{href}?sig=abc" for href in hrefs]

    def fake_write_mosaic(tiles: list[StacItem], bbox: object, out_path: object, **kwargs: object) -> Path:
        captured["hrefs"] = [tile.href for tile in tiles]
        return Path(str(out_path))

    monkeypatch.setattr(dem_module, "stac_items", lambda *args, **kwargs: items)
    monkeypatch.setattr(dem_module, "sign_all", fake_sign_all)
    monkeypatch.setattr(dem_module, "write_mosaic", fake_write_mosaic)
    monkeypatch.setattr(dem_module, "write_manifest_entry", lambda *args, **kwargs: tmp_path / "manifest.json")

    out = download_dem((-1.0, 0.0, 0.0, 1.0), tmp_path / "dem.tif", workers=1)

    assert signed == ["https://blob.invalid/tile_1.tif"]
    assert captured["hrefs"] == ["https://blob.invalid/tile_1.tif?sig=abc"]
    assert out == tmp_path / "dem.tif"


@pytest.mark.integration
def test_download_dem_real(tmp_path: Path) -> None:
    """Un DEM real sobre una caja pequeña de Ghana."""
    out = tmp_path / "dem_small.tif"
    download_dem((-1.0, 6.0, -0.5, 6.5), out, workers=4)

    assert out.exists()
    with rasterio.open(out) as raster:
        assert raster.crs.to_epsg() == 4326
        assert raster.dtypes[0] == "int16"
        assert raster.width > 1000
        data = raster.read(1)
    valid = data[data != DEM_NODATA]
    assert valid.size > 0
    assert valid.max() > 0
    assert valid.min() >= -1000  # nada por debajo del nivel del mar en Ghana
