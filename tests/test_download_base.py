"""Tests de la infraestructura de descarga (offline, sin red)."""

from __future__ import annotations

import json
import threading
import time
from pathlib import Path
from typing import Any

import numpy as np
import pytest
import rasterio
import requests
from rasterio.transform import from_origin

from mal_data_climate.data.download import base
from mal_data_climate.data.download import era5 as era5_module
from mal_data_climate.data.download.base import (
    AOI_GHANA,
    GRID_CHIRPS,
    BBox,
    Grid,
    StacItem,
    bbox_window,
    download_file,
    pc_sign,
    raster_to_grid,
    retry_call,
    sha256_file,
    sign_all,
    stac_items,
    write_manifest_entry,
    write_mosaic,
)
from mal_data_climate.data.download.cli import main, parse_bbox, parse_months, parse_years
from mal_data_climate.data.download.era5 import download_era5


class FakeResponse:
    """Respuesta HTTP minima para probar download_file sin red."""

    def __init__(self, payload: bytes = b"", status: int = 200) -> None:
        self.payload = payload
        self.status = status

    def __enter__(self) -> "FakeResponse":
        return self

    def __exit__(self, *args: object) -> None:
        return None

    def raise_for_status(self) -> None:
        if self.status >= 400:
            raise requests.HTTPError(f"status {self.status}")

    def iter_content(self, chunk_size: int = 1) -> list[bytes]:
        return [self.payload[i : i + chunk_size] for i in range(0, len(self.payload), chunk_size)]


# ─────────────────────────────────────────────────────────────────────────────
#  AOI y rejilla
# ─────────────────────────────────────────────────────────────────────────────
def test_aoi_ghana_bbox() -> None:
    assert AOI_GHANA.bbox == (-3.5, 4.5, 1.5, 11.5)
    assert AOI_GHANA.crs == "EPSG:4326"
    assert AOI_GHANA.as_list() == [-3.5, 4.5, 1.5, 11.5]


def test_grid_chirps_shape() -> None:
    assert GRID_CHIRPS.resolution == 0.05
    assert GRID_CHIRPS.n_rows == 140
    assert GRID_CHIRPS.n_cols == 100


def test_grid_chirps_lat_descends_and_lon_ascends() -> None:
    lat = GRID_CHIRPS.lat
    lon = GRID_CHIRPS.lon
    assert lat[0] == pytest.approx(11.475)
    assert lat[-1] == pytest.approx(4.525)
    assert lon[0] == pytest.approx(-3.475)
    assert lon[-1] == pytest.approx(1.475)
    assert lat[0] > lat[-1]
    assert lon[0] < lon[-1]


def test_bbox_window_on_chirps_transform() -> None:
    """El COG de CHIRPS arranca en (-180, 50) con pixeles de 0.05 grados."""
    from rasterio.transform import from_origin

    transform = from_origin(-180.0, 50.0, 0.05, 0.05)
    window = bbox_window(transform, AOI_GHANA.bbox)
    assert window.col_off == 3530
    assert window.row_off == 770
    assert window.width == 100
    assert window.height == 140


