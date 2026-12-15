"""Cliente NASA POWER (diaria, sin credenciales) para el AOI de Kumasi — HYDRO-004.

Descarga **real** del endpoint diario de NASA POWER
(``power.larc.nasa.gov``; acceso anónimo verificado HTTP 200 el 2026-12-15):

* **Punto** (``/api/temporal/daily/point``): una coordenada.
* **Regional** (``/api/temporal/daily/regional``): rejilla sobre un bbox,
  pero la propia API exige literalmente «at least a 2 degree range in
  latitude/longitude; otherwise use the point endpoint» (HTTP 422
  verificado para el bbox de Kumasi, 0,45° × 0,35°). Por eso el AOI de
  Kumasi se descarga **por punto**: una rejilla de centros cada ~0,5°
  (paso de la rejilla nativa MERRA-2) cuyo único centro dentro del bbox es
  (−1,6, 6,75). Pedir más puntos dentro del mismo píxel MERRA-2 sería
  inventar detalle espacial que la fuente no resuelve.

Variables (unidades de la API vía JSON): ``PRECTOTCORR`` (mm/día),
``T2M``/``T2M_MAX``/``T2M_MIN``/``T2MDEW`` (°C), ``RH2M`` (%),
``WS2M`` (m/s), ``ALLSKY_SFC_SW_DWN`` y ``ALLSKY_SFC_LW_DWN`` (MJ/m²/día),
``PS`` (kPa). Opcionales de **modelo** (MERRA-2 land surface, índices
adimensionales 0–1, **no** observación ni target de calibración):
``GWETTOP``/``GWETROOT`` — van etiquetadas como modelo en el fichero y en
este módulo.

La ET0 FAO-56 Penman-Monteith se calcula en
``mal_data_climate.ml.hydrology.penman_monteith_et0_from_nasa_power_series``
(la física no se duplica aquí); este módulo aporta descarga, parseo
(fill −999 → NaN), guardado con procedencia (URL, fecha UTC, sha256 del
payload y del fichero) y la comparación con la ET0 Open-Meteo/ERA5 de
HYDRO-003. Método y limitaciones: ``docs/references/23-nasa-power.md``.

    python -m mal_data_climate.ml.nasa_power --demo
"""

from __future__ import annotations

import argparse
import hashlib
import json
import time
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from datetime import date, datetime, timezone
from pathlib import Path
from typing import Any

import numpy as np
import requests

from mal_data_climate.ml.hydrology import penman_monteith_et0_from_nasa_power_series, penman_monteith_series

__all__ = [
    "DEFAULT_KUMASI_2020_PATH",
    "DEFAULT_OPENMETEO_PATH",
    "DEFAULT_VARIABLES",
    "KUMASI_BBOX",
    "GRID_STEP_DEG",
    "MODEL_VARIABLES",
    "POINT_URL",
    "REGIONAL_URL",
    "NasaPowerPointSeries",
    "build_point_url",
    "build_regional_url",
    "download_grid_series",
    "download_kumasi_2020",
    "download_point_series",
    "download_regional_series",
    "grid_points",
    "kumasi_grid_points",
    "load_or_download_kumasi_2020",
    "load_series_file",
    "parse_point_series",
    "parse_regional_series",
    "run_demo",
    "save_series_file",
]

#: Endpoint diario por punto (acceso anónimo, sin clave).
POINT_URL = "https://power.larc.nasa.gov/api/temporal/daily/point"

#: Endpoint diario regional (exige ≥2° de rango en lat y lon; ver docstring).
REGIONAL_URL = "https://power.larc.nasa.gov/api/temporal/daily/regional"

#: AOI de referencia (entorno de Kumasi), WGS84 (oeste, sur, este, norte).
KUMASI_BBOX: tuple[float, float, float, float] = (-1.85, 6.5, -1.4, 6.85)

#: Paso de la rejilla de puntos (~resolución nativa MERRA-2).
GRID_STEP_DEG = 0.5

#: Variables observadas/modeladas del producto pedidas por defecto.
DEFAULT_VARIABLES: tuple[str, ...] = (
    "PRECTOTCORR",
    "T2M",
    "T2M_MAX",
    "T2M_MIN",
    "T2MDEW",
    "RH2M",
    "WS2M",
    "ALLSKY_SFC_SW_DWN",
    "ALLSKY_SFC_LW_DWN",
    "PS",
)

