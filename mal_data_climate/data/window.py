"""Lectura por ventana de COG remotos, sin materializar el dataset.

Todos los productos del pipeline (CHIRPS, Copernicus DEM y JRC GSW) se
sirven como COG: un GeoTIFF con teselas internas pensado para que GDAL haga
`Range requests` y baje solo los bloques de la ventana pedida. Este modulo
convierte "descargar el dataset" en "leer el bbox que necesito".

La lectura remota usa ``/vsicurl/``. Importar ``base`` garantiza que las
variables de GDAL (``GDAL_DISABLE_READDIR_ON_OPEN``, reintentos, multirange)
estan fijadas antes de abrir el primer COG.

La cache es de ventanas, no del fichero: un ``.npz`` por (URL sin query,
bbox, CRS y tipo de dato) en un directorio **fuera del repositorio**. Que la
URL se guarde sin la query es deliberado: las URLs de Planetary Computer
llevan una firma SAS que cambia en cada firma, y si formara parte de la clave
la cache no seria idempotente.
"""

from __future__ import annotations

import hashlib
import json
import os
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Sequence

import numpy as np
import rasterio
from rasterio import Affine
from rasterio.windows import Window as RasterioWindow

# El import fija GDAL_ENV antes de abrir cualquier COG (ver base.py).
from mal_data_climate.data.budget import DATA_BUDGET_GB
from mal_data_climate.data.download import base as _base  # noqa: F401
from mal_data_climate.data.download.base import BBox, StacItem, bbox_window, intersect_bbox, item_bbox, sign_all
from mal_data_climate.utils import paths

#: Variable de entorno que fija el directorio de cache de ventanas.
CACHE_ENV = "MCLIMATE_CACHE"

#: Cache por defecto: en el home, nunca dentro del repositorio.
DEFAULT_CACHE_DIR = Path.home() / ".cache" / "mal-data-climate"

#: Tope por defecto de la cache en GB (``MCLIMATE_CACHE_MAX_GB`` lo cambia).
DEFAULT_MAX_CACHE_GB = DATA_BUDGET_GB
CACHE_MAX_ENV = "MCLIMATE_CACHE_MAX_GB"

#: Tipo de dato con el que se lee cada producto (entra en la clave de cache).
#: Para llamadas genericas sin `product` se usa "native": el dtype real se
#: guarda en el `.npz` y da igual para localizar la entrada.
PRODUCT_DTYPES: dict[str, str] = {
    "dem": "int16",
    "gsw": "uint8",
    "chirps": "float32",
    "chirps_monthly": "float32",
    "chirps_daily": "float32",
}


@dataclass(frozen=True)
class Window:
    """Una ventana leida de un COG, con su procedencia.

    ``array`` son los pixeles de la ventana (una banda), ``transform`` la
    georreferencia de esa ventana, ``window`` el recorte en pixeles del COG
    original y ``bbox`` el bbox pedido. ``array_bytes`` es el tamaño del array
    leido (0 si la ventana sale de la cache), no los bytes transferidos: GDAL
    pide bloques y cabeceras completas, asi que lo que viaja por HTTP es mayor
    y se valida en el test con un servidor que cuenta respuestas ``Range``.
    """

    array: np.ndarray
    transform: Affine
    crs: str
    href: str
    window: RasterioWindow
    bbox: BBox
    cache_hit: bool
    array_bytes: int | None
    product: str | None


def resolve_cache_dir(cache_dir: Path | str | None = None) -> Path:
    """Directorio de cache: argumento > ``MCLIMATE_CACHE`` > ``~/.cache``.

    La cache no puede vivir dentro del repositorio: los datos crudos y los
    derivados ya ocupan su sitio y la cache es descartable. Si el directorio
    resuelto cae dentro de ``PROJECT_DIR`` se lanza un ``ValueError``.
    """
    if cache_dir is not None:
        resolved = Path(cache_dir).expanduser().resolve()
    else:
        from_env = os.environ.get(CACHE_ENV)
        resolved = Path(from_env).expanduser().resolve() if from_env else DEFAULT_CACHE_DIR.resolve()

    project = paths.PROJECT_DIR.resolve()
    if resolved == project or resolved.is_relative_to(project):
        raise ValueError(f"la cache de ventanas no puede vivir dentro del repositorio: {resolved}")
    return resolved