# ─────────────────────────────────────────────────────────────────────────────
#  download_file
# ─────────────────────────────────────────────────────────────────────────────
def test_download_file_writes_content(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    calls: list[str] = []

    def fake_get(url: str, **kwargs: object) -> FakeResponse:
        calls.append(url)
        return FakeResponse(b"contenido de prueba")

    monkeypatch.setattr(requests, "get", fake_get)
    destination = tmp_path / "sub" / "fichero.bin"
    result = download_file("https://ejemplo.invalid/fichero.bin", destination)

    assert result == destination
    assert destination.read_bytes() == b"contenido de prueba"
    assert calls == ["https://ejemplo.invalid/fichero.bin"]
    assert not destination.with_name(destination.name + ".part").exists()


def test_download_file_is_idempotent(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    def fake_get(url: str, **kwargs: object) -> FakeResponse:
        raise AssertionError("no deberia descargarse: el fichero ya existe")

    monkeypatch.setattr(requests, "get", fake_get)
    destination = tmp_path / "fichero.bin"
    destination.write_bytes(b"ya descargado")

    result = download_file("https://ejemplo.invalid/fichero.bin", destination)
    assert result.read_bytes() == b"ya descargado"


def test_download_file_force_redownloads(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    monkeypatch.setattr(requests, "get", lambda url, **kwargs: FakeResponse(b"nuevo"))
    destination = tmp_path / "fichero.bin"
    destination.write_bytes(b"viejo")

    download_file("https://ejemplo.invalid/fichero.bin", destination, force=True)
    assert destination.read_bytes() == b"nuevo"


def test_download_file_retries_then_fails(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    attempts: list[int] = []

    def fake_get(url: str, **kwargs: object) -> FakeResponse:
        attempts.append(1)
        raise requests.ConnectionError("sin red")

    monkeypatch.setattr(requests, "get", fake_get)
    destination = tmp_path / "fichero.bin"

    with pytest.raises(RuntimeError, match="3 intentos"):
        download_file("https://ejemplo.invalid/fichero.bin", destination, retries=3)

    assert len(attempts) == 3
    assert not destination.exists()
    assert not destination.with_name(destination.name + ".part").exists()


def test_download_file_cleans_partial_on_failure(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    def fake_get(url: str, **kwargs: object) -> FakeResponse:
        return FakeResponse(b"", status=500)

    monkeypatch.setattr(requests, "get", fake_get)
    destination = tmp_path / "fichero.bin"

    with pytest.raises(RuntimeError):
        download_file("https://ejemplo.invalid/fichero.bin", destination, retries=1)

    assert not destination.with_name(destination.name + ".part").exists()


def test_sha256_file(tmp_path: Path) -> None:
    import hashlib

    path = tmp_path / "datos.bin"
    path.write_bytes(b"abc")
    assert sha256_file(path) == hashlib.sha256(b"abc").hexdigest()


# ─────────────────────────────────────────────────────────────────────────────
#  Planetary Computer
# ─────────────────────────────────────────────────────────────────────────────
def test_pc_sign_returns_signed_href(monkeypatch: pytest.MonkeyPatch) -> None:
    captured: dict[str, object] = {}

    class JsonResponse:
        def raise_for_status(self) -> None:
            return None

        def json(self) -> dict[str, str]:
            return {"href": "https://blob.invalid/fichero.tif?sig=abc"}

    def fake_get(url: str, **kwargs: object) -> JsonResponse:
        captured["url"] = url
        captured["params"] = kwargs.get("params")
        return JsonResponse()

    monkeypatch.setattr(requests, "get", fake_get)
    monkeypatch.setattr(time, "sleep", lambda _seconds: None)
    signed = pc_sign("https://blob.invalid/fichero.tif")

    assert signed == "https://blob.invalid/fichero.tif?sig=abc"
    assert captured["url"] == base.PC_SIGN_URL
    assert captured["params"] == {"href": "https://blob.invalid/fichero.tif"}


def test_pc_sign_retries_on_429(monkeypatch: pytest.MonkeyPatch) -> None:
    """El 429 del endpoint de SAS se reintenta con backoff en vez de tumbar la descarga."""
    attempts: list[int] = []
    sleeps: list[float] = []

    class JsonResponse:
        def __init__(self, status: int) -> None:
            self.status = status

        def raise_for_status(self) -> None:
            if self.status >= 400:
                raise requests.HTTPError(f"{self.status} Too Many Requests")

        def json(self) -> dict[str, str]:
            return {"href": "https://blob.invalid/fichero.tif?sig=abc"}

    def fake_get(url: str, **kwargs: object) -> JsonResponse:
        attempts.append(len(attempts) + 1)
        return JsonResponse(429 if len(attempts) < 3 else 200)

    monkeypatch.setattr(requests, "get", fake_get)
    monkeypatch.setattr(time, "sleep", sleeps.append)

    signed = pc_sign("https://blob.invalid/fichero.tif")

    assert signed == "https://blob.invalid/fichero.tif?sig=abc"
    assert len(attempts) == 3
    # la pausa entre firmas + el backoff exponencial (2 s, 4 s) entre reintentos
    assert sleeps[0] == pytest.approx(base.PC_SIGN_DELAY)
    assert sleeps[1:] == [pytest.approx(2.0), pytest.approx(4.0)]


def test_pc_sign_waits_the_retry_after(monkeypatch: pytest.MonkeyPatch) -> None:
    """Ante un 429 se espera lo que dice el servidor (Retry-After), no un backoff a ojo.

    El endpoint de SAS deja pasar ~10 firmas seguidas y luego pide esperar
    25-30 s: si se reintenta antes, la descarga del mosaico muere.
    """
    attempts: list[int] = []
    sleeps: list[float] = []

    def fake_get(url: str, **kwargs: object) -> requests.Response:
        attempts.append(len(attempts) + 1)
        if len(attempts) == 1:
            limited = _stac_response({}, status_code=429)
            limited.headers["Retry-After"] = "27"
            return limited
        return _stac_response({"href": "https://blob.invalid/fichero.tif?sig=abc"})

    monkeypatch.setattr(requests, "get", fake_get)
    monkeypatch.setattr(time, "sleep", sleeps.append)

    signed = pc_sign("https://blob.invalid/fichero.tif")

    assert signed == "https://blob.invalid/fichero.tif?sig=abc"
    assert len(attempts) == 2
    assert sleeps[0] == pytest.approx(base.PC_SIGN_DELAY)
    assert sleeps[1] == pytest.approx(27.0)


def test_pc_sign_gives_up_after_the_attempts(monkeypatch: pytest.MonkeyPatch) -> None:
    attempts: list[int] = []

    def fake_get(url: str, **kwargs: object) -> None:
        attempts.append(1)
        raise requests.HTTPError("429 Too Many Requests")

    monkeypatch.setattr(requests, "get", fake_get)
    monkeypatch.setattr(time, "sleep", lambda _seconds: None)

    with pytest.raises(requests.HTTPError):
        pc_sign("https://blob.invalid/fichero.tif")

    assert len(attempts) == base.PC_SIGN_ATTEMPTS


def test_sign_all_signs_in_series(monkeypatch: pytest.MonkeyPatch) -> None:
    """Firmar en paralelo (8) devolvia 429: las firmas van en serie."""
    concurrent = {"now": 0, "max": 0}
    order: list[str] = []
    lock = threading.Lock()

    def fake_pc_sign(href: str) -> str:
        with lock:
            concurrent["now"] += 1
            concurrent["max"] = max(concurrent["max"], concurrent["now"])
        time.sleep(0.01)
        with lock:
            concurrent["now"] -= 1
            order.append(href)
        return f"{href}?sig=abc"

    monkeypatch.setattr(base, "pc_sign", fake_pc_sign)

    signed = sign_all([f"https://blob.invalid/{index}.tif" for index in range(4)])

    assert concurrent["max"] == 1
    assert order == [f"https://blob.invalid/{index}.tif" for index in range(4)]
    assert signed == [f"https://blob.invalid/{index}.tif?sig=abc" for index in range(4)]


def test_retry_call_returns_the_value(monkeypatch: pytest.MonkeyPatch) -> None:
    attempts: list[int] = []

    def flaky() -> str:
        attempts.append(1)
        if len(attempts) < 3:
            raise requests.ConnectionError("sin red")
        return "ok"

    sleeps: list[float] = []
    monkeypatch.setattr(time, "sleep", sleeps.append)

    assert retry_call(flaky, attempts=3, base_delay=1.0) == "ok"
    assert len(attempts) == 3
    assert sleeps == [pytest.approx(1.0), pytest.approx(2.0)]


def test_retry_call_reraises_the_last_error(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(time, "sleep", lambda _seconds: None)

    def always_fails() -> None:
        raise requests.ConnectionError("sin red")

    with pytest.raises(requests.ConnectionError, match="sin red"):
        retry_call(always_fails, attempts=2, base_delay=0.0)


def test_retry_call_does_not_catch_other_errors(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(time, "sleep", lambda _seconds: None)

    def wrong_error() -> None:
        raise ValueError("no es un fallo de red")

    with pytest.raises(ValueError):
        retry_call(wrong_error, attempts=3, base_delay=0.0)


def test_default_workers_is_four() -> None:
    """Con 8 el servidor de CHC se cuelga: 4 es el default."""
    assert base.DEFAULT_WORKERS == 4


def _stac_response(payload: dict[str, Any], status_code: int = 200) -> requests.Response:
    """Respuesta HTTP real (sin red) con el payload del STAC."""
    response = requests.Response()
    response.status_code = status_code
    response._content = json.dumps(payload).encode("utf-8")
    response.headers["Content-Type"] = "application/json"
    return response


def _stac_feature(item_id: str, bbox: BBox, *, href: str | None = None) -> dict[str, Any]:
    """Feature del STAC con la geometria de un tile de 1 grado."""
    west, south, east, north = bbox
    return {
        "id": item_id,
        "bbox": list(bbox),
        "assets": {"data": {"href": href or f"https://blob.invalid/{item_id}.tif"}},
        "properties": {
            "proj:shape": [3600, 3600],
            "proj:transform": [0.0002777777777777778, 0.0, west, 0.0, -0.0002777777777777778, north],
        },
    }


#: Tres tiles de 1 grado que cubren de sobra la caja de prueba.
_TILE_BOX = (-4.0001388888888885, 11.00013888888889, -3.0001388888888885, 12.00013888888889)


def test_stac_items_reads_geometry(monkeypatch: pytest.MonkeyPatch) -> None:
    captured: dict[str, object] = {}

    def fake_get(url: str, **kwargs: object) -> requests.Response:
        captured["url"] = url
        captured["params"] = kwargs.get("params")
        return _stac_response({"features": [_stac_feature("item_1", _TILE_BOX)]})

    monkeypatch.setattr(requests, "get", fake_get)
    items = stac_items("cop-dem-glo-30", (-4.0, 11.0, -3.0, 12.0))

    assert len(items) == 1
    assert items[0].item_id == "item_1"
    assert items[0].href == "https://blob.invalid/item_1.tif"
    assert items[0].width == 3600
    assert items[0].height == 3600
    assert items[0].transform.c == pytest.approx(-4.0001388888888885)
    assert captured["params"] == {"bbox": "-4.0,11.0,-3.0,12.0", "limit": 100}


def test_stac_items_fails_when_the_coverage_is_incomplete(monkeypatch: pytest.MonkeyPatch) -> None:
    """El caso real del 21/10: HTTP 200 con 2 tiles de los 44 que cubren Ghana.

    Antes esto pasaba en silencio y el mosaico salia con el 92,8% de nodata.
    Ahora es un error, y se reintenta antes de rendirse.
    """
    calls: list[str] = []

    def fake_get(url: str, **kwargs: object) -> requests.Response:
        calls.append(url)
        features = [
            _stac_feature("tile_1", (-4.0001388888888885, 11.00013888888889, -3.0001388888888885, 12.00013888888889)),
            _stac_feature("tile_2", (-3.000138888888889, 11.00013888888889, -2.000138888888889, 12.00013888888889)),
        ]
        return _stac_response({"features": features})

    monkeypatch.setattr(requests, "get", fake_get)
    monkeypatch.setattr(time, "sleep", lambda _seconds: None)

    with pytest.raises(RuntimeError) as error:
        stac_items("cop-dem-glo-30", AOI_GHANA.bbox)

    message = str(error.value)
    assert "no devuelve una cobertura completa" in message
    assert "2 items" in message
    assert "harían falta ~48 tiles" in message
    assert len(calls) == base.STAC_ATTEMPTS


def test_stac_items_retries_on_503(monkeypatch: pytest.MonkeyPatch) -> None:
    """Un 503 del API se reintenta con backoff y acaba devolviendo la lista."""
    attempts: list[int] = []

    def fake_get(url: str, **kwargs: object) -> requests.Response:
        attempts.append(len(attempts) + 1)
        if len(attempts) == 1:
            return _stac_response({}, status_code=503)
        return _stac_response({"features": [_stac_feature("item_1", _TILE_BOX)]})

    monkeypatch.setattr(requests, "get", fake_get)
    monkeypatch.setattr(time, "sleep", lambda _seconds: None)

    items = stac_items("cop-dem-glo-30", (-4.0, 11.0, -3.0, 12.0))

    assert len(items) == 1
    assert items[0].item_id == "item_1"
    assert len(attempts) == 2


def test_stac_items_follows_the_next_link(monkeypatch: pytest.MonkeyPatch) -> None:
    """La paginacion del STAC se sigue por el enlace 'next'."""
    requested: list[str] = []
    next_href = "https://planetarycomputer.microsoft.com/api/stac/v1/collections/cop-dem-glo-30/items?page=2"

    def fake_get(url: str, **kwargs: object) -> requests.Response:
        requested.append(url)
        if url == next_href:
            return _stac_response({"features": [_stac_feature("tile_3", (-2.0, 11.0, -1.0, 12.0))]})
        features = [
            _stac_feature("tile_1", _TILE_BOX),
            _stac_feature("tile_2", (-3.000138888888889, 11.00013888888889, -2.000138888888889, 12.00013888888889)),
        ]
        return _stac_response({"features": features, "links": [{"rel": "next", "href": next_href}]})

    monkeypatch.setattr(requests, "get", fake_get)

    items = stac_items("cop-dem-glo-30", (-4.0, 11.0, -1.0, 12.0))

    assert [item.item_id for item in items] == ["tile_1", "tile_2", "tile_3"]
    assert requested[-1] == next_href


def test_stac_items_raises_when_the_response_is_truncated(monkeypatch: pytest.MonkeyPatch) -> None:
    """Si la pagina viene llena y sin enlace 'next', la respuesta esta truncada."""
    features = [_stac_feature(f"tile_{index}", _TILE_BOX) for index in range(3)]

    def fake_get(url: str, **kwargs: object) -> requests.Response:
        return _stac_response({"features": features})

    monkeypatch.setattr(requests, "get", fake_get)

    with pytest.raises(RuntimeError, match="truncada"):
        stac_items("cop-dem-glo-30", (-4.0, 11.0, -3.0, 12.0), limit=3)


# ─────────────────────────────────────────────────────────────────────────────
#  Mosaico
# ─────────────────────────────────────────────────────────────────────────────
def _write_tile(path: Path, values: np.ndarray, transform: Any) -> Path:
    """Tile local (no remoto) para probar el mosaico sin red."""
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
        nodata=-32768,
    ) as raster:
        raster.write(values, 1)
    return path


def _local_tile(tmp_path: Path, values: np.ndarray, transform: Any) -> StacItem:
    path = _write_tile(tmp_path / "tile.tif", values, transform)
    return StacItem(
        item_id="tile",
        href=str(path),
        transform=transform,
        width=values.shape[1],
        height=values.shape[0],
    )


def test_write_mosaic_raises_when_a_chunk_fails(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    """Un trozo que no se puede leer no se rellena con nodata: se avisa."""
    transform = from_origin(0.0, 1.0, 0.1, 0.1)
    tile = _local_tile(tmp_path, np.full((10, 10), 100, dtype="int16"), transform)

    def boom(*args: object, **kwargs: object) -> np.ndarray:
        raise requests.ConnectionError("sin red")

    monkeypatch.setattr(base, "_read_chunk", boom)
    out = tmp_path / "mosaic.tif"

    with pytest.raises(RuntimeError) as error:
        write_mosaic([tile], (0.0, 0.0, 1.0, 1.0), out)

    assert "trozos no se pudieron leer" in str(error.value)
    assert not out.exists()
    assert not out.with_name(out.name + ".tmp.tif").exists()


def test_write_mosaic_raises_when_the_mosaic_is_mostly_nodata(tmp_path: Path) -> None:
    """Un mosaico con mas del 5% de nodata no se deja en disco."""
    transform = from_origin(0.0, 1.0, 0.1, 0.1)
    tile = _local_tile(tmp_path, np.full((10, 10), 100, dtype="int16"), transform)
    out = tmp_path / "mosaic.tif"

    with pytest.raises(RuntimeError, match="nodata"):
        write_mosaic([tile], (0.0, 0.0, 2.0, 1.0), out)

    assert not out.exists()
    assert not out.with_name(out.name + ".tmp.tif").exists()


def test_write_mosaic_warns_with_a_little_nodata(tmp_path: Path) -> None:
    """Entre el 1% y el 5% de nodata se avisa pero el mosaico se escribe."""
    transform = from_origin(0.0, 1.0, 0.1, 0.1)
    tile = _local_tile(tmp_path, np.full((10, 20), 100, dtype="int16"), transform)
    out = tmp_path / "mosaic.tif"

    with pytest.warns(UserWarning, match="nodata"):
        write_mosaic([tile], (0.0, 0.0, 2.1, 1.0), out)

    assert out.exists()
    with rasterio.open(out) as raster:
        assert raster.width == 21
        block = raster.read(1)
        assert (block[:, :20] == 100).all()
        assert (block[:, 20] == -32768).all()


def test_write_mosaic_writes_the_tiles(tmp_path: Path) -> None:
    """El camino feliz: el mosaico sale con los datos del tile."""
    transform = from_origin(0.0, 1.0, 0.1, 0.1)
    tile = _local_tile(tmp_path, np.full((10, 10), 100, dtype="int16"), transform)
    out = tmp_path / "mosaic.tif"

    write_mosaic([tile], (0.0, 0.0, 1.0, 1.0), out)

    assert out.exists()
    with rasterio.open(out) as raster:
        assert raster.shape == (10, 10)
        assert raster.nodata == -32768
        assert raster.read(1).min() == 100


# ─────────────────────────────────────────────────────────────────────────────
#  raster_to_grid
# ─────────────────────────────────────────────────────────────────────────────
def test_raster_to_grid_raises_when_the_source_is_almost_empty(tmp_path: Path) -> None:
    """Una fuente casi vacia daria una rejilla de ceros en silencio."""
    values = np.full((10, 10), -32768, dtype="int16")
    values[0, 0] = 100
    path = _write_tile(tmp_path / "vacio.tif", values, from_origin(0.0, 1.0, 0.5, 0.5))
    grid = Grid(resolution=0.5, bbox=(0.0, 0.0, 1.0, 1.0))

    with pytest.raises(RuntimeError, match="casi vacia"):
        raster_to_grid(path, grid, nodata=-32768.0)


def test_raster_to_grid_aggregates_a_full_source(tmp_path: Path) -> None:
    """Una fuente llena se agrega sin problema (el camino normal)."""
    values = np.full((4, 4), 50, dtype="int16")
    path = _write_tile(tmp_path / "lleno.tif", values, from_origin(0.0, 2.0, 0.5, 0.5))
    grid = Grid(resolution=1.0, bbox=(0.0, 0.0, 2.0, 2.0))

    result = raster_to_grid(path, grid, nodata=-32768.0)

    assert result.shape == (2, 2)
    assert np.allclose(result, 50.0)


# ─────────────────────────────────────────────────────────────────────────────
#  Manifest
# ─────────────────────────────────────────────────────────────────────────────
def test_write_manifest_entry_creates_file(tmp_path: Path) -> None:
    target = tmp_path / "manifest.json"
    payload_file = tmp_path / "chirps.nc"
    payload_file.write_bytes(b"contenido")
    write_manifest_entry(
        "chirps",
        source_url="https://data.chc.ucsb.edu/",
        sha256="abc123",
        bytes_=42,
        bbox=AOI_GHANA.as_list(),
        crs="EPSG:4326",
        license_="CC-BY-4.0",
        attribution="CHC",
        files=[payload_file],
        path=target,
    )
    payload = json.loads(target.read_text(encoding="utf-8"))
    entry = payload["chirps"]
    assert entry["source_url"] == "https://data.chc.ucsb.edu/"
    assert entry["sha256"] == "abc123"
    assert entry["bytes"] == 42
    assert entry["bbox"] == [-3.5, 4.5, 1.5, 11.5]
    assert entry["crs"] == "EPSG:4326"
    assert entry["license"] == "CC-BY-4.0"
    assert entry["retrieved_at"]
    assert entry["files"][0]["path"] == str(payload_file)
    assert entry["files"][0]["bytes"] == len(b"contenido")
    assert entry["files"][0]["sha256"] == sha256_file(payload_file)


def test_write_manifest_entry_computes_sha256_and_bytes(tmp_path: Path) -> None:
    """Sin sha256/bytes explicitos, se toman del primer fichero."""
    target = tmp_path / "manifest.json"
    payload_file = tmp_path / "oni.csv"
    payload_file.write_bytes(b"year,month,oni\n")
    write_manifest_entry("enso", source_url="https://psl.noaa.gov/", files=[payload_file], path=target)

    entry = json.loads(target.read_text(encoding="utf-8"))["enso"]
    assert entry["sha256"] == sha256_file(payload_file)
    assert entry["bytes"] == len(b"year,month,oni\n")


def test_write_manifest_entry_merges_datasets(tmp_path: Path) -> None:
    target = tmp_path / "manifest.json"
    write_manifest_entry("chirps", source_url="https://a", path=target)
    write_manifest_entry("dem", source_url="https://b", path=target)
    payload = json.loads(target.read_text(encoding="utf-8"))
    assert set(payload) == {"chirps", "dem"}


# ─────────────────────────────────────────────────────────────────────────────
#  CLI
# ─────────────────────────────────────────────────────────────────────────────
def test_cli_list(capsys: pytest.CaptureFixture[str]) -> None:
    assert main(["--list"]) == 0
    output = capsys.readouterr().out
    assert "chirps" in output
    assert "ghana_dem_glo30.tif" in output
    assert "ghana_chirps_monthly_1981_2024.nc" in output


def test_parse_years() -> None:
    assert parse_years("1981-2024") == list(range(1981, 2025))
    assert parse_years("2000") == [2000]
    assert parse_years("1990,1991") == [1990, 1991]


def test_parse_months() -> None:
    assert parse_months("1-12") == list(range(1, 13))
    assert parse_months("6") == [6]
    assert parse_months("1,3") == [1, 3]


def test_parse_bbox() -> None:
    assert parse_bbox("-3.5,4.5,1.5,11.5") == (-3.5, 4.5, 1.5, 11.5)
    with pytest.raises(Exception):
        parse_bbox("1,2,3")


# ─────────────────────────────────────────────────────────────────────────────
#  ERA5 — sin credenciales falla ruidosamente
# ─────────────────────────────────────────────────────────────────────────────
def test_download_era5_without_credentials(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    monkeypatch.setattr(era5_module, "CDS_CONFIG", tmp_path / ".cdsapirc")
    with pytest.raises(EnvironmentError, match="cdsapirc"):
        download_era5([2020], AOI_GHANA.bbox, tmp_path / "era5.nc")


def test_download_era5_error_explains_what_is_missing_and_how_to_fix_it(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    """El error tiene que decir qué credencial falta y cómo configurarla."""
    config = tmp_path / ".cdsapirc"
    monkeypatch.setattr(era5_module, "CDS_CONFIG", config)
    with pytest.raises(EnvironmentError) as error:
        download_era5([2020], AOI_GHANA.bbox, tmp_path / "era5.nc")

    message = str(error.value)
    assert str(config) in message  # donde tiene que estar la credencial
    assert "https://cds.climate.copernicus.eu/" in message  # donde se pide
    assert "key:" in message  # que hay que poner dentro
    assert "uv add cdsapi" in message  # el cliente que falta
