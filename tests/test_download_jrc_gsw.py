"""Tests del JRC Global Surface Water (offline salvo los marcados)."""

from __future__ import annotations

from pathlib import Path

import numpy as np
import pytest
import rasterio
from rasterio.transform import from_origin

from mal_data_climate.data.download import jrc_gsw as gsw_module
from mal_data_climate.data.download.base import Grid, StacItem
from mal_data_climate.data.download.jrc_gsw import GSW_NODATA, GSW_PRODUCTS, download_jrc_gsw, gsw_to_grid


def _write_gsw(path: Path, values: np.ndarray, transform: object) -> Path:
    with rasterio.open(
        path,
        "w",
        driver="GTiff",
        width=values.shape[1],
        height=values.shape[0],
        count=1,
        dtype="uint8",
        crs="EPSG:4326",
        transform=transform,
        nodata=GSW_NODATA,
    ) as raster:
        raster.write(values, 1)
    return path


def test_gsw_products() -> None:
    assert "occurrence" in GSW_PRODUCTS
    assert set(GSW_PRODUCTS) == {"occurrence", "change", "extent", "recurrence", "seasonality", "transitions"}


def test_gsw_nodata_value() -> None:
    assert GSW_NODATA == 255


def test_gsw_to_grid_takes_the_maximum(tmp_path: Path) -> None:
    """La ocurrencia se agrega con el maximo, no con la media."""
    grid = Grid(resolution=1.0, bbox=(0.0, 0.0, 2.0, 2.0))
    values = np.array([[10, 20], [30, 40]], dtype="uint8")
    path = _write_gsw(tmp_path / "gsw.tif", values, from_origin(0.0, 2.0, 1.0, 1.0))

    result = gsw_to_grid(path, grid)
    assert result.shape == (2, 2)
    assert result[0, 0] == pytest.approx(10.0)
    assert result[1, 1] == pytest.approx(40.0)


def test_gsw_to_grid_ignores_nodata(tmp_path: Path) -> None:
    grid = Grid(resolution=1.0, bbox=(0.0, 0.0, 2.0, 2.0))
    values = np.full((4, 4), GSW_NODATA, dtype="uint8")
    values[0:2, 2:4] = [[10, 20], [30, 40]]
    values[2:4, 0:2] = [[1, 2], [3, 4]]
    path = _write_gsw(tmp_path / "gsw.tif", values, from_origin(0.0, 2.0, 0.5, 0.5))

    result = gsw_to_grid(path, grid)
    assert result[0, 1] == pytest.approx(40.0)  # maximo ignorando el 255
    assert result[1, 0] == pytest.approx(4.0)  # maximo ignorando el 255
    assert np.isnan(result[0, 0])  # celda sin un solo dato


def test_gsw_to_grid_max_over_pixels(tmp_path: Path) -> None:
    """Dentro de una celda se queda con el valor maximo."""
    grid = Grid(resolution=1.0, bbox=(0.0, 0.0, 2.0, 2.0))
    values = np.array([[5, 60, 10, 20], [7, 9, 30, 40], [1, 2, 3, 4], [5, 6, 7, 8]], dtype="uint8")
    path = _write_gsw(tmp_path / "gsw.tif", values, from_origin(0.0, 2.0, 0.5, 0.5))

    result = gsw_to_grid(path, grid)
    assert result[0, 0] == pytest.approx(60.0)  # max(5, 60, 7, 9)
    assert result[1, 1] == pytest.approx(8.0)  # max(3, 4, 7, 8)


def test_download_jrc_gsw_skips_existing(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    def boom(*args: object, **kwargs: object) -> None:
        raise AssertionError("no deberia tocar la red")

    monkeypatch.setattr(gsw_module, "stac_items", boom)
    existing = tmp_path / "ghana_gsw_occurrence.tif"
    existing.write_bytes(b"ya esta")

    written = download_jrc_gsw((-3.5, 4.5, 1.5, 11.5), ["occurrence"], tmp_path, workers=1)
    assert written == [existing]


def test_download_jrc_gsw_signs_serially(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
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

    monkeypatch.setattr(gsw_module, "stac_items", lambda *args, **kwargs: items)
    monkeypatch.setattr(gsw_module, "sign_all", fake_sign_all)
    monkeypatch.setattr(gsw_module, "write_mosaic", fake_write_mosaic)
    monkeypatch.setattr(gsw_module, "write_manifest_entry", lambda *args, **kwargs: tmp_path / "manifest.json")

    written = download_jrc_gsw((-1.0, 0.0, 0.0, 1.0), ["occurrence"], tmp_path, workers=1)

    assert signed == ["https://blob.invalid/tile_1.tif"]
    assert captured["hrefs"] == ["https://blob.invalid/tile_1.tif?sig=abc"]
    assert written == [tmp_path / "ghana_gsw_occurrence.tif"]


@pytest.mark.integration
def test_download_jrc_gsw_occurrence_real(tmp_path: Path) -> None:
    """El mosaico real de ocurrencia del AOI de Ghana."""
    written = download_jrc_gsw((-3.5, 4.5, 1.5, 11.5), ["occurrence"], tmp_path, workers=4)
    assert len(written) == 1

    out = written[0]
    with rasterio.open(out) as raster:
        assert raster.crs.to_epsg() == 4326
        assert raster.dtypes[0] == "uint8"
        assert raster.width >= 20000
        window = rasterio.windows.Window(1000, 1000, 2000, 2000)
        data = raster.read(1, window=window)
    assert data.size > 0
    assert data.max() <= 100