def window_cache_path(
    href: str,
    bbox: BBox,
    *,
    crs: str = "EPSG:4326",
    cache_dir: Path | str | None = None,
    product: str | None = None,
) -> Path:
    """Ruta del ``.npz`` de una ventana (la clave incluye la URL sin query)."""
    directory = resolve_cache_dir(cache_dir)
    dtype = PRODUCT_DTYPES.get(product or "", "native")
    key = {
        "href": _without_query(href),
        "bbox": [round(float(value), 8) for value in bbox],
        "crs": crs,
        "dtype": dtype,
    }
    digest = hashlib.sha256(json.dumps(key, sort_keys=True).encode("utf-8")).hexdigest()
    return directory / (product or "default") / f"{digest}.npz"


def is_window_cached(
    href: str,
    bbox: BBox,
    *,
    crs: str = "EPSG:4326",
    cache_dir: Path | str | None = None,
    product: str | None = None,
) -> bool:
    """Si la ventana ya esta en la cache (sin abrir el COG ni pedir la firma)."""
    return window_cache_path(href, bbox, crs=crs, cache_dir=cache_dir, product=product).exists()


def cache_bytes(cache_dir: Path | str | None = None) -> int:
    """Bytes que ocupa hoy la cache de ventanas."""
    directory = resolve_cache_dir(cache_dir)
    return sum(path.stat().st_size for path in directory.rglob("*") if path.is_file())


def evict(cache_dir: Path | str | None = None, max_gb: float | None = None) -> dict[str, int | float]:
    """Borrar entradas por LRU (mtime) hasta que la cache quepa en ``max_gb``.

    La entrada mas antigua es la que hace mas tiempo que no se usa: leer de la
    cache actualiza su ``mtime`` (``_load_cached``), asi que el orden es el de
    uso real y no el de escritura. Devuelve las cuentas antes y despues para
    poder instrumentar el resultado.
    """
    directory = resolve_cache_dir(cache_dir)
    limit_gb = _max_cache_gb() if max_gb is None else max_gb
    limit_bytes = max(0, int(limit_gb * 1_000_000_000))
    files = sorted(
        (path for path in directory.rglob("*") if path.is_file()),
        key=lambda path: path.stat().st_mtime,
    )
    before = sum(path.stat().st_size for path in files)
    total = before
    evicted = 0
    for path in files:
        if total <= limit_bytes:
            break
        size = path.stat().st_size
        path.unlink()
        total -= size
        evicted += 1
    return {"before_bytes": before, "after_bytes": total, "evicted_files": evicted, "limit_bytes": limit_bytes}


def purge_cache(cache_dir: Path | str | None = None) -> dict[str, int]:
    """Vacia la cache de ventanas (solo ella: los derivados no viven aqui)."""
    directory = resolve_cache_dir(cache_dir)
    files = [path for path in directory.rglob("*") if path.is_file()]
    before = sum(path.stat().st_size for path in files)
    for path in files:
        path.unlink()
    return {"files": len(files), "bytes": before}


def _max_cache_gb() -> float:
    """Tope de cache: ``MCLIMATE_CACHE_MAX_GB`` o el valor por defecto."""
    from_env = os.environ.get(CACHE_MAX_ENV)
    return float(from_env) if from_env else DEFAULT_MAX_CACHE_GB


def read_cog_window(
    href: str,
    bbox: BBox,
    *,
    crs: str = "EPSG:4326",
    cache_dir: Path | str | None = None,
    product: str | None = None,
) -> Window:
    """Lee la ventana de un COG remoto (o local) y devuelve el array con su procedencia.

    Si la ventana esta en la cache se devuelve sin ninguna peticion HTTP
    (``cache_hit=True`` y ``array_bytes=0``). Si no, GDAL abre la URL con
    ``/vsicurl/`` y baja solo los bloques de la ventana. La cache se escribe
    de forma atomica (``.part`` + ``os.replace``): una entrada esta entera o
    no esta.
    """
    cache_path = window_cache_path(href, bbox, crs=crs, cache_dir=cache_dir, product=product)
    if cache_path.exists():
        return _load_cached(cache_path, href, bbox, product)

    source_href = _vsi_href(href)
    with rasterio.open(source_href) as source:
        source_crs = source.crs.to_string() if source.crs is not None else crs
        if source_crs != crs:
            raise ValueError(f"el COG esta en {source_crs}, se pidio {crs}: no se reproyecta")
        window = bbox_window(source.transform, bbox)
        data = source.read(1, window=window)
        transform = source.window_transform(window)

    result = Window(
        array=data,
        transform=transform,
        crs=source_crs,
        href=href,
        window=window,
        bbox=(float(bbox[0]), float(bbox[1]), float(bbox[2]), float(bbox[3])),
        cache_hit=False,
        array_bytes=int(data.nbytes),
        product=product,
    )
    _save_cached(cache_path, result)
    return result