#: Índices de humedad del suelo MERRA-2: salida del modelo de superficie,
#: NO una observación. Nunca target de calibración.
MODEL_VARIABLES: tuple[str, ...] = ("GWETTOP", "GWETROOT")

#: Fichero por defecto de la descarga Kumasi 2020 (fuera de git).
DEFAULT_KUMASI_2020_PATH = Path("data/processed/nasa_power_kumasi_2020.json")

#: Forcing Open-Meteo/ERA5 de HYDRO-003 (comparación ET0, si existe).
DEFAULT_OPENMETEO_PATH = Path("data/processed/openmeteo_kumasi_2020.json")

_FILL_DEFAULT = -999.0


@dataclass(frozen=True)
class NasaPowerPointSeries:
    """Serie diaria NASA POWER de un punto, ya parseada (fill → NaN).

    ``dates`` son fechas ISO ``YYYY-MM-DD`` estrictamente crecientes;
    ``variables`` mapea nombre NASA → array float de la misma longitud
    (NaN donde la API devolvió el fill). ``url``/``payload_sha256``
    trazan la descarga de origen (vacíos si la serie viene de un fixture).
    """

    latitude: float
    longitude: float
    elevation_m: float | None
    dates: tuple[str, ...]
    variables: dict[str, np.ndarray]
    units: dict[str, str] = field(default_factory=dict)
    sources: tuple[str, ...] = ()
    fill_value: float = _FILL_DEFAULT
    url: str = ""
    payload_sha256: str = ""

    def __post_init__(self) -> None:
        if len(self.dates) == 0:
            raise ValueError("series sin fechas")
        for name, values in self.variables.items():
            if values.shape != (len(self.dates),):
                raise ValueError(f"variable {name} con longitud {values.shape} distinta de fechas ({len(self.dates)},)")

    def variable(self, name: str) -> np.ndarray:
        """Array de una variable (KeyError si no se descargó)."""
        return self.variables[name]

    def to_dict(self) -> dict[str, Any]:
        """Forma JSON guardable: NaN → ``null`` (JSON válido, sin token NaN)."""
        return {
            "latitude": self.latitude,
            "longitude": self.longitude,
            "elevation_m": self.elevation_m,
            "dates": list(self.dates),
            "variables": {name: [None if np.isnan(v) else float(v) for v in values] for name, values in self.variables.items()},
            "units": dict(self.units),
            "sources": list(self.sources),
            "fill_value": self.fill_value,
            "url": self.url,
            "payload_sha256": self.payload_sha256,
        }


# ---------------------------------------------------------------------------
# URLs
# ---------------------------------------------------------------------------


def _api_date(value: str | date) -> str:
    """Normaliza ``YYYY-MM-DD``/``YYYYMMDD``/date a ``YYYYMMDD`` (formato API)."""
    if isinstance(value, date):
        return value.strftime("%Y%m%d")
    text = value.strip()
    try:
        parsed = date.fromisoformat(text) if "-" in text else datetime.strptime(text, "%Y%m%d").date()
    except ValueError as exc:
        raise ValueError(f"fecha inválida (se espera YYYY-MM-DD o YYYYMMDD): {value!r}") from exc
    return parsed.strftime("%Y%m%d")


def _check_lat_lon(latitude: float, longitude: float) -> None:
    if not -90.0 <= latitude <= 90.0:
        raise ValueError(f"latitude fuera de [-90, 90]: {latitude}")
    if not -180.0 <= longitude <= 180.0:
        raise ValueError(f"longitude fuera de [-180, 180]: {longitude}")


def _join_url(endpoint: str, params: Sequence[tuple[str, str]]) -> str:
    # Valores seguros por construcción (números, YYYYMMDD, nombres [A-Z0-9_]):
    # no se escapan comas para que la URL guardada en la procedencia sea legible.
    query = "&".join(f"{key}={value}" for key, value in params)
    return f"{endpoint}?{query}"


def _check_parameters(parameters: Sequence[str]) -> None:
    if not parameters:
        raise ValueError("parameters vacío: pide al menos una variable NASA POWER")
    for name in parameters:
        if not name.replace("_", "").isalnum() or name != name.upper():
            raise ValueError(f"nombre de parámetro NASA POWER inválido: {name!r}")


