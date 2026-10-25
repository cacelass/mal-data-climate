"""Infraestructura comun de descarga: AOI, rejilla, HTTP y manifest.

Todas las fuentes del pipeline (CHIRPS, Copernicus DEM, JRC GSW, NOAA PSL)
comparten la misma prosaica: una URL, un bbox y un fichero en data/raw/.
Aqui vive lo que es comun a todas:

- la definicion del area de interes (AOI) y de la rejilla de trabajo (Grid),
- la descarga con reintentos y escritura atomica (download_file),
- la firma SAS de Planetary Computer (pc_sign),
- el manifest de trazabilidad (write_manifest_entry).

Los datasets que se sirven como COG (Copernicus DEM, JRC GSW) se leen por
ventana: GDAL hace range requests sobre la URL https y baja solo los pixeles
del AOI, no el fichero entero. Eso exige las variables de entorno de GDAL de
abajo, que se fijan al importar este modulo (antes de abrir cualquier
dataset).
"""

from __future__ import annotations

import hashlib
import json
import math
import os
import threading
import time
import warnings
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable, Iterator, Sequence, TypeVar

import numpy as np
import rasterio
import requests
import xarray as xr
from rasterio import Affine, transform as rio_transform
from rasterio.errors import RasterioIOError
from rasterio.features import rasterize
from rasterio.windows import Window

# AOI, BBox y Grid se re-exportan desde aqui (el resto del proyecto los
# importa desde base). El `as` repetido es la forma de re-exportar en
# mypy --strict: sin el, `from ...base import AOI` deja de valido.
from mal_data_climate.data.budget import BudgetExceededError, replace_file
from mal_data_climate.data.regions import AOI as AOI, BBox as BBox, Grid as Grid
from mal_data_climate.data.regions import Region, get_region
from mal_data_climate.utils import paths

# ─────────────────────────────────────────────────────────────────────────────
#  GDAL: leer la ventana del AOI en vez de bajarse el COG entero
# ─────────────────────────────────────────────────────────────────────────────
# Sin GDAL_DISABLE_READDIR_ON_OPEN GDAL lista el directorio remoto antes de
# abrir el fichero; con EMPTY_DIR se lo ahorra. El resto son reintentos y
# (range requests agrupados, que es lo que hace que la ventana del AOI tarde
# ~8 s en vez de descargar 25 MB por fichero.
GDAL_ENV: dict[str, str] = {
    "GDAL_DISABLE_READDIR_ON_OPEN": "EMPTY_DIR",
    "CPL_VSIL_CURL_ALLOWED_EXTENSIONS": ".cog,.tif",
    "GDAL_HTTP_MAX_RETRY": "3",
    "GDAL_HTTP_MULTIRANGE": "YES",
    "GDAL_HTTP_MERGE_CONSECUTIVE_RANGES": "YES",
}

for _gdal_key, _gdal_value in GDAL_ENV.items():
    os.environ.setdefault(_gdal_key, _gdal_value)

# bbox = (oeste, sur, este, norte) en lon/lat
# (BBox vive en mal_data_climate.data.regions y se re-exporta aqui)

#: Cuantas conexiones HTTP se abren a la vez. La red va a ~0.5 MB/s por
#: conexion, asi que la paralelizacion es lo que hace que esto sea viable.
#: Con 8 el servidor de CHC (data.chc.ucsb.edu) se cuelga: se queda sin
#: transferir bytes y las conexiones quedan colgadas. Con 4 va a ~12 meses/min.
DEFAULT_WORKERS = 4

STAC_API = "https://planetarycomputer.microsoft.com/api/stac/v1"
PC_SIGN_URL = "https://planetarycomputer.microsoft.com/api/sas/v1/sign"

#: Pausa entre peticiones de firma: el endpoint de SAS tiene rate limit y con
#: las firmas seguidas devolvia 429.
PC_SIGN_DELAY = 0.3

#: Intentos de firma y espera inicial del backoff (crece x2 hasta 30 s).
PC_SIGN_ATTEMPTS = 8
PC_SIGN_BASE_DELAY = 2.0

#: Intentos y espera de las lecturas remotas (ventanas de COG).
READ_ATTEMPTS = 3
READ_BASE_DELAY = 1.0

#: Timeout de las llamadas al STAC.
STAC_TIMEOUT = 180

#: Intentos de consulta al STAC: ante error transitorio (429/5xx/timeout) o
#: ante una cobertura incompleta del bbox pedido.
STAC_ATTEMPTS = 3
STAC_BASE_DELAY = 2.0

#: Tolerancia (grados) al comprobar la cobertura: los tiles sobresalen de su
#: grado (el DEM llega a 12.0001º) y aun asi tienen que cubrir el bbox pedido.
STAC_COVERAGE_TOLERANCE = 0.05

#: Lado (grados) de las celdas del muestreo de cobertura.
STAC_COVERAGE_CELL = 0.25

#: Fracción mínima del bbox que los items tienen que cubrir. El GLO-30 no
#: publica tiles de mar y el AOI de Ghana se mete en el Atlántico por el sur:
#: ahí hay un hueco legítimo del 4%. Más que eso es una respuesta incompleta.
STAC_MIN_COVERAGE = 0.9

#: Nodata del mosaico: por encima de esto se avisa, por encima del otro limite
#: el mosaico se considera corrupto y no se deja en disco.
MOSAIC_WARN_NODATA = 0.01
MOSAIC_MAX_NODATA = 0.05

#: Lado (px) de los bloques con los que se recorre el mosaico para contar el
#: nodata: el raster entero no cabe en la RAM (900 MB).
MOSAIC_BLOCK_PX = 1024

#: Fraccion minima de pixeles con dato que tiene que tener la fuente de una
#: rejilla: por debajo, la rejilla sale vacia (de ceros o de NaN) sin avisar.
MIN_VALID_FRACTION = 0.5