def read_stac_windows(
    items: Sequence[StacItem],
    bbox: BBox,
    *,
    product: str,
    crs: str = "EPSG:4326",
    cache_dir: Path | str | None = None,
) -> list[Window]:
    """Ventana de cada item STAC que solapa `bbox`, firmando solo lo que falta.

    Las URLs de Planetary Computer se firman en serie. Una ventana que ya esta
    en la cache se lee sin firmar: repetir la lectura no toca la red (ni el
    endpoint de SAS).
    """
    pending: list[tuple[StacItem, BBox]] = []
    windows: list[Window] = []
    for item in items:
        overlap = intersect_bbox(bbox, item_bbox(item))
        if overlap is None:
            continue
        if is_window_cached(item.href, overlap, crs=crs, cache_dir=cache_dir, product=product):
            windows.append(read_cog_window(item.href, overlap, crs=crs, cache_dir=cache_dir, product=product))
        else:
            pending.append((item, overlap))

    signed = sign_all([item.href for item, _ in pending])
    for (_, overlap), href in zip(pending, signed):
        windows.append(read_cog_window(href, overlap, crs=crs, cache_dir=cache_dir, product=product))
    return windows


def record_provenance(provenance: dict[str, Any], window: Window) -> None:
    """Apunta una lectura en el resumen de procedencia del manifest.

    El ``href`` se guarda sin query: la firma SAS caduca y no debe quedar en
    el manifest.
    """
    provenance["hrefs"].append(_without_query(window.href))
    provenance["window"].append([float(window.window.col_off), float(window.window.row_off), float(window.window.width), float(window.window.height)])
    provenance["array_bytes"] += int(window.array_bytes or 0)
    provenance["cache_hit"] = bool(provenance["cache_hit"]) and window.cache_hit


def _without_query(href: str) -> str:
    """URL sin la query (la firma SAS cambia en cada firma)."""
    return href.partition("?")[0]


def _vsi_href(href: str) -> str:
    """Ruta que entiende GDAL: ``/vsicurl/`` para HTTP(S), el resto tal cual."""
    if href.startswith(("/vsi", "file://")):
        return href
    if href.startswith(("http://", "https://")):
        return f"/vsicurl/{href}"
    return href


def _load_cached(cache_path: Path, href: str, bbox: BBox, product: str | None) -> Window:
    """Carga una ventana de la cache sin tocar la red (y marca su uso para la LRU)."""
    os.utime(cache_path, None)
    with np.load(cache_path, allow_pickle=False) as payload:
        array = np.asarray(payload["array"])
        transform = Affine(*[float(value) for value in payload["transform"]])
        crs = str(payload["crs"])
        stored_href = str(payload["href"])
        window = RasterioWindow(*[float(value) for value in payload["window"]])
    return Window(
        array=array,
        transform=transform,
        crs=crs,
        href=stored_href,
        window=window,
        bbox=(float(bbox[0]), float(bbox[1]), float(bbox[2]), float(bbox[3])),
        cache_hit=True,
        array_bytes=0,
        product=product,
    )


def _save_cached(cache_path: Path, window: Window) -> None:
    """Escribe la ventana en la cache (atomico: `.part` + rename)."""
    cache_path.parent.mkdir(parents=True, exist_ok=True)
    partial = cache_path.with_name(cache_path.name + ".part")
    transform = window.transform
    affine = [
        float(transform.a),
        float(transform.b),
        float(transform.c),
        float(transform.d),
        float(transform.e),
        float(transform.f),
    ]
    raster_window = [
        float(window.window.col_off),
        float(window.window.row_off),
        float(window.window.width),
        float(window.window.height),
    ]
    with open(partial, "wb") as handle:
        np.savez_compressed(
            handle,
            array=np.asarray(window.array),
            transform=np.asarray(affine, dtype="float64"),
            crs=str(window.crs),
            href=str(window.href),
            window=np.asarray(raster_window, dtype="float64"),
        )
    os.replace(partial, cache_path)