def build_point_url(
    latitude: float,
    longitude: float,
    start: str | date,
    end: str | date,
    parameters: Sequence[str] = DEFAULT_VARIABLES,
) -> str:
    """URL del endpoint diario por punto (validada, sin ejecutar la petición)."""
    _check_lat_lon(latitude, longitude)
    _check_parameters(parameters)
    return _join_url(
        POINT_URL,
        [
            ("parameters", ",".join(parameters)),
            ("community", "AG"),
            ("longitude", f"{longitude:g}"),
            ("latitude", f"{latitude:g}"),
            ("start", _api_date(start)),
            ("end", _api_date(end)),
            ("format", "JSON"),
        ],
    )


def build_regional_url(
    latitude_min: float,
    latitude_max: float,
    longitude_min: float,
    longitude_max: float,
    start: str | date,
    end: str | date,
    parameters: Sequence[str] = DEFAULT_VARIABLES,
) -> str:
    """URL del endpoint diario regional (la API exige ≥2° por eje)."""
    for lat in (latitude_min, latitude_max):
        _check_lat_lon(lat, longitude_min)
    for lon in (longitude_min, longitude_max):
        _check_lat_lon(latitude_min, lon)
    if not latitude_min < latitude_max or not longitude_min < longitude_max:
        raise ValueError("rangos regionales invertidos o vacíos")
    _check_parameters(parameters)
    return _join_url(
        REGIONAL_URL,
        [
            ("parameters", ",".join(parameters)),
            ("community", "AG"),
            ("longitude-min", f"{longitude_min:g}"),
            ("longitude-max", f"{longitude_max:g}"),
            ("latitude-min", f"{latitude_min:g}"),
            ("latitude-max", f"{latitude_max:g}"),
            ("start", _api_date(start)),
            ("end", _api_date(end)),
            ("format", "JSON"),
        ],
    )


# ---------------------------------------------------------------------------
# Rejilla de puntos sobre un bbox
# ---------------------------------------------------------------------------


def grid_points(bbox: tuple[float, float, float, float], step_deg: float = GRID_STEP_DEG) -> tuple[tuple[float, float], ...]:
    """Centros de celdas de ``step_deg`` caídos dentro de ``bbox`` (lat, lon).

    Centros en ``sur+paso/2, …`` mientras queden ≤ borde norte (idem lon).
    Si el paso es mayor que el bbox y no cae ningún centro, devuelve el
    centro del bbox: un único punto representativo, nunca cero puntos.
    Orden: latitud sur→norte, longitud oeste→este (como el regional).
    """
    west, south, east, north = bbox
    if step_deg <= 0:
        raise ValueError(f"step_deg debe ser > 0: {step_deg}")
    if not west < east or not south < north:
        raise ValueError(f"bbox invertido o vacío: {bbox}")
    lats: list[float] = []
    lat = south + step_deg / 2.0
    while lat <= north + 1e-9:
        lats.append(round(lat, 10))
        lat += step_deg
    lons: list[float] = []
    lon = west + step_deg / 2.0
    while lon <= east + 1e-9:
        lons.append(round(lon, 10))
        lon += step_deg
    if not lats or not lons:
        return (((south + north) / 2.0, (west + east) / 2.0),)
    return tuple((la, lo) for la in lats for lo in lons)


def kumasi_grid_points(step_deg: float = GRID_STEP_DEG) -> tuple[tuple[float, float], ...]:
    """Puntos MERRA-2 del AOI Kumasi: con paso 0,5° hay exactamente uno.

    El bbox (0,45° × 0,35°) es menor que una celda nativa (~0,5° × 0,625°):
    el centro de celda (−1,6, 6,75) representa al AOI sin fingir detalle.
    """
    return grid_points(KUMASI_BBOX, step_deg=step_deg)


# ---------------------------------------------------------------------------
# Parseo de respuestas (puras, testeables offline)
# ---------------------------------------------------------------------------


def _iso_key(key: str) -> str:
    text = key.strip()
    try:
        parsed = date.fromisoformat(text) if "-" in text else datetime.strptime(text, "%Y%m%d").date()
    except ValueError as exc:
        raise ValueError(f"clave de fecha NASA POWER inválida: {key!r}") from exc
    return parsed.isoformat()