T = TypeVar("T")


# ─────────────────────────────────────────────────────────────────────────────
#  AOI y rejilla
# ─────────────────────────────────────────────────────────────────────────────
# AOI, Grid y Region viven en mal_data_climate.data.regions: la geometria de
# un area se pide al catalogo versionado, no se escribe en el codigo. Aqui se
# re-exportan para que los imports que ya existian sigan valiendo.

#: Ghana: la region por defecto del pipeline (su bbox lo dice el catalogo).
AOI_GHANA = get_region("ghana").aoi()

#: Rejilla de trabajo: la que el catalogo define para Ghana.
GRID_CHIRPS = get_region("ghana").grid()


def intersect_bbox(a: BBox, b: BBox) -> BBox | None:
    """Interseccion de dos cajas, o None si no se solapan."""
    west = max(a[0], b[0])
    south = max(a[1], b[1])
    east = min(a[2], b[2])
    north = min(a[3], b[3])
    if west >= east or south >= north:
        return None
    return (west, south, east, north)


def bbox_window(transform: Any, bbox: BBox) -> Any:
    """Ventana pixel (col_off, row_off, width, height) que cubre el bbox.

    Se calculan los limites en pixeles y se redondean a enteros: los COG
    remotos tienen origenes con decimales (p.ej. -4.0001388888888885) y
    una ventana con offsets decimales se descentra medio pixel.
    """
    west, south, east, north = bbox
    inverse = ~transform
    col_0, row_0 = inverse @ (west, north)
    col_1, row_1 = inverse @ (east, south)
    return Window(
        math.floor(round(col_0, 6)),
        math.floor(round(row_0, 6)),
        int(round(col_1 - col_0)),
        int(round(row_1 - row_0)),
    )


