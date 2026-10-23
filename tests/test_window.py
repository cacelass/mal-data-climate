"""Tests de lectura por ventana de COG remotos (GLOBAL-002)."""

from __future__ import annotations

import os
import threading
from functools import partial
from http.server import HTTPServer, SimpleHTTPRequestHandler
from pathlib import Path
from typing import Any, Iterator

import numpy as np
import pytest
import rasterio
from rasterio.transform import Affine, from_origin

from mal_data_climate.data import window as window_module
from mal_data_climate.data.download import cli as cli_module
from mal_data_climate.data.download import base as base_module
from mal_data_climate.data.download import chirps as chirps_module
from mal_data_climate.data.download import dem as dem_module
from mal_data_climate.data.download.base import StacItem
from mal_data_climate.data.regions import AOI
from mal_data_climate.data.window import cache_bytes, evict, purge_cache, read_cog_window, resolve_cache_dir
from mal_data_climate.utils import paths


class RangeHandler(SimpleHTTPRequestHandler):
    """Handler que sirve rangos HTTP (necesario para medir bytes de /vsicurl/)."""

    def __init__(self, *args: Any, served_bytes: list[int], **kwargs: Any) -> None:
        self.served_bytes = served_bytes
        super().__init__(*args, **kwargs)

    def log_message(self, *args: object, **kwargs: object) -> None:
        return  # silencioso

    def _file(self) -> tuple[str, int] | None:
        path = self.translate_path(self.path.split("?", 1)[0])
        if not os.path.isfile(path):
            self.send_error(404, "Not Found")
            return None
        return path, os.path.getsize(path)

    def do_HEAD(self) -> None:
        found = self._file()
        if found is None:
            return
        path, size = found
        self.send_response(200)
        self.send_header("Content-type", self.guess_type(path))
        self.send_header("Accept-Ranges", "bytes")
        self.send_header("Content-Length", str(size))
        self.end_headers()

    def do_GET(self) -> None:
        found = self._file()
        if found is None:
            return
        path, size = found
        start, end, status = 0, size - 1, 200
        range_header = self.headers.get("Range")
        if range_header and range_header.startswith("bytes="):
            spec = range_header.split("=", 1)[1].split(",", 1)[0]
            if "-" in spec:
                start_s, end_s = spec.split("-", 1)
                if start_s:
                    start = int(start_s)
                if end_s:
                    end = int(end_s)
                else:
                    end = size - 1
                end = min(end, size - 1)
                status = 206

        length = max(0, end - start + 1)
        self.send_response(status)
        self.send_header("Content-type", self.guess_type(path))
        self.send_header("Accept-Ranges", "bytes")
        self.send_header("Content-Length", str(length))
        if status == 206:
            self.send_header("Content-Range", f"bytes {start}-{end}/{size}")
        self.end_headers()

        remaining = length
        with open(path, "rb") as handle:
            handle.seek(start)
            while remaining > 0:
                chunk = handle.read(min(65536, remaining))
                if not chunk:
                    break
                self.wfile.write(chunk)
                self.served_bytes.append(len(chunk))
                remaining -= len(chunk)


@pytest.fixture
def range_server(tmp_path: Path) -> Iterator[tuple[str, list[int]]]:
    served: list[int] = []
    handler = partial(RangeHandler, served_bytes=served, directory=str(tmp_path))
    server = HTTPServer(("127.0.0.1", 0), handler)
    port = server.server_address[1]
    thread = threading.Thread(target=server.serve_forever)
    thread.daemon = True
    thread.start()
    try:
        yield f"http://127.0.0.1:{port}", served
    finally:
        server.shutdown()
        thread.join(timeout=2)


def _write_cog(
    path: Path,
    array: np.ndarray,
    transform: Affine,
    nodata: float | int | None = None,
) -> Path:
    """GeoTIFF teselado, como los COG reales (GDAL lee solo los bloques pedidos)."""
    path.parent.mkdir(parents=True, exist_ok=True)
    block = 64
    with rasterio.open(
        path,
        "w",
        driver="GTiff",
        width=array.shape[1],
        height=array.shape[0],
        count=1,
        dtype=array.dtype,
        crs="EPSG:4326",
        transform=transform,
        nodata=nodata,
        tiled=True,
        blockxsize=block,
        blockysize=block,
        compress="deflate",
    ) as raster:
        raster.write(array, 1)
    return path


def test_cache_dir_inside_repo_raises_valueerror() -> None:
    with pytest.raises(ValueError, match="repositorio"):
        resolve_cache_dir(paths.PROJECT_DIR / "cache")