def _parse_feature(
    feature: Mapping[str, Any],
    parameters_meta: Mapping[str, Any],
    header: Mapping[str, Any],
    *,
    url: str = "",
    payload_sha256: str = "",
) -> NasaPowerPointSeries:
    geometry = feature.get("geometry")
    properties = feature.get("parameter") or feature.get("properties", {}).get("parameter")  # point: properties.parameter
    if not isinstance(geometry, Mapping) or not isinstance(properties, Mapping):
        raise ValueError("respuesta NASA POWER sin geometry/properties.parameter")
    coordinates = geometry.get("coordinates")
    if not isinstance(coordinates, Sequence) or len(coordinates) < 2:
        raise ValueError(f"geometry.coordinates inválidas: {coordinates!r}")
    longitude, latitude = float(coordinates[0]), float(coordinates[1])
    elevation = float(coordinates[2]) if len(coordinates) > 2 and coordinates[2] is not None else None
    fill_value = float(header.get("fill_value", _FILL_DEFAULT))
    raw_variables: dict[str, Mapping[str, Any]] = {}
    date_keys: set[str] = set()
    for name, series in properties.items():
        if not isinstance(series, Mapping):
            raise ValueError(f"variable {name} sin serie por fechas")
        raw_variables[str(name)] = series
        date_keys.update(str(k) for k in series)
    if not date_keys:
        raise ValueError("respuesta NASA POWER sin fechas")
    ordered_keys = sorted(date_keys, key=_iso_key)
    dates = tuple(_iso_key(k) for k in ordered_keys)
    variables: dict[str, np.ndarray] = {}
    for name, series in raw_variables.items():
        if {str(k) for k in series} != date_keys:
            raise ValueError(f"variable {name} con fechas distintas al resto de la respuesta")
        values = np.array([np.nan if series[k] is None or float(series[k]) == fill_value else float(series[k]) for k in ordered_keys], dtype=float)
        variables[name] = values
    units = {str(name): str(meta.get("units", "")) for name, meta in parameters_meta.items() if isinstance(meta, Mapping)}
    sources = tuple(str(s) for s in header.get("sources", ()) if isinstance(header.get("sources"), Sequence))
    return NasaPowerPointSeries(
        latitude=latitude,
        longitude=longitude,
        elevation_m=elevation,
        dates=dates,
        variables=variables,
        units=units,
        sources=sources,
        fill_value=fill_value,
        url=url,
        payload_sha256=payload_sha256,
    )


def _mapping_or_empty(value: Any) -> Mapping[str, Any]:
    return value if isinstance(value, Mapping) else {}


def parse_point_series(payload: Mapping[str, Any], *, url: str = "", payload_sha256: str = "") -> NasaPowerPointSeries:
    """Parsea la respuesta del endpoint point (un ``Feature`` con geometry)."""
    header = _mapping_or_empty(payload.get("header"))
    meta = _mapping_or_empty(payload.get("parameters"))
    return _parse_feature(payload, meta, header, url=url, payload_sha256=payload_sha256)


def parse_regional_series(payload: Mapping[str, Any], *, url: str = "", payload_sha256: str = "") -> tuple[NasaPowerPointSeries, ...]:
    """Parsea la respuesta regional (``features``: un Feature por punto)."""
    features = payload.get("features")
    if not isinstance(features, Sequence) or len(features) == 0:
        raise ValueError("respuesta regional NASA POWER sin features")
    header = _mapping_or_empty(payload.get("header"))
    meta = _mapping_or_empty(payload.get("parameters"))
    return tuple(_parse_feature(f, meta, header, url=url, payload_sha256=payload_sha256) for f in features if isinstance(f, Mapping))


# ---------------------------------------------------------------------------
# HTTP: timeouts y reintentos acotados
# ---------------------------------------------------------------------------


def _fetch_json(url: str, *, timeout_s: float, max_retries: int, retry_backoff_s: float) -> tuple[dict[str, Any], str]:
    """GET JSON con reintentos acotados; devuelve (payload, sha256 de la respuesta)."""
    if timeout_s <= 0:
        raise ValueError(f"timeout_s debe ser > 0: {timeout_s}")
    if max_retries < 0:
        raise ValueError(f"max_retries debe ser >= 0: {max_retries}")
    if retry_backoff_s < 0:
        raise ValueError(f"retry_backoff_s debe ser >= 0: {retry_backoff_s}")
    last_exc: Exception | None = None
    content = b""
    for attempt in range(max_retries + 1):
        try:
            response = requests.get(url, timeout=timeout_s)
            response.raise_for_status()
            content = bytes(response.content)
            payload_raw: Any = response.json()
            break
        except requests.RequestException as exc:
            last_exc = exc
            if attempt >= max_retries:
                raise
            if retry_backoff_s > 0:
                time.sleep(retry_backoff_s * (2.0**attempt))
    else:  # pragma: no cover - el bucle siempre rompe o relanza
        raise RuntimeError("descarga NASA POWER sin respuesta") from last_exc
    if not isinstance(payload_raw, dict):
        raise ValueError(f"respuesta NASA POWER no es un objeto JSON: {type(payload_raw).__name__}")
    payload: dict[str, Any] = payload_raw
    sha256 = hashlib.sha256(content).hexdigest() if content else hashlib.sha256(json.dumps(payload, sort_keys=True).encode()).hexdigest()
    return payload, sha256