# ─────────────────────────────────────────────────────────────────────────────
#  Descarga HTTP
# ─────────────────────────────────────────────────────────────────────────────
def utc_now() -> str:
    """Marca de tiempo ISO-8601 en UTC (la que va al manifest)."""
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def sha256_file(path: Path | str) -> str:
    """SHA-256 de un fichero, en streaming."""
    digest = hashlib.sha256()
    with open(path, "rb") as handle:
        for chunk in iter(lambda: handle.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


def download_file(
    url: str,
    dest: Path | str,
    *,
    force: bool = False,
    timeout: int = 180,
    retries: int = 3,
    chunk_size: int = 1 << 20,
) -> Path:
    """Descarga `url` a `dest` de forma atomica y con reintentos.

    Escribe primero en `dest.part` y solo renombra cuando la descarga ha
    terminado bien: un fichero a medias nunca se confunde con uno bueno.
    Si `dest` ya existe y no esta vacio, no se vuelve a descargar ( salvo
    `force`): las descargas son caras y el leader las relanza a menudo.
    El renombrado pasa por `replace_file`: si el temporal no cabe en el
    presupuesto de datos, se borra y el destino no llega a existir. Ese
    fallo no se reintenta (no es un error de red).
    """
    destination = Path(dest)
    if destination.exists() and destination.stat().st_size > 0 and not force:
        return destination

    destination.parent.mkdir(parents=True, exist_ok=True)
    partial = destination.with_name(destination.name + ".part")

    last_error: Exception | None = None
    for attempt in range(1, retries + 1):
        try:
            with requests.get(url, stream=True, timeout=timeout) as response:
                response.raise_for_status()
                with open(partial, "wb") as handle:
                    for chunk in response.iter_content(chunk_size=chunk_size):
                        if chunk:
                            handle.write(chunk)
            replace_file(partial, destination, force=force)
            return destination
        except BudgetExceededError:
            raise
        except Exception as error:  # noqa: BLE001 — se reintenta y se reporta
            last_error = error
            partial.unlink(missing_ok=True)
            if attempt < retries:
                continue
    raise RuntimeError(f"No se pudo descargar {url} tras {retries} intentos: {last_error}")


def retry_call(
    fn: Callable[[], T],
    *,
    attempts: int = 3,
    base_delay: float = 1.0,
    exceptions: tuple[type[BaseException], ...] = (requests.RequestException,),
    max_delay: float = 30.0,
) -> T:
    """Llama a `fn` y reintenta si falla con uno de `exceptions`.

    Espera `min(base_delay * 2**(intento-1), max_delay)` segundos entre
    intentos: backoff exponencial, para no darle martillazos al servidor.
    Si se agotan los intentos, se relanza el ultimo error.
    """
    for attempt in range(1, attempts + 1):
        try:
            return fn()
        except exceptions:
            if attempt >= attempts:
                raise
            time.sleep(min(base_delay * 2 ** (attempt - 1), max_delay))
    raise RuntimeError("retry_call necesita al menos un intento")


def pc_sign(href: str, *, timeout: int = 120) -> str:
    """Firma una URL de blob de Azure con el SAS de Planetary Computer.

    Sin la firma Azure responde 409: las URLs de Planetary Computer caducan
    cada ~24 h, asi que hay que firmarlas en el momento de usarlas.

    El endpoint de SAS tiene rate limit: deja pasar ~10 firmas seguidas y
    luego responde 429 con un "Retry-After" de 25-30 s. Firmando 44 URLs
    seguidas sin hacer caso al Retry-After, la descarga del mosaico moria
    entera con un 429. Por eso las firmas van en serie, con una pausa entre
    ellas, y ante un 429 se espera lo que dice el servidor.
    """
    time.sleep(PC_SIGN_DELAY)
    for attempt in range(1, PC_SIGN_ATTEMPTS + 1):
        try:
            return _pc_sign_once(href, timeout=timeout)
        except requests.HTTPError as error:
            status = error.response.status_code if error.response is not None else 0
            if status and status != 429 and status < 500:
                raise  # 403/404 no se arreglan reintentando
            if attempt >= PC_SIGN_ATTEMPTS:
                raise
            if status == 429:
                time.sleep(_retry_after(error.response))
            else:
                time.sleep(min(PC_SIGN_BASE_DELAY * 2 ** (attempt - 1), 30.0))
        except requests.RequestException:
            if attempt >= PC_SIGN_ATTEMPTS:
                raise
            time.sleep(min(PC_SIGN_BASE_DELAY * 2 ** (attempt - 1), 30.0))
    raise RuntimeError(f"No se pudo firmar {href} tras {PC_SIGN_ATTEMPTS} intentos")


def _retry_after(response: requests.Response | None, default: float = 5.0) -> float:
    """Segundos que dice el servidor que hay que esperar (cabecera Retry-After)."""
    if response is None:
        return default
    value = response.headers.get("Retry-After")
    try:
        return max(float(value), 0.0) if value else default
    except ValueError:
        return default


def _pc_sign_once(href: str, *, timeout: int = 120) -> str:
    """Una llamada al endpoint de firma (sin reintentos)."""
    response = requests.get(PC_SIGN_URL, params={"href": href}, timeout=timeout)
    response.raise_for_status()
    payload = response.json()
    signed = payload.get("href")
    if not signed:
        raise RuntimeError(f"La firma SAS no devolvio href para {href}")
    return str(signed)


def sign_all(hrefs: Sequence[str]) -> list[str]:
    """Firma varias URLs de Planetary Computer, **en serie**.

    Firmarlas en paralelo (8 a la vez) se comia el rate limit del endpoint de
    SAS: devolvia 429 y la descarga del mosaico moria entera.
    """
    return [pc_sign(href) for href in hrefs]


# ─────────────────────────────────────────────────────────────────────────────
#  STAC (Planetary Computer)
# ─────────────────────────────────────────────────────────────────────────────
@dataclass(frozen=True)
class StacItem:
    """Un item del STAC con la geometria que hace falta para mosaicarlo."""

    item_id: str
    href: str
    transform: Any
    width: int
    height: int


def item_bbox(item: StacItem) -> BBox:
    """Caja (oeste, sur, este, norte) de un item STAC a partir de su transform."""
    if item.transform is None:
        raise ValueError(f"El item {item.item_id} no trae proj:transform")
    west = float(item.transform.c)
    north = float(item.transform.f)
    east = west + item.width * float(item.transform.a)
    south = north + item.height * float(item.transform.e)
    return (west, south, east, north)


class _TransientError(Exception):
    """Error HTTP que se puede reintentar (429, 5xx)."""


def stac_items(collection: str, bbox: BBox, *, asset: str = "data", limit: int = 100) -> list[StacItem]:
    """Items de una coleccion STAC que cubren el bbox.

    La respuesta se pagina (``links`` con ``rel="next"``) y se comprueba que
    los items cubren el bbox pedido. El 21/10 el API devolvio HTTP 200 con
    2 de los 44 tiles del DEM y el mosaico salio con el 92,8% de nodata sin
    que nadie se enterara: una cobertura incompleta no se devuelve en
    silencio. Se reintenta (puede ser un fallo transitorio del API) y, si
    persiste, es un error.
    """
    query = ",".join(f"{float(v)}" for v in bbox)
    items: list[StacItem] = []
    boxes: list[BBox] = []
    coverage = 0.0
    for attempt in range(1, STAC_ATTEMPTS + 1):
        features = _stac_features(collection, query, limit=limit)
        items = [_stac_item(feature, asset) for feature in features]
        boxes = [box for box in (_feature_bbox(feature) for feature in features) if box is not None]
        coverage = _coverage_fraction(boxes, bbox)
        if _spans_bbox(boxes, bbox) and coverage >= STAC_MIN_COVERAGE:
            return items
        if attempt < STAC_ATTEMPTS:
            time.sleep(min(STAC_BASE_DELAY * attempt, 30.0))

    expected = _expected_tiles(boxes, bbox)
    raise RuntimeError(
        f"El STAC de {collection} no devuelve una cobertura completa del bbox {bbox}: "
        f"{len(items)} items (harían falta ~{expected} tiles), cobertura {coverage:.1%} "
        f"y el mínimo es {STAC_MIN_COVERAGE:.0%}. Tras {STAC_ATTEMPTS} intentos "
        f"la respuesta sigue incompleta."
    )


def _stac_features(collection: str, query: str, *, limit: int) -> list[dict[str, Any]]:
    """Features de la consulta al STAC, siguiendo la paginacion."""
    url = f"{STAC_API}/collections/{collection}/items"
    params: dict[str, str | int] | None = {"bbox": query, "limit": limit}
    features: list[dict[str, Any]] = []
    while True:
        payload = _stac_get(url, params)
        page = list(payload.get("features", []))
        features.extend(page)
        next_href = _next_href(payload)
        if next_href is None:
            if len(page) >= limit:
                raise RuntimeError(
                    f"El STAC devolvió {len(page)} features (el límite es {limit}) sin enlace 'next': la respuesta puede estar truncada. Sube el límite."
                )
            return features
        url, params = next_href, None


def _stac_get(url: str, params: dict[str, str | int] | None) -> dict[str, Any]:
    """GET al STAC, con reintentos ante 429, 5xx y timeouts."""

    def fetch() -> dict[str, Any]:
        response = requests.get(url, params=params, timeout=STAC_TIMEOUT)
        status = int(getattr(response, "status_code", 0))
        if status == 429 or status >= 500:
            raise _TransientError(f"HTTP {status}")
        response.raise_for_status()
        return dict(response.json())

    try:
        return retry_call(
            fetch,
            attempts=STAC_ATTEMPTS,
            base_delay=STAC_BASE_DELAY,
            exceptions=(_TransientError, requests.Timeout, requests.ConnectionError),
        )
    except (_TransientError, requests.Timeout, requests.ConnectionError) as error:
        raise RuntimeError(f"Fallo la consulta al STAC ({url}): {error}") from error


def _next_href(payload: dict[str, Any]) -> str | None:
    """Enlace 'next' de la respuesta del STAC (paginacion), si lo hay."""
    for link in payload.get("links", []):
        if isinstance(link, dict) and link.get("rel") == "next" and link.get("href"):
            return str(link["href"])
    return None


def _stac_item(feature: dict[str, Any], asset: str) -> StacItem:
    """Item del STAC con la geometria que hace falta para mosaicarlo."""
    href = feature["assets"][asset]["href"]
    properties = feature.get("properties", {})
    shape = properties.get("proj:shape")
    item_transform = properties.get("proj:transform")
    return StacItem(
        item_id=str(feature.get("id", "")),
        href=str(href),
        transform=Affine(*[float(v) for v in item_transform]) if item_transform else None,
        width=int(shape[1]) if shape else 0,
        height=int(shape[0]) if shape else 0,
    )


def _feature_bbox(feature: dict[str, Any]) -> BBox | None:
    """Bbox del item: el del GeoJSON o, si no viene, el de su proj:transform."""
    box = feature.get("bbox")
    if box:
        return (float(box[0]), float(box[1]), float(box[2]), float(box[3]))
    properties = feature.get("properties", {})
    transform = properties.get("proj:transform")
    shape = properties.get("proj:shape")
    if not transform or not shape:
        return None
    a, _, c, _, e, f = [float(v) for v in transform]
    return (c, f + float(shape[0]) * e, c + float(shape[1]) * a, f)


def _spans_bbox(boxes: Sequence[BBox], bbox: BBox) -> bool:
    """Si la union de las cajas de los items abarca el bbox pedido."""
    if not boxes:
        return False
    west = min(box[0] for box in boxes)
    south = min(box[1] for box in boxes)
    east = max(box[2] for box in boxes)
    north = max(box[3] for box in boxes)
    tolerance = STAC_COVERAGE_TOLERANCE
    return west <= bbox[0] + tolerance and south <= bbox[1] + tolerance and east >= bbox[2] - tolerance and north >= bbox[3] - tolerance


def _coverage_fraction(boxes: Sequence[BBox], bbox: BBox, *, cell: float = STAC_COVERAGE_CELL) -> float:
    """Fracción del bbox pedido que cubren los items (muestreo en rejilla)."""
    if not boxes:
        return 0.0
    west, south, east, north = bbox
    n_cols = max(1, min(200, math.ceil((east - west) / cell)))
    n_rows = max(1, min(200, math.ceil((north - south) / cell)))
    tolerance = STAC_COVERAGE_TOLERANCE
    covered = 0
    for row in range(n_rows):
        lat = north - (row + 0.5) * (north - south) / n_rows
        for col in range(n_cols):
            lon = west + (col + 0.5) * (east - west) / n_cols
            for box in boxes:
                if box[0] - tolerance <= lon <= box[2] + tolerance and box[1] - tolerance <= lat <= box[3] + tolerance:
                    covered += 1
                    break
    return covered / (n_cols * n_rows)


def _expected_tiles(boxes: Sequence[BBox], bbox: BBox) -> int | None:
    """Cuantos tiles harian falta para el bbox, segun el tamano de los items."""
    if not boxes:
        return None
    widths = sorted(box[2] - box[0] for box in boxes)
    heights = sorted(box[3] - box[1] for box in boxes)
    tile_w = widths[len(widths) // 2]
    tile_h = heights[len(heights) // 2]
    cols = math.floor(bbox[2] / tile_w) - math.floor(bbox[0] / tile_w) + 1
    rows = math.floor(bbox[3] / tile_h) - math.floor(bbox[1] / tile_h) + 1
    return int(cols * rows)


# ─────────────────────────────────────────────────────────────────────────────
#  Mosaico de tiles remotos
# ─────────────────────────────────────────────────────────────────────────────
@dataclass(frozen=True)
class _Chunk:
    """Un trozo de un tile y donde cae en el mosaico de salida."""

    tile_index: int
    source: Any
    destination: Any
    bbox: BBox


def _batches(items: Sequence[_Chunk], size: int) -> Iterator[list[_Chunk]]:
    for start in range(0, len(items), size):
        yield list(items[start : start + size])


def write_mosaic(
    tiles: Sequence[StacItem],
    bbox: BBox,
    out_path: Path | str,
    *,
    dtype: str = "int16",
    nodata: int | None = -32768,
    workers: int = DEFAULT_WORKERS,
    chunk_px: int = 2048,
    progress: Callable[[str], None] | None = None,
    force: bool = False,
) -> Path:
    """Mosaicoa tiles remotos (URLs firmadas) en un GeoTIFF local.

    Los tiles no se solapan (son los de 1 grados del DEM y los de 10 grados
    del GSW), asi que cada pixel de salida lo escribe un unico tile. Se lee
    por trozos de `chunk_px` y en paralelo: cargar un tile entero de 30 m
    serian cientos de MB en RAM. El mosaico solo se materializa si cabe en
    el presupuesto de datos (`force` lo salta).
    """
    if not tiles:
        raise ValueError("no hay tiles que mosaicar")
    destination = Path(out_path)
    destination.parent.mkdir(parents=True, exist_ok=True)

    reference = tiles[0]
    if reference.transform is None:
        raise ValueError(f"El item {reference.item_id} no trae proj:transform")
    pixel_x = float(reference.transform.a)
    pixel_y = float(-reference.transform.e)
    west, south, east, north = bbox

    # El origen de la salida se alinea con la rejilla de los tiles: si no,
    # el mosaico quedaria medio pixel desplazado respecto al origen.
    col_start = math.floor(round((west - reference.transform.c) / pixel_x, 6))
    row_start = math.floor(round((reference.transform.f - north) / pixel_y, 6))
    out_west = reference.transform.c + col_start * pixel_x
    out_north = reference.transform.f - row_start * pixel_y
    out_width = int(math.ceil(round((east - out_west) / pixel_x, 6)))
    out_height = int(math.ceil(round((out_north - south) / pixel_y, 6)))
    out_transform = rio_transform.from_origin(out_west, out_north, pixel_x, pixel_y)

    chunks: list[_Chunk] = []
    for index, tile in enumerate(tiles):
        item_transform = tile.transform
        tile_west = item_transform.c
        tile_east = item_transform.c + tile.width * item_transform.a
        tile_north = item_transform.f
        tile_south = item_transform.f + tile.height * item_transform.e

        overlap_west = max(tile_west, out_west)
        overlap_east = min(tile_east, out_west + out_width * pixel_x)
        overlap_north = min(tile_north, out_north)
        overlap_south = max(tile_south, out_north - out_height * pixel_y)
        if overlap_west >= overlap_east or overlap_north <= overlap_south:
            continue

        col_0 = int(round((overlap_west - item_transform.c) / item_transform.a))
        col_1 = int(round((overlap_east - item_transform.c) / item_transform.a))
        row_0 = int(round((item_transform.f - overlap_north) / pixel_y))
        row_1 = int(round((item_transform.f - overlap_south) / pixel_y))

        for row in range(row_0, row_1, chunk_px):
            for col in range(col_0, col_1, chunk_px):
                width = min(chunk_px, col_1 - col)
                height = min(chunk_px, row_1 - row)
                source_west = item_transform.c + col * item_transform.a
                source_north = item_transform.f + row * item_transform.e
                dest_col = int(round((source_west - out_west) / pixel_x))
                dest_row = int(round((out_north - source_north) / pixel_y))
                chunks.append(
                    _Chunk(
                        tile_index=index,
                        source=Window(col, row, width, height),
                        destination=Window(dest_col, dest_row, width, height),
                        bbox=(
                            source_west,
                            source_north + height * item_transform.e,
                            source_west + width * item_transform.a,
                            source_north,
                        ),
                    )
                )

    if progress:
        progress(f"  mosaico: {out_width}x{out_height} px, {len(chunks)} trozos, {len(tiles)} tiles")

    locks = [threading.Lock() for _ in tiles]
    executor = ThreadPoolExecutor(max_workers=max(1, workers))
    datasets: list[Any] = []
    temporary = destination.with_name(destination.name + ".tmp.tif")
    failures: list[tuple[BBox, str]] = []
    try:
        datasets = list(executor.map(_open_dataset, [tile.href for tile in tiles]))
        missing = sum(1 for dataset in datasets if dataset is None)
        if missing and progress:
            progress(f"  mosaico: {missing} tiles no se pudieron abrir")
        crs = "EPSG:4326"
        for dataset in datasets:
            if dataset is not None:
                crs = dataset.crs
                break
        done = 0
        with rasterio.open(
            temporary,
            "w",
            driver="GTiff",
            width=out_width,
            height=out_height,
            count=1,
            dtype=dtype,
            crs=crs,
            transform=out_transform,
            nodata=nodata,
            tiled=True,
            blockxsize=512,
            blocksize=512,
        ) as output:
            for batch in _batches(chunks, max(1, workers)):
                arrays = list(
                    executor.map(
                        lambda chunk: _read_chunk_result(datasets[chunk.tile_index], locks[chunk.tile_index], chunk.source),
                        batch,
                    )
                )
                for chunk, (array, error) in zip(batch, arrays):
                    if array is None:
                        failures.append((chunk.bbox, error or "fallo desconocido"))
                        continue
                    output.write(array[np.newaxis, ...], window=chunk.destination)
                done += len(batch)
                if progress and done % max(1, len(chunks) // 10) == 0:
                    progress(f"  mosaico: {done}/{len(chunks)} trozos")

        if failures:
            raise RuntimeError(
                f"{len(failures)} de {len(chunks)} trozos no se pudieron leer del mosaico {destination.name}: "
                f"{_format_boxes([box for box, _ in failures])}. El mosaico no se escribe: "
                f"un hueco de red no puede quedarse en silencio."
            )

        fraction = _nodata_fraction(temporary, nodata)
        if fraction > MOSAIC_MAX_NODATA:
            raise RuntimeError(f"mosaico con {fraction:.1%} de nodata; no es un raster válido (el límite es {MOSAIC_MAX_NODATA:.0%}). El fichero se borra.")
        if fraction > MOSAIC_WARN_NODATA:
            warnings.warn(
                f"el mosaico {destination.name} tiene {fraction:.1%} de nodata (aviso a partir del {MOSAIC_WARN_NODATA:.0%})",
                stacklevel=2,
            )
    except Exception:  # noqa: BLE001 — se limpia el temporal y se propaga el fallo
        temporary.unlink(missing_ok=True)
        raise
    finally:
        executor.shutdown()
        for dataset in datasets:
            if dataset is not None:
                dataset.close()
    replace_file(temporary, destination, force=force)
    return destination


def _format_boxes(boxes: Sequence[BBox], limit: int = 5) -> str:
    """Cajas (oeste, sur, este, norte) en texto, para un mensaje de error."""
    parts = [f"({west:.4f}, {south:.4f}, {east:.4f}, {north:.4f})" for west, south, east, north in boxes[:limit]]
    if len(boxes) > limit:
        parts.append("...")
    return ", ".join(parts)


def _nodata_fraction(path: Path | str, nodata: int | None, *, block_px: int = MOSAIC_BLOCK_PX) -> float:
    """Fraccion de pixeles con nodata, recorriendo el raster por bloques.

    El mosaico del DEM son 900 MB: no cabe en RAM, asi que se recorre en
    bloques de `block_px` y se cuenta el nodata exacto.
    """
    with rasterio.open(path) as source:
        total = 0
        missing = 0
        for row in range(0, source.height, block_px):
            for col in range(0, source.width, block_px):
                window = Window(col, row, min(block_px, source.width - col), min(block_px, source.height - row))
                block = source.read(1, window=window)
                total += block.size
                if nodata is None:
                    missing += int(np.isnan(block).sum())
                else:
                    missing += int((block == nodata).sum())
        if total == 0:
            return 1.0
        return missing / total


def _open_dataset(href: str) -> Any | None:
    """Abre un COG remoto, con reintentos.

    Si el tile no se puede ni abrir, se devuelve None: el mosaico lo
    detecta y falla (esa zona se quedaria con nodata).
    """
    try:
        return retry_call(
            lambda: rasterio.open(href),
            attempts=READ_ATTEMPTS,
            base_delay=READ_BASE_DELAY,
            exceptions=(RasterioIOError, requests.RequestException),
        )
    except (RasterioIOError, requests.RequestException):
        return None


def _read_chunk(dataset: Any, lock: threading.Lock, window: Any) -> np.ndarray:
    """Lee un trozo del tile, con reintentos ante fallos de red."""
    if dataset is None:
        raise RuntimeError("el tile no se pudo abrir")
    with lock:
        return retry_call(
            lambda: np.asarray(dataset.read(1, window=window)),
            attempts=READ_ATTEMPTS,
            base_delay=READ_BASE_DELAY,
            exceptions=(RasterioIOError, requests.RequestException),
        )


def _read_chunk_result(dataset: Any, lock: threading.Lock, window: Any) -> tuple[np.ndarray | None, str | None]:
    """Lee un trozo del tile: (array, None) si va bien, (None, error) si falla.

    El fallo no se propaga aqui: se acumula y se reporta al final del
    mosaico, con la caja del trozo que fallo.
    """
    try:
        return _read_chunk(dataset, lock, window), None
    except Exception as error:  # noqa: BLE001 — el fallo se acumula y se reporta
        return None, f"{type(error).__name__}: {error}"


# ─────────────────────────────────────────────────────────────────────────────
#  Raster -> rejilla
# ─────────────────────────────────────────────────────────────────────────────
def window_to_grid(
    array: np.ndarray,
    transform: Any,
    grid: Grid,
    *,
    agg: str = "mean",
    nodata: float | None = None,
) -> tuple[np.ndarray, np.ndarray]:
    """Reduce una ventana ya leida (array + transform) a la rejilla de trabajo.

    Devuelve ``(valores, conteo)`` por celda: la media o el maximo de los
    pixeles con dato, y cuantos pixeles han contribuido. Es la version
    incremental de `raster_to_grid`: una ventana puede ser solo una parte de
    una celda, y quien llame acumula los conteos de todas las ventanas.
    """
    if agg not in ("mean", "max"):
        raise ValueError(f"agregacion no soportada: {agg}")

    values = np.full((grid.n_rows, grid.n_cols), np.nan, dtype=np.float64)
    counts = np.zeros((grid.n_rows, grid.n_cols), dtype=np.int64)
    data = np.asarray(array, dtype="float64")
    if nodata is not None:
        data = np.where(data == float(nodata), np.nan, data)
    if transform.b != 0 or transform.d != 0:
        raise ValueError("se espera un raster norte-arriba (sin rotacion)")

    height, width = data.shape
    pixel_y = float(-transform.e)
    for row in range(grid.n_rows):
        lat_high = grid.bbox[3] - row * grid.resolution
        lat_low = lat_high - grid.resolution
        row_0 = int(math.floor(round((transform.f - lat_high) / pixel_y, 6)))
        row_1 = int(math.ceil(round((transform.f - lat_low) / pixel_y, 6)))
        row_1 = max(row_1, row_0 + 1)
        row_0 = max(row_0, 0)
        row_1 = min(row_1, height)
        if row_0 >= row_1:
            continue
        for col in range(grid.n_cols):
            lon_low = grid.bbox[0] + col * grid.resolution
            lon_high = lon_low + grid.resolution
            col_0 = int(math.floor(round((lon_low - transform.c) / transform.a, 6)))
            col_1 = int(math.ceil(round((lon_high - transform.c) / transform.a, 6)))
            col_1 = max(col_1, col_0 + 1)
            col_0 = max(col_0, 0)
            col_1 = min(col_1, width)
            if col_0 >= col_1:
                continue
            block = data[row_0:row_1, col_0:col_1]
            if block.size == 0:
                continue
            valid = int(np.count_nonzero(~np.isnan(block)))
            if valid == 0:
                continue
            counts[row, col] = valid
            values[row, col] = np.nanmean(block) if agg == "mean" else np.nanmax(block)
    return values, counts


def raster_to_grid(
    path: Path | str,
    grid: Grid,
    *,
    agg: str = "mean",
    nodata: float | None = None,
) -> np.ndarray:
    """Agrega un raster lon/lat a la rejilla: media o maximo por celda.

    Se lee por franjas horizontales (una por fila de la rejilla) y se
    recortan las columnas de cada celda: leer 14 000 ventanas sueltas del
    GeoTIFF es mucho mas lento que leer 140 franjas.

    Si la fuente esta casi vacia (menos del 50% de pixeles con dato) se
    lanza: una fuente vacia devolveria una rejilla de ceros o de NaN sin
    decir nada.
    """
    if agg not in ("mean", "max"):
        raise ValueError(f"agregacion no soportada: {agg}")

    result = np.full((grid.n_rows, grid.n_cols), np.nan, dtype=np.float64)
    total_px = 0
    valid_px = 0
    with rasterio.open(path) as source:
        if source.transform.b != 0 or source.transform.d != 0:
            raise ValueError("se espera un raster norte-arriba (sin rotacion)")
        missing = source.nodata if nodata is None else nodata
        pixel_y = float(-source.transform.e)

        columns: list[tuple[int, int]] = []
        for col in range(grid.n_cols):
            lon_low = grid.bbox[0] + col * grid.resolution
            lon_high = lon_low + grid.resolution
            col_0 = int(math.floor(round((lon_low - source.transform.c) / source.transform.a, 6)))
            col_1 = int(math.ceil(round((lon_high - source.transform.c) / source.transform.a, 6)))
            columns.append((col_0, max(col_1 - col_0, 1)))

        for row in range(grid.n_rows):
            lat_high = grid.bbox[3] - row * grid.resolution
            lat_low = lat_high - grid.resolution
            row_0 = int(math.floor(round((source.transform.f - lat_high) / pixel_y, 6)))
            row_1 = int(math.ceil(round((source.transform.f - lat_low) / pixel_y, 6)))
            row_1 = max(row_1, row_0 + 1)
            strip = source.read(1, window=Window(0, row_0, source.width, row_1 - row_0)).astype("float64")
            if missing is not None:
                strip[strip == float(missing)] = np.nan
            for col, (col_0, col_1) in enumerate(columns):
                block = strip[:, col_0 : col_0 + col_1]
                if block.size == 0:
                    continue
                total_px += block.size
                valid_px += int(np.count_nonzero(~np.isnan(block)))
                if np.all(np.isnan(block)):
                    continue
                result[row, col] = np.nanmean(block) if agg == "mean" else np.nanmax(block)

    if total_px and valid_px / total_px < MIN_VALID_FRACTION:
        raise RuntimeError(
            f"la fuente {path} esta casi vacia: solo el {valid_px / total_px:.1%} de los pixeles "
            f"tiene dato (se exige el {MIN_VALID_FRACTION:.0%}). La rejilla seria de ceros."
        )
    return result


# ─────────────────────────────────────────────────────────────────────────────
#  Recorte por AOI
# ─────────────────────────────────────────────────────────────────────────────
def aoi_mask(aoi: AOI, *, n_rows: int, n_cols: int) -> np.ndarray:
    """Mascara booleana (n_rows, n_cols) de la geometria del AOI.

    La rejilla es la del bbox del AOI (la de la region). Sin geometria la
    mascara es entera: el bbox ya define el area.
    """
    if aoi.geometry is None:
        return np.ones((n_rows, n_cols), dtype=bool)
    west, south, east, north = aoi.bbox
    transform = rio_transform.from_origin(west, north, (east - west) / n_cols, (north - south) / n_rows)
    mask = rasterize(
        [aoi.geometry],
        out_shape=(n_rows, n_cols),
        transform=transform,
        fill=0,
        default_value=1,
        dtype="uint8",
    )
    return np.asarray(mask, dtype=bool)


def clip_dataset_to_aoi(
    path: Path | str,
    aoi: AOI,
    out_path: Path | str | None = None,
    *,
    nodata: float | None = None,
) -> Path:
    """Recorta un raster al AOI: por ventana si no hay poligono, con mascara si lo hay.

    La geometria del AOI esta en lon/lat (EPSG:4326): el raster de entrada
    tiene que estar en el mismo CRS. Lo que queda fuera del poligono se
    escribe como nodata.
    """
    source_path = Path(path)
    destination = Path(out_path) if out_path is not None else source_path

    with rasterio.open(source_path) as source:
        if aoi.geometry is not None and source.crs is not None and source.crs.to_string() != aoi.crs:
            raise ValueError(
                f"el raster {source_path.name} esta en {source.crs.to_string()} y la geometria del AOI "
                f"esta en {aoi.crs}: no se puede aplicar la mascara sin reproyectar"
            )
        window = bbox_window(source.transform, aoi.bbox)
        col_start = max(0, int(window.col_off))
        row_start = max(0, int(window.row_off))
        width = min(int(window.width), source.width - col_start)
        height = min(int(window.height), source.height - row_start)
        if width <= 0 or height <= 0:
            raise RuntimeError(f"el AOI {aoi.bbox} no solapa el raster {source_path.name}")
        read_window = Window(col_start, row_start, width, height)
        data = source.read(1, window=read_window)
        transform = source.window_transform(read_window)
        crs = source.crs
        fill = nodata if nodata is not None else source.nodata

    out_data = data
    out_nodata = fill
    if aoi.geometry is not None:
        mask = rasterize(
            [aoi.geometry],
            out_shape=(height, width),
            transform=transform,
            fill=0,
            default_value=1,
            dtype="uint8",
        ).astype(bool)
        if fill is None:
            out_data = np.where(mask, data.astype("float64"), np.nan)
            out_nodata = None
        else:
            out_data = np.where(mask, data, np.asarray(fill, dtype=data.dtype))

    destination.parent.mkdir(parents=True, exist_ok=True)
    with rasterio.open(
        destination,
        "w",
        driver="GTiff",
        width=width,
        height=height,
        count=1,
        dtype=out_data.dtype,
        crs=crs,
        transform=transform,
        nodata=out_nodata,
    ) as output:
        output.write(out_data, 1)
    return destination


def clip_netcdf_to_aoi(
    path: Path | str,
    aoi: AOI,
    out_path: Path | str | None = None,
    *,
    force: bool = False,
) -> Path:
    """Aplica la geometria del AOI a un NetCDF (time, lat, lon).

    Las celdas fuera del poligono quedan a NaN: ahi no hay dato. Sin geometria
    el fichero no se toca (el bbox ya define el area). El recorte solo se
    materializa si cabe en el presupuesto de datos (10 GB por defecto;
    `force` lo salta).
    """
    source_path = Path(path)
    destination = Path(out_path) if out_path is not None else source_path
    if aoi.geometry is None:
        return destination

    with xr.open_dataset(source_path) as dataset:
        data = dataset.load()

    mask = _netcdf_mask(aoi, data)
    for name, variable in list(data.data_vars.items()):
        if {"lat", "lon"} <= set(variable.dims):
            data[name] = variable.where(mask)

    encoding = {name: {"_FillValue": np.float32(np.nan)} for name in data.data_vars if data[name].dtype.kind == "f"}
    destination.parent.mkdir(parents=True, exist_ok=True)
    temporary = destination.with_name(destination.name + ".tmp")
    data.to_netcdf(temporary, format="NETCDF4", engine="netcdf4", encoding=encoding)
    data.close()
    replace_file(temporary, destination, force=force)
    return destination


def _netcdf_mask(aoi: AOI, dataset: xr.Dataset) -> xr.DataArray:
    """Mascara (lat, lon) del poligono del AOI sobre la rejilla del NetCDF."""
    if "lat" not in dataset.coords or "lon" not in dataset.coords:
        raise ValueError("el NetCDF necesita las coordenadas lat/lon para aplicar la geometria")
    lat = np.asarray(dataset["lat"].values, dtype="float64")
    lon = np.asarray(dataset["lon"].values, dtype="float64")
    dlon = abs(float(lon[1] - lon[0]))
    dlat = abs(float(lat[1] - lat[0]))
    transform = rio_transform.from_origin(
        float(lon.min()) - dlon / 2,
        float(lat.max()) + dlat / 2,
        dlon,
        dlat,
    )
    mask = rasterize(
        [aoi.geometry],
        out_shape=(lat.size, lon.size),
        transform=transform,
        fill=0,
        default_value=1,
        dtype="uint8",
    )
    if lat[0] < lat[-1]:
        mask = mask[::-1, :]
    return xr.DataArray(mask.astype(bool), dims=("lat", "lon"), coords={"lat": lat, "lon": lon})


# ─────────────────────────────────────────────────────────────────────────────
#  Manifest
# ─────────────────────────────────────────────────────────────────────────────
def manifest_path() -> Path:
    """Ruta del manifest de trazabilidad (data/raw/manifest.json)."""
    return Path(paths.RAW_DATA_DIR) / "manifest.json"


def file_record(path: Path | str) -> dict[str, Any]:
    """Ficha de trazabilidad de un fichero: ruta, sha256 y tamano en bytes."""
    resolved = Path(path)
    if not resolved.exists():
        return {"path": str(resolved), "sha256": None, "bytes": None}
    return {
        "path": str(resolved),
        "sha256": sha256_file(resolved),
        "bytes": resolved.stat().st_size,
    }


def write_manifest_entry(
    dataset: str,
    *,
    source_url: str,
    retrieved_at: str | None = None,
    sha256: str | None = None,
    bytes_: int | None = None,
    bbox: Sequence[float] | None = None,
    crs: str | None = None,
    license_: str | None = None,
    attribution: str | None = None,
    files: Sequence[Path | str] | None = None,
    path: Path | str | None = None,
    region: Region | None = None,
    extra: dict[str, Any] | None = None,
) -> Path:
    """Anade (o reemplaza) la entrada de un dataset en data/raw/manifest.json.

    ``sha256`` y ``bytes`` son los del fichero principal (el primero de
    ``files``) y cada fichero lleva ademas su propia ficha. Con ``region`` se
    registra de que region del catalogo viene el area (id, version del
    catalogo y geometria). ``extra`` añade campos propios del modo de lectura
    (por ejemplo ``hrefs``, ``window``, ``array_bytes`` y ``cache_hit``).
    """
    target = Path(path) if path is not None else manifest_path()
    target.parent.mkdir(parents=True, exist_ok=True)

    manifest: dict[str, Any] = {}
    if target.exists():
        manifest = json.loads(target.read_text(encoding="utf-8"))

    records = [file_record(item) for item in (files or [])]
    entry: dict[str, Any] = {
        "source_url": source_url,
        "retrieved_at": retrieved_at or utc_now(),
        "sha256": sha256 if sha256 is not None else (records[0]["sha256"] if records else None),
        "bytes": bytes_ if bytes_ is not None else (records[0]["bytes"] if records else None),
        "bbox": [float(v) for v in bbox] if bbox is not None else None,
        "crs": crs,
        "license": license_,
        "attribution": attribution,
        "region_id": region.id if region is not None else None,
        "catalog_version": region.catalog_version if region is not None else None,
        "geometry": region.geometry if region is not None else None,
        "files": records,
    }
    if extra:
        entry.update(extra)
    manifest[dataset] = entry
    target.write_text(json.dumps(manifest, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return target


def annotate_manifest_region(region: Region, datasets: Sequence[str], *, path: Path | str | None = None) -> Path:
    """Anade la region (id, version del catalogo y geometria) a las entradas del manifest.

    Los modulos de descarga escriben su entrada con el bbox que les pasan; quien
    sabe de donde salio ese bbox es la region, y se anade despues.
    """
    target = Path(path) if path is not None else manifest_path()
    if not target.exists():
        return target

    manifest = json.loads(target.read_text(encoding="utf-8"))
    for dataset in datasets:
        entry = manifest.get(dataset)
        if not isinstance(entry, dict):
            continue
        entry["region_id"] = region.id
        entry["catalog_version"] = region.catalog_version
        entry["geometry"] = region.geometry
    target.write_text(json.dumps(manifest, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return target