def test_window_cache_respects_external_cache_dir_and_is_idempotent(tmp_path: Path, range_server: tuple[str, list[int]]) -> None:
    base_url, served = range_server
    cache_dir = tmp_path / "external_cache"
    array = np.random.RandomState(1).randint(-1000, 1000, size=(4000, 4000)).astype(np.int16)
    transform = from_origin(0.0, 40.0, 0.01, 0.01)
    cog = _write_cog(tmp_path / "big.tif", array, transform, nodata=-32768)
    href = f"{base_url}/big.tif"
    bbox = (1.0, 1.0, 2.0, 2.0)  # ventana 100x100
    served.clear()

    first = read_cog_window(href, bbox, cache_dir=cache_dir, product="dem")
    bytes_first = sum(served)
    assert first.array_bytes == first.array.nbytes
    assert bytes_first > 0
    served.clear()

    second = read_cog_window(href, bbox, cache_dir=cache_dir, product="dem")
    bytes_second = sum(served)
    assert bytes_second == 0
    assert second.cache_hit is True
    assert first.cache_hit is False
    np.testing.assert_array_equal(first.array, second.array)
    file_size = cog.stat().st_size
    assert bytes_first < file_size * 0.10
    assert bytes_first < first.array.nbytes * 5


def test_read_cog_window_matches_local_file(tmp_path: Path, range_server: tuple[str, list[int]]) -> None:
    base_url, _served = range_server
    cache_dir = tmp_path / "external_cache"
    array = np.random.RandomState(7).randint(-100, 1000, size=(2000, 2000)).astype(np.int16)
    transform = from_origin(-3.5, 11.5, 1 / 3600, 1 / 3600)
    cog = _write_cog(tmp_path / "dem.tif", array, transform, nodata=-32768)
    href = f"{base_url}/dem.tif"
    bbox = (-3.5, 4.5, -3.4, 4.6)
    with rasterio.open(cog) as source:
        local_window = base_module.bbox_window(source.transform, bbox)
        expected = source.read(1, window=local_window)

    result = read_cog_window(href, bbox, cache_dir=cache_dir, product="dem")
    np.testing.assert_array_equal(result.array, expected)


def test_load_dem_grid_matches_local_mosaic(tmp_path: Path, range_server: tuple[str, list[int]], monkeypatch: pytest.MonkeyPatch) -> None:
    base_url, _served = range_server
    cache_dir = tmp_path / "external_cache"
    bbox = (-3.5, 4.5, -2.5, 5.5)
    grid_res = 0.05
    # DOS tiles que cubren el bbox (como en la realidad: varios tiles por AOI)
    t1 = np.array([[100, 200], [300, 400]], dtype=np.int16)
    t2 = np.array([[500, 600], [700, 800]], dtype=np.int16)
    _write_cog(tmp_path / "tile1.tif", t1, from_origin(-4.0, 6.0, 0.5, 0.5), nodata=-32768)
    _write_cog(tmp_path / "tile2.tif", t2, from_origin(-3.0, 6.0, 0.5, 0.5), nodata=-32768)
    items = [
        StacItem("t1", f"{base_url}/tile1.tif", from_origin(-4.0, 6.0, 0.5, 0.5), 2, 2),
        StacItem("t2", f"{base_url}/tile2.tif", from_origin(-3.0, 6.0, 0.5, 0.5), 2, 2),
    ]
    monkeypatch.setattr(dem_module, "stac_items", lambda *args, **kwargs: items)
    monkeypatch.setattr(window_module, "sign_all", lambda hrefs: hrefs)
    aoi = AOI(slug="ghana", bbox=bbox)
    result = dem_module.load_dem_grid(aoi, cache_dir=cache_dir)
    expected_shape = (
        int(round((bbox[3] - bbox[1]) / grid_res)),
        int(round((bbox[2] - bbox[0]) / grid_res)),
    )
    assert result.shape == expected_shape
    assert np.isfinite(result).sum() >= 1


def test_chirps_monthly_nodata_is_minus_9999(tmp_path: Path, range_server: tuple[str, list[int]], monkeypatch: pytest.MonkeyPatch) -> None:
    base_url, _served = range_server
    cache_dir = tmp_path / "external_cache"
    values = np.array([[10.0, -9999.0], [20.0, 30.0]], dtype=np.float32)
    _write_cog(tmp_path / "chirps.tif", values, from_origin(-3.5, 5.0, 0.05, 0.05))
    href = f"{base_url}/chirps.tif"
    monkeypatch.setattr(chirps_module, "chirps_monthly_url", lambda year, month: href)
    aoi = AOI(slug="ghana", bbox=(-3.5, 4.9, -3.4, 5.0))
    dataset = chirps_module.load_chirps_monthly_window(aoi, [2020], [1], cache_dir=cache_dir)
    array = dataset["precip"].values
    assert np.isnan(array[0, 0, 1])
    assert array[0, 0, 0] == 10.0
    assert array[0, 1, 0] == 20.0
    assert array[0, 1, 1] == 30.0