def download_point_series(
    latitude: float,
    longitude: float,
    start: str | date,
    end: str | date,
    parameters: Sequence[str] = DEFAULT_VARIABLES,
    *,
    timeout_s: float = 60.0,
    max_retries: int = 2,
    retry_backoff_s: float = 1.0,
) -> NasaPowerPointSeries:
    """Descarga (red) la serie diaria de un punto, con URL y sha256 adjuntos."""
    url = build_point_url(latitude, longitude, start, end, parameters=parameters)
    payload, sha256 = _fetch_json(url, timeout_s=timeout_s, max_retries=max_retries, retry_backoff_s=retry_backoff_s)
    if payload.get("messages"):
        raise ValueError(f"NASA POWER devolvió errores: {payload['messages']}")
    return parse_point_series(payload, url=url, payload_sha256=sha256)


def download_regional_series(
    latitude_min: float,
    latitude_max: float,
    longitude_min: float,
    longitude_max: float,
    start: str | date,
    end: str | date,
    parameters: Sequence[str] = DEFAULT_VARIABLES,
    *,
    timeout_s: float = 60.0,
    max_retries: int = 2,
    retry_backoff_s: float = 1.0,
) -> tuple[NasaPowerPointSeries, ...]:
    """Descarga (red) la rejilla regional; la API exige ≥2° por eje (422 si no)."""
    url = build_regional_url(latitude_min, latitude_max, longitude_min, longitude_max, start, end, parameters=parameters)
    payload, sha256 = _fetch_json(url, timeout_s=timeout_s, max_retries=max_retries, retry_backoff_s=retry_backoff_s)
    if payload.get("messages"):
        raise ValueError(f"NASA POWER devolvió errores: {payload['messages']}")
    return parse_regional_series(payload, url=url, payload_sha256=sha256)


def download_grid_series(
    points: Sequence[tuple[float, float]],
    start: str | date,
    end: str | date,
    parameters: Sequence[str] = DEFAULT_VARIABLES,
    *,
    timeout_s: float = 60.0,
    max_retries: int = 2,
    retry_backoff_s: float = 1.0,
) -> tuple[NasaPowerPointSeries, ...]:
    """Descarga (red) un punto tras otro, en el orden dado."""
    return tuple(
        download_point_series(lat, lon, start, end, parameters=parameters, timeout_s=timeout_s, max_retries=max_retries, retry_backoff_s=retry_backoff_s)
        for lat, lon in points
    )


# ---------------------------------------------------------------------------
# Guardado con procedencia / carga desde caché
# ---------------------------------------------------------------------------


def save_series_file(
    series: Sequence[NasaPowerPointSeries],
    out_path: Path | str,
    *,
    bbox: tuple[float, float, float, float],
    start: str | date,
    end: str | date,
    variables: Sequence[str],
    model_variables: Sequence[str] = (),
    retrieved_at: str | None = None,
) -> dict[str, Any]:
    """Guarda las series + procedencia; devuelve la procedencia (con sha del fichero).

    El sha256 embebido en ``provenance.points`` es el del payload de cada
    descarga; el sha256 del fichero resultante se devuelve en el dict
    retornado (no puede embeberse en sí mismo) y el demo/doc lo registran.
    """
    if not series:
        raise ValueError("sin series que guardar")
    destination = Path(out_path)
    retrieved = retrieved_at if retrieved_at is not None else datetime.now(timezone.utc).isoformat()
    document: dict[str, Any] = {
        "provenance": {
            "source": "NASA POWER Daily API (power.larc.nasa.gov), acceso anónimo sin credenciales",
            "endpoint": "point",
            "regional_rejected_for_kumasi": (
                "la API regional exige >=2 grados por eje (HTTP 422 verificado); "
                "el AOI mide 0,45x0,35 grados, se usa rejilla de puntos cada ~0,5 grados"
            ),
            "retrieved_at": retrieved,
            "start": _api_date(start),
            "end": _api_date(end),
            "bbox_wgs84": list(bbox),
            "grid_step_deg": GRID_STEP_DEG,
            "variables": list(variables),
            "model_variables": list(model_variables),
            "model_variables_note": (
                "GWETTOP/GWETROOT son indices de humedad del suelo del modelo MERRA-2 "
                "(dimensionless 0-1): no son observacion y no son target de calibracion."
            ),
            "points": [
                {"latitude": s.latitude, "longitude": s.longitude, "elevation_m": s.elevation_m, "url": s.url, "payload_sha256": s.payload_sha256}
                for s in series
            ],
        },
        "points": [s.to_dict() for s in series],
    }
    destination.parent.mkdir(parents=True, exist_ok=True)
    destination.write_text(json.dumps(document, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    provenance: dict[str, Any] = dict(document["provenance"])
    raw = destination.read_bytes()
    provenance["file"] = str(destination)
    provenance["bytes"] = len(raw)
    provenance["sha256"] = hashlib.sha256(raw).hexdigest()
    return provenance


def load_series_file(path: Path | str) -> tuple[NasaPowerPointSeries, ...]:
    """Carga un fichero guardado por ``save_series_file`` (``null`` → NaN)."""
    document: Any = json.loads(Path(path).read_text(encoding="utf-8"))
    if not isinstance(document, dict) or not isinstance(document.get("points"), list):
        raise ValueError(f"fichero NASA POWER sin points[]: {path}")
    provenance_points = document.get("provenance", {}).get("points", []) if isinstance(document.get("provenance"), dict) else []
    loaded: list[NasaPowerPointSeries] = []
    for idx, point in enumerate(document["points"]):
        if not isinstance(point, dict):
            raise ValueError(f"punto {idx} sin objeto JSON en {path}")
        variables = {
            str(name): np.array([np.nan if v is None else float(v) for v in values], dtype=float)
            for name, values in dict(point.get("variables", {})).items()
        }
        prov = provenance_points[idx] if idx < len(provenance_points) and isinstance(provenance_points[idx], dict) else {}
        loaded.append(
            NasaPowerPointSeries(
                latitude=float(point["latitude"]),
                longitude=float(point["longitude"]),
                elevation_m=None if point.get("elevation_m") is None else float(point["elevation_m"]),
                dates=tuple(str(d) for d in point["dates"]),
                variables=variables,
                units={str(k): str(v) for k, v in dict(point.get("units", {})).items()},
                sources=tuple(str(s) for s in point.get("sources", [])),
                fill_value=float(point.get("fill_value", _FILL_DEFAULT)),
                url=str(point.get("url") or prov.get("url", "")),
                payload_sha256=str(point.get("payload_sha256") or prov.get("payload_sha256", "")),
            )
        )
    return tuple(loaded)


def download_kumasi_2020(
    out_path: Path | str = DEFAULT_KUMASI_2020_PATH,
    *,
    year: int = 2020,
    include_model_variables: bool = True,
    timeout_s: float = 60.0,
    max_retries: int = 2,
    retry_backoff_s: float = 1.0,
) -> tuple[tuple[NasaPowerPointSeries, ...], dict[str, Any]]:
    """Descarga (red) Kumasi ``year`` completo por punto y lo guarda con procedencia."""
    parameters: tuple[str, ...] = DEFAULT_VARIABLES + (MODEL_VARIABLES if include_model_variables else ())
    start, end = date(year, 1, 1), date(year, 12, 31)
    series = download_grid_series(
        kumasi_grid_points(), start, end, parameters=parameters, timeout_s=timeout_s, max_retries=max_retries, retry_backoff_s=retry_backoff_s
    )
    provenance = save_series_file(
        series,
        out_path,
        bbox=KUMASI_BBOX,
        start=start,
        end=end,
        variables=DEFAULT_VARIABLES,
        model_variables=MODEL_VARIABLES if include_model_variables else (),
    )
    return series, provenance


def load_or_download_kumasi_2020(
    out_path: Path | str = DEFAULT_KUMASI_2020_PATH,
    *,
    year: int = 2020,
    force_download: bool = False,
    timeout_s: float = 60.0,
    max_retries: int = 2,
    retry_backoff_s: float = 1.0,
) -> tuple[tuple[NasaPowerPointSeries, ...], dict[str, Any]]:
    """Reutiliza la caché JSON si existe (salvo ``force_download``); si no, descarga."""
    destination = Path(out_path)
    if destination.exists() and not force_download:
        document: Any = json.loads(destination.read_text(encoding="utf-8"))
        provenance: dict[str, Any] = dict(document.get("provenance", {})) if isinstance(document, dict) else {}
        raw = destination.read_bytes()
        provenance["file"] = str(destination)
        provenance["bytes"] = len(raw)
        provenance["sha256"] = hashlib.sha256(raw).hexdigest()
        provenance["from_cache"] = True
        return load_series_file(destination), provenance
    series, provenance = download_kumasi_2020(destination, year=year, timeout_s=timeout_s, max_retries=max_retries, retry_backoff_s=retry_backoff_s)
    provenance["from_cache"] = False
    return series, provenance


# ---------------------------------------------------------------------------
# Comparación ET0 con Open-Meteo/HYDRO-003 y demo
# ---------------------------------------------------------------------------


def _openmeteo_et0(path: Path) -> tuple[tuple[str, ...], np.ndarray]:
    """ET0 FAO-56 desde el JSON Open-Meteo de HYDRO-003 (misma física)."""
    document: Any = json.loads(path.read_text(encoding="utf-8"))
    daily: Mapping[str, Any] = document["daily"]
    dates = tuple(str(d) for d in daily["time"])
    tmean = 0.5 * (np.array(daily["temperature_2m_max"], dtype=float) + np.array(daily["temperature_2m_min"], dtype=float))
    solar = np.array(daily["shortwave_radiation_sum"], dtype=float)
    rh_frac = np.array(daily["relative_humidity_2m_mean"], dtype=float) / 100.0
    wind_mps = np.array(daily["wind_speed_10m_mean"], dtype=float) / 3.6  # km/h -> m/s (unidad del fichero)
    valid = np.isfinite(tmean) & np.isfinite(solar) & np.isfinite(rh_frac) & np.isfinite(wind_mps)
    et0 = np.full(len(dates), np.nan, dtype=float)
    if np.any(valid):
        et0[valid] = penman_monteith_series(tmean[valid], solar[valid], rh_frac[valid], wind_mps[valid])
    return dates, et0


def _compare_et0(nasa_dates: Sequence[str], nasa_et0: np.ndarray, other_dates: Sequence[str], other_et0: np.ndarray) -> dict[str, Any]:
    nasa_by_date = {d: float(v) for d, v in zip(nasa_dates, nasa_et0, strict=True)}
    pairs = [
        (nasa_by_date[d], float(v))
        for d, v in zip(other_dates, other_et0, strict=True)
        if d in nasa_by_date and np.isfinite(nasa_by_date[d]) and np.isfinite(v)
    ]
    if not pairs:
        raise ValueError("sin fechas comunes finitas NASA POWER/Open-Meteo")
    diffs = np.array([n - o for n, o in pairs], dtype=float)
    return {
        "n_common_finite_days": len(pairs),
        "bias_mm_day_nasa_minus_openmeteo": float(np.mean(diffs)),
        "rmse_mm_day": float(np.sqrt(np.mean(diffs**2))),
        "nasa_mean_mm_day_common": float(np.mean([n for n, _o in pairs])),
        "openmeteo_mean_mm_day_common": float(np.mean([o for _n, o in pairs])),
    }


def run_demo(
    out_path: Path | str = DEFAULT_KUMASI_2020_PATH,
    openmeteo_path: Path | str = DEFAULT_OPENMETEO_PATH,
    *,
    year: int = 2020,
    force_download: bool = False,
) -> str:
    """Descarga (o reutiliza caché) y compara ET0 NASA POWER vs Open-Meteo.

    Sin fichero Open-Meteo compara solo consistencia interna (ET0 finita,
    precipitación anual). La comparación usa **la misma** física
    simplificada de HYDRO-003 en ambos lados; difieren el forcing
    (MERRA-2/SYN1DEG vía NASA POWER vs ERA5 vía Open-Meteo) y el viento
    (2 m aquí, 10 m allí — la función simplificada lo toma tal cual).
    """
    series_tuple, provenance = load_or_download_kumasi_2020(out_path, year=year, force_download=force_download)
    lines: list[str] = [
        "NASA POWER — HYDRO-004 (descarga real, acceso anónimo)",
        f"  fichero: {provenance.get('file')} ({provenance.get('bytes')} bytes, sha256={provenance.get('sha256')})",
        f"  procedencia: retrieved_at={provenance.get('retrieved_at')}, desde_caché={provenance.get('from_cache')}",
        "  endpoint regional RECHAZADO por la API para este bbox (422: exige >=2 grados/eje); descarga por punto cada ~0,5 grados.",
        "  GWETTOP/GWETROOT = indices MERRA-2 de MODELO (no observacion, no target).",
    ]
    primary = series_tuple[0]
    _dates, et0 = penman_monteith_et0_from_nasa_power_series(primary.variables, list(primary.dates))
    for s in series_tuple:
        _d, e = penman_monteith_et0_from_nasa_power_series(s.variables, list(s.dates))
        finite = e[np.isfinite(e)]
        precip = s.variables.get("PRECTOTCORR")
        precip_txt = f"precip anual={float(np.nansum(precip)):.1f} mm ({int(np.sum(np.isfinite(precip)))} dias finitos)" if precip is not None else "sin PRECTOTCORR"
        lines.append(
            f"  punto lat={s.latitude:g} lon={s.longitude:g} elev={s.elevation_m} m: {s.dates[0]}..{s.dates[-1]} ({len(s.dates)} dias); "
            f"ET0 media={float(np.mean(finite)):.3f} mm/d, anual={float(np.sum(finite)):.1f} mm ({finite.size} dias finitos); {precip_txt}"
        )
        lines.append(f"    url={s.url}")
        lines.append(f"    payload_sha256={s.payload_sha256}")
    om_path = Path(openmeteo_path)
    if om_path.exists():
        om_dates, om_et0 = _openmeteo_et0(om_path)
        cmp_ = _compare_et0(primary.dates, et0, om_dates, om_et0)
        om_finite = om_et0[np.isfinite(om_et0)]
        lines += [
            f"Comparación ET0 en el punto NASA lat={primary.latitude:g} lon={primary.longitude:g} vs Open-Meteo/ERA5 ({om_path}):",
            f"  dias comunes finitos: {cmp_['n_common_finite_days']}",
            f"  sesgo medio (NASA - OpenMeteo): {cmp_['bias_mm_day_nasa_minus_openmeteo']:.4f} mm/d",
            f"  RMSE: {cmp_['rmse_mm_day']:.4f} mm/d",
            f"  medias en dias comunes: NASA {cmp_['nasa_mean_mm_day_common']:.4f} mm/d, OpenMeteo {cmp_['openmeteo_mean_mm_day_common']:.4f} mm/d",
            f"  anual OpenMeteo (referencia HYDRO-003): media {float(np.mean(om_finite)):.4f} mm/d, suma {float(np.sum(om_finite)):.1f} mm",
        ]
    else:
        lines.append(f"Sin fichero Open-Meteo en {om_path}: solo consistencia interna (ET0/precip de arriba), sin comparacion externa.")
    return "\n".join(lines)


def main(argv: Sequence[str] | None = None) -> int:
    """CLI: ``python -m mal_data_climate.ml.nasa_power --demo [--force-download]``."""
    parser = argparse.ArgumentParser(description="NASA POWER diario para Kumasi + ET0 FAO-56 (HYDRO-004)")
    parser.add_argument("--demo", action="store_true", help="descarga (o reutiliza caché) y compara ET0 con Open-Meteo")
    parser.add_argument("--force-download", action="store_true", help="ignora la caché en data/processed y vuelve a descargar")
    parser.add_argument("--year", type=int, default=2020, help="año completo a descargar (defecto 2020)")
    parser.add_argument("--out", type=Path, default=DEFAULT_KUMASI_2020_PATH, help="fichero JSON de salida")
    parser.add_argument("--openmeteo", type=Path, default=DEFAULT_OPENMETEO_PATH, help="forcing Open-Meteo HYDRO-003 para comparar")
    args = parser.parse_args(argv)
    if not args.demo:
        parser.print_help()
        return 0
    print(run_demo(out_path=args.out, openmeteo_path=args.openmeteo, year=int(args.year), force_download=bool(args.force_download)))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