@pytest.mark.skipif(not os.environ.get("MCLIMATE_NETWORK"), reason="requiere red (MCLIMATE_NETWORK)")
def test_chirps_monthly_real_window_matches_local_nc() -> None:
    local_nc = Path("data/raw/chirps/ghana_chirps_monthly_1981_2024.nc")
    if not local_nc.exists():
        pytest.skip("falta data/raw/chirps/ghana_chirps_monthly_1981_2024.nc")
    import xarray as xr

    aoi = AOI(slug="ghana", bbox=(-3.5, 4.5, 1.5, 11.5))  # AOI completo
    dataset = chirps_module.load_chirps_monthly_window(aoi, [2020], [6])
    remote = dataset["precip"].values[0]
    with xr.open_dataset(local_nc) as nc:
        local = nc["precip"].sel(time="2020-06-01").values
    assert remote.shape == local.shape
    np.testing.assert_array_almost_equal(remote, local, decimal=5)


def test_equal_offline_and_real_dem_via_local_server(tmp_path: Path, range_server: tuple[str, list[int]]) -> None:
    local_path = Path("data/raw/dem/ghana_dem_glo30.tif")
    if not local_path.exists():
        pytest.skip("falta data/raw/dem/ghana_dem_glo30.tif")
    base_url, _served = range_server
    cache_dir = tmp_path / "external_cache"
    # Enlazamos el fichero real en el directorio del servidor (sin copiar 900 MB).
    (tmp_path / "ghana_dem_glo30.tif").symlink_to(local_path.resolve())
    href = f"{base_url}/ghana_dem_glo30.tif"
    bbox = (-1.0, 5.0, -0.9, 5.1)
    with rasterio.open(local_path) as source:
        local_window = base_module.bbox_window(source.transform, bbox)
        expected = source.read(1, window=local_window)

    result = read_cog_window(href, bbox, cache_dir=cache_dir, product="dem")
    np.testing.assert_array_equal(result.array, expected)


def test_evict_borra_por_lru_hasta_caber_en_el_tope(tmp_path: Path) -> None:
    cache_dir = tmp_path / "external_cache"
    (cache_dir / "dem").mkdir(parents=True)
    old = cache_dir / "dem" / "viejo.npz"
    new = cache_dir / "dem" / "nuevo.npz"
    old.write_bytes(b"a" * 600)
    new.write_bytes(b"b" * 600)
    os.utime(old, (1_000, 1_000))
    os.utime(new, (2_000, 2_000))

    report = evict(cache_dir, max_gb=0.000001)  # 1.000 B

    assert report["before_bytes"] == 1_200
    assert report["after_bytes"] == 600
    assert report["evicted_files"] == 1
    assert not old.exists()
    assert new.exists()
    assert cache_bytes(cache_dir) == 600


def test_purge_cache_vacia_solo_la_cache(tmp_path: Path) -> None:
    cache_dir = tmp_path / "external_cache"
    (cache_dir / "dem").mkdir(parents=True)
    (cache_dir / "dem" / "ventana.npz").write_bytes(b"x" * 100)
    processed = tmp_path / "data" / "processed"
    processed.mkdir(parents=True, exist_ok=True)
    derivado = processed / "ghana_cells.parquet"
    derivado.write_bytes(b"derivado")

    report = purge_cache(cache_dir)

    assert report == {"files": 1, "bytes": 100}
    assert cache_bytes(cache_dir) == 0
    assert derivado.read_bytes() == b"derivado"


def test_storage_metrics_compara_paquete_con_aoi(tmp_path: Path) -> None:
    package = tmp_path / "paquete.npz"
    aoi = tmp_path / "aoi.tif"
    package.write_bytes(b"p" * 100)
    aoi.write_bytes(b"a" * 10_000)

    metrics = cli_module._storage_metrics(package, [aoi, tmp_path / "no-existe.tif"])

    assert metrics == {"package_bytes": 100, "aoi_bytes": 10_000}


def test_cli_no_materializa_por_defecto_y_el_flag_es_explicito() -> None:
    parser = cli_module.build_parser()

    por_defecto = parser.parse_args([])
    explicito = parser.parse_args(["--materialize", "--max-gb", "2"])

    assert por_defecto.materialize is False
    assert not hasattr(por_defecto, "no_materialize")
    assert explicito.materialize is True
    assert explicito.max_gb == 2.0
