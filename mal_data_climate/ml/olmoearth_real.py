"""EMB-001 — Lector real acotado de embeddings OlmoEarth + evaluación espacial.

Extiende el spike DATA-010 (`olmoearth_spike.py`, NO-GO sintético) con la
lectura real del store público de Ai2 y la puerta de adopción con split
ESPACIAL por bloques. La maquinaria del spike se importa, no se duplica:
des-cuantización ``q -> (|q|/127.5)²·sign(q)`` con máscara ``-128``,
validación de tile todo-nodata, AOI Kumasi y el ridge cerrado. Este módulo
añade solo lo nuevo:

1. **Lector real acotado** (`fetch_real_window`): abre el grupo Zarr v3 por
   zona UTM del store público/anónimo de Source Cooperative y lee por
   rangos (slice de zarr) SOLO la ventana del AOI (Kumasi 2024,
   ``(-1.85, 6.50, -1.40, 6.85)``), contando los bytes devueltos por el
   slice (contador en el fetch: ``nbytes`` de la ventana, descomprimidos).
   URL investigada en la documentación oficial de Ai2
   (docs.olmoearth.allenai.org/exporting-embeddings y la página del dataset
   en source.coop/olmoearth/olmoearth-v1-3-embeddings):

       s3://olmoearth/olmoearth-v1-3-embeddings/embeddings.zarr
       endpoint https://data.source.coop, skip_signature=True (sin cuenta)

   Layout: grupo ``utmNN`` con array ``embeddings`` (time, band, y, x) int8,
   coords ``time``/``y``/``x`` y attrs ``spatial:transform`` + ``proj:code``.
   La conversión lat/lon -> UTM es matemática pura (series de Snyder): el
   módulo no necesita pyproj ni rasterio para localizar la ventana; solo
   ``zarr>=3`` + ``obstore`` (extra ``olmoearth``). Sin backend, sin URL o
   sin red, la lectura real declara el motivo literal y el demo cae a
   sintético ETIQUETADO (tests nunca tocan la red: el fetch es inyectable).

2. **Stats-pooling** (Corley 2026: min/max/mean/std supera a la media sola
   en split espacial): `stats_pool`/`stats_table` -> tabla por celda de
   ~5 km con 4 estadísticas por dim, NaN no inventados en celdas sin píxel.

3. **Evaluación con split espacial por bloques** (nunca aleatorio para la
   puerta): baseline topográfico (features del spike + pendiente/TWI de
   `terrain_derived` RES-001 pooleadas, con fallback a las simples si scipy
   no está) vs baseline+embedding stats-pooling; métricas ΔAUC espacial y
   ΔBrier-skill sobre predicciones out-of-fold (ridge estandarizado,
   recortado a [0,1]). El split aleatorio se calcula SOLO para reportar el
   gap random-vs-espacial (cuánto infla la fuga espacial). Puerta en código
   (`decide_verdict_real`): adopción solo si ΔAUC espacial >= 0.03 Y la
   fuente es real — extensión literal de `decide_verdict` de DATA-010.

Tarea etiquetada (mismo criterio que DATA-010): fracción de agua permanente
sintética dicotomizada (>= 0.5) del store sintético del spike. En disco hay
una ventana GSW (`data/processed/gsw_pc_occurrence_window.npy`, 1400x1800
uint8) pero sin generador ni metadatos de extent/alineación en el repo y
DATA-011 sigue `pending`: no es una etiqueta alineada utilizable sin un
paso de reproyección fuera de este alcance; se documenta y no se inventa.

Herzog 2025: los embeddings anualizados no sirven para dinámica mensual.
Este piloto los evalúa solo como covariable ESTÁTICA de contexto por celda.

    python -m mal_data_climate.ml.olmoearth_real --demo          # intento real acotado (timeout) -> fallback sintético
    python -m mal_data_climate.ml.olmoearth_real --demo --no-real  # solo sintético etiquetado (offline)
"""

from __future__ import annotations

import argparse
import importlib.util
import math
import threading
import time
import warnings
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any, TypeVar, cast

import numpy as np
from numpy.typing import NDArray

from mal_data_climate.ml.olmoearth_spike import (
    AOIBBox,
    TileNotCoveredError,
    _fit_ridge,
    baseline_features,
    dequantize,
    make_synthetic_store,
    nodata_fraction,
    validate_tile,
)

# AOI Kumasi 2024 (mismo bbox acotado de DATA-010, ~1900 km2, zona UTM 30N).
AOI_KUMASI: tuple[float, float, float, float] = (-1.85, 6.50, -1.40, 6.85)
YEAR_DEFAULT: int = 2024
BANDS_DEFAULT: int = 64  # primeras 64 dims: embedding completo, mitad de bytes
CELL_PX: int = 500  # 500 px de 10 m = celda de ~5 km (como DATA-010)

# Store público/anónimo en Source Cooperative (ver docstring del módulo).
STORE_URL: str = "s3://olmoearth/olmoearth-v1-3-embeddings/embeddings.zarr"
STORE_ENDPOINT: str = "https://data.source.coop"

# Puerta de adopción EMB-001 (literal del brief): ΔAUC espacial mínimo.
GATE_DELTA_AUC: float = 0.03


# --------------------------------------------------------------------------
# UTM puro (Snyder): zona y conversión directa sin pyproj/rasterio
# --------------------------------------------------------------------------

_UTM_A: float = 6378137.0  # semieje mayor WGS84 (m)
_UTM_F: float = 1.0 / 298.257223563  # achatamiento WGS84
_UTM_K0: float = 0.9996


def utm_zone_for_lon(lon: float) -> int:
    """Zona UTM (1..60) de una longitud: ``int((lon+180)//6)+1`` (docs Ai2)."""
    if not (-180.0 <= lon <= 180.0):
        raise ValueError(f"lon fuera de [-180, 180]: {lon!r}")
    return min(60, max(1, int((lon + 180.0) // 6) + 1))


def utm_forward(lon_deg: float, lat_deg: float, zone: int) -> tuple[float, float]:
    """(easting, northing) UTM directos por series de Snyder (error < 1 m en zona).

    Norte en el hemisferio sur: +10_000_000 m (convención UTM de Ai2, que
    proyecta todo con la proyección norte). Sin dependencias: el módulo solo
    necesita localizar la ventana del slice.
    """
    if not (1 <= zone <= 60):
        raise ValueError(f"zona UTM fuera de 1..60: {zone!r}")
    e2 = _UTM_F * (2.0 - _UTM_F)
    ep2 = e2 / (1.0 - e2)
    phi = math.radians(lat_deg)
    lam0 = math.radians(zone * 6 - 183)
    lam = math.radians(lon_deg) - lam0
    sin_phi, cos_phi = math.sin(phi), math.cos(phi)
    tan_phi = math.tan(phi)
    n_rad = _UTM_A / math.sqrt(1.0 - e2 * sin_phi**2)
    t = tan_phi**2
    c = ep2 * cos_phi**2
    # Arco meridiano desde el ecuador.
    m_arc = _UTM_A * (
        (1 - e2 / 4 - 3 * e2**2 / 64 - 5 * e2**3 / 256) * phi
        - (3 * e2 / 8 + 3 * e2**2 / 32 + 45 * e2**3 / 1024) * math.sin(2 * phi)
        + (15 * e2**2 / 256 + 45 * e2**3 / 1024) * math.sin(4 * phi)
        - (35 * e2**3 / 3072) * math.sin(6 * phi)
    )
    x = _UTM_K0 * n_rad * (lam + (1 - t + c) * lam**3 / 6 + (5 - 3 * t + 10 * c - 4 * c**2 - 9 * ep2) * lam**5 / 120) + 500_000.0
    y = _UTM_K0 * (
        m_arc
        + n_rad
        * tan_phi
        * (lam**2 / 2 + (5 - t + 9 * c + 4 * c**2) * lam**4 / 24 + (61 - 58 * t + t * t + 600 * c - 330 * ep2) * lam**6 / 720)
    )
    if lat_deg < 0:
        y += 10_000_000.0
    return x, y


@dataclass(frozen=True)
class Window:
    """Ventana (filas/columnas) del array Zarr de la zona para un AOI."""

    row0: int
    row1: int
    col0: int
    col1: int
    zone: int


def window_for_bbox(bbox: AOIBBox, zone: int, transform: tuple[float, ...], shape_hw: tuple[int, int]) -> Window:
    """Recorta el bbox WGS84 a filas/columnas del grid de la zona (con clip).

    `transform` es el affine del store ``spatial:transform`` = (a, b, c, d, e, f)
    (a>0, e<0 en estas rejillas); se transforma las 4 esquinas porque un bbox
    lat/lon no es un rectángulo perfecto en UTM (mismo criterio que el script
    oficial de Ai2). Zona única: la del borde oeste, como el export oficial.
    """
    if len(transform) != 6:
        raise ValueError(f"spatial:transform debe tener 6 elementos: {transform!r}")
    a, c, e, f = float(transform[0]), float(transform[2]), float(transform[4]), float(transform[5])
    if a == 0 or e == 0:
        raise ValueError(f"transform degenerada (a/e cero): {transform!r}")
    corners = [
        utm_forward(lon, lat, zone)
        for lon, lat in (
            (bbox.min_lon, bbox.min_lat),
            (bbox.max_lon, bbox.min_lat),
            (bbox.min_lon, bbox.max_lat),
            (bbox.max_lon, bbox.max_lat),
        )
    ]
    xs = [p[0] for p in corners]
    ys = [p[1] for p in corners]
    h, w = shape_hw
    col0 = max(0, min(w, int((min(xs) - c) / a)))
    col1 = max(0, min(w, int((max(xs) - c) / a) + 1))
    row0 = max(0, min(h, int((max(ys) - f) / e)))
    row1 = max(0, min(h, int((min(ys) - f) / e) + 1))
    if row1 <= row0 or col1 <= col0:
        raise ValueError(f"bbox {bbox} no intersecta el grid de la zona {zone} (shape={shape_hw}): ventana vacía tras clip")
    return Window(row0=row0, row1=row1, col0=col0, col1=col1, zone=zone)


# --------------------------------------------------------------------------
# Stats-pooling (Corley 2026): min/max/mean/std por celda, des-cuantizado
# --------------------------------------------------------------------------


@dataclass
class StatsPooled:
    """Tabla pooled por celda con las 4 estadísticas (sobre el spike + min/max)."""

    minimum: NDArray[np.float32]  # (n_cells, D)
    maximum: NDArray[np.float32]  # (n_cells, D)
    mean: NDArray[np.float32]  # (n_cells, D)
    std: NDArray[np.float32]  # (n_cells, D)
    valid_fraction: NDArray[np.float64]  # (n_cells,) fracción de píxeles no-nodata (dim 0)
    grid_shape: tuple[int, int]  # (celdas_fila, celdas_col)
    cell_px: int


def stats_pool(data_q: NDArray[np.int8], cell_px: int = CELL_PX) -> StatsPooled:
    """Des-cuantiza y aplica min/max/mean/std por celda, fila de celdas a fila.

    Reutiliza `validate_tile`/`dequantize` del spike (tile todo -128 ->
    `TileNotCoveredError`; celdas todo-nodata -> NaN, no inventadas). La
    des-cuantización va por bloques de filas de celdas para no materializar
    el tile entero en float32 (la ventana AOI a 64 bandas son > 1 GB en int8).
    Recorta el borde sobrante que no llega a celda completa, como el spike.
    """
    validate_tile(data_q)
    if cell_px <= 0:
        raise ValueError("cell_px debe ser > 0")
    h, w, d = data_q.shape
    hc, wc = h // cell_px, w // cell_px
    if hc == 0 or wc == 0:
        raise ValueError(f"tile {(h, w)} menor que una celda de {cell_px}px")
    mins: list[NDArray[np.float32]] = []
    maxs: list[NDArray[np.float32]] = []
    means: list[NDArray[np.float32]] = []
    stds: list[NDArray[np.float32]] = []
    valids: list[NDArray[np.float64]] = []
    for i in range(hc):
        block_q = data_q[i * cell_px : (i + 1) * cell_px, : wc * cell_px, :]
        deq = dequantize(block_q).reshape(cell_px, wc, cell_px, d)
        with warnings.catch_warnings():
            warnings.simplefilter("ignore", category=RuntimeWarning)  # celdas todo-NaN -> NaN sin ruido
            mins.append(np.nanmin(deq, axis=(0, 2)).astype(np.float32))
            maxs.append(np.nanmax(deq, axis=(0, 2)).astype(np.float32))
            means.append(np.nanmean(deq, axis=(0, 2)).astype(np.float32))
            stds.append(np.nanstd(deq, axis=(0, 2)).astype(np.float32))
        valids.append((~np.isnan(deq[:, :, :, 0])).mean(axis=(0, 2)).astype(np.float64))
    return StatsPooled(
        minimum=np.concatenate(mins, axis=0),
        maximum=np.concatenate(maxs, axis=0),
        mean=np.concatenate(means, axis=0),
        std=np.concatenate(stds, axis=0),
        valid_fraction=np.concatenate(valids, axis=0),
        grid_shape=(hc, wc),
        cell_px=cell_px,
    )


def stats_table(pooled: StatsPooled) -> NDArray[np.float64]:
    """Tabla lista para el modelo: [min, max, media, std] (4·D) por celda."""
    return np.hstack([pooled.minimum, pooled.maximum, pooled.mean, pooled.std]).astype(np.float64)


# --------------------------------------------------------------------------
# Lectura real acotada (inyectable) con contador de bytes en el fetch
# --------------------------------------------------------------------------

# Fetch: (bbox, año, bandas) -> (tile int8 (H,W,D), bytes leídos del slice).
FetchFn = Callable[[AOIBBox, int, int], tuple[NDArray[np.int8], int]]


@dataclass
class BoundedRead:
    """Tile leído con coste contado en el fetch (bytes del slice devuelto)."""

    data_q: NDArray[np.int8]  # (H, W, D) int8, -128 = nodata
    bytes_read: int  # nbytes (descomprimidos) de la ventana devuelta por el backend
    latency_s: float
    source: str  # "real" cuando viene de un fetch; la etiqueta la fija el llamante en sintético
    window: Window | None = None


def _missing_backends() -> list[str]:
    """Backends ausentes para la lectura real (seam de test sin red)."""
    return [m for m in ("zarr", "obstore") if importlib.util.find_spec(m) is None]


def fetch_real_window(bbox: AOIBBox, year: int, bands: int = BANDS_DEFAULT, url: str | None = None) -> tuple[NDArray[np.int8], int]:
    """Lectura real por rangos: slice Zarr de SOLO la ventana del AOI.

    Abre el grupo ``utmNN`` de `url` (por defecto `STORE_URL`, la del dataset
    público investigada), localiza el índice temporal del año, calcula la
    ventana con `window_for_bbox` y descarga únicamente ese slice
    ``embeddings[t, 0:bands, r0:r1, c0:c1]`` (acceso público anónimo:
    ``skip_signature=True`` contra data.source.coop). Devuelve el tile en
    (H, W, D) int8 y los bytes del slice (``nbytes`` descomprimidos; el
    tráfico comprimido no es observable desde la API de zarr y no se inventa).
    Sin URL, sin backend o sin red: `RuntimeError` con el motivo literal.
    """
    resolved_url = STORE_URL if url is None else url
    if not resolved_url:
        raise RuntimeError("lectura real imposible: sin URL de store configurada (pasa url= o usa STORE_URL)")
    missing = _missing_backends()
    if missing:
        raise RuntimeError(
            f"lectura real imposible: backend Zarr ausente {missing} "
            "(instala el extra: pip install -e '.[olmoearth]' o uv sync --extra olmoearth)"
        )
    if bands <= 0:
        raise ValueError(f"bands debe ser > 0: {bands!r}")
    zarr = importlib.import_module("zarr")
    obstore_store = importlib.import_module("obstore.store")
    zone_number = utm_zone_for_lon(bbox.min_lon)
    try:
        zarr.config.set({"array.sharding_coalesce_max_gap_bytes": 0})  # solo shards de la ventana (guía Ai2)
    except Exception:  # config no disponible en esta versión: el slice sigue acotado
        pass
    try:
        s3 = obstore_store.S3Store.from_url(resolved_url, endpoint=STORE_ENDPOINT, skip_signature=True)
        root = zarr.open_group(zarr.storage.ObjectStore(s3, read_only=True), mode="r")
        zone_grp: Any = root[f"utm{zone_number:02d}"]
        times = [int(v) for v in zone_grp["time"][:]]
        if year not in times:
            raise RuntimeError(f"lectura real imposible: año {year} ausente en el store (años disponibles: {times})")
        t_idx = times.index(year)
        emb: Any = zone_grp["embeddings"]
        _, _, height, width = (int(s) for s in emb.shape)
        transform = tuple(float(v) for v in zone_grp.attrs["spatial:transform"])
        window = window_for_bbox(bbox, zone_number, transform, (height, width))
        q = np.asarray(emb[t_idx, 0:bands, window.row0 : window.row1, window.col0 : window.col1])
    except RuntimeError:
        raise
    except Exception as exc:  # red, credenciales, layout inesperado: motivo literal, sin fingir tile
        raise RuntimeError(f"lectura real falló ({type(exc).__name__}): {exc}") from exc
    if q.ndim != 3:
        raise RuntimeError(f"lectura real imposible: slice inesperado shape={q.shape}, se esperaba (bands, h, w)")
    data_q = np.ascontiguousarray(q.transpose(1, 2, 0)).astype(np.int8, copy=False)
    return data_q, int(data_q.nbytes)


def read_bounded(fetch: FetchFn, bbox: AOIBBox, year: int, bands: int = BANDS_DEFAULT) -> BoundedRead:
    """Ejecuta el fetch contando latencia y verifica cobertura (no todo -128)."""
    t0 = time.perf_counter()
    data_q, bytes_read = fetch(bbox, year, bands)
    latency = time.perf_counter() - t0
    validate_tile(data_q)  # TileNotCoveredError si el tile es todo nodata (sin cobertura)
    return BoundedRead(data_q=data_q, bytes_read=int(bytes_read), latency_s=latency, source="real")


# --------------------------------------------------------------------------
# Baseline topográfico (spike + derivadas RES-001 si scipy está)
# --------------------------------------------------------------------------


def _pool_mean(field: NDArray[np.float64], cell_px: int) -> NDArray[np.float64]:
    """Media por celda ignorando NaN (bordes de Horn/TWI), como el pooling del spike."""
    h, w = field.shape
    hc, wc = h // cell_px, w // cell_px
    blocks = field[: hc * cell_px, : wc * cell_px].reshape(hc, cell_px, wc, cell_px)
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", category=RuntimeWarning)
        return np.nanmean(blocks, axis=(1, 3)).reshape(-1)


def baseline_features_real(dem: NDArray[np.float64], cell_px: int, cellsize_m: float = 10.0) -> NDArray[np.float64]:
    """Features topográficas por celda: spike (elev media/std, pendiente, rugosidad)
    + pendiente de Horn y TWI de `terrain_derived` (RES-001) pooleadas a celda.

    `terrain_derived` importa scipy en top-level: si no está, se devuelve solo
    el baseline simple del spike (equivalente autocontenido del brief), sin
    romper el módulo. En el entorno con el extra `ml` ambas rutas coinciden
    en las 4 primeras columnas.
    """
    base = baseline_features(dem, cell_px).astype(np.float64)
    try:
        import importlib

        terrain = importlib.import_module("mal_data_climate.features.terrain_derived")
    except ImportError:
        return base
    derived = terrain.derive_terrain(np.asarray(dem, dtype=np.float64), float(cellsize_m))
    slope_mean = _pool_mean(np.asarray(derived.slope_tan, dtype=np.float64), cell_px)
    twi_mean = _pool_mean(np.asarray(derived.topographic_wetness_index, dtype=np.float64), cell_px)
    return np.column_stack([base, slope_mean, twi_mean])


# --------------------------------------------------------------------------
# Métricas y split espacial por bloques (la puerta nunca usa split aleatorio)
# --------------------------------------------------------------------------


def auc_score(y: NDArray[np.int64], p: NDArray[np.float64]) -> float:
    """AUC por Mann-Whitney con rangos medios en empates (sin sklearn)."""
    y = np.asarray(y)
    p = np.asarray(p, dtype=np.float64)
    n_pos = int((y == 1).sum())
    n_neg = int((y == 0).sum())
    if n_pos == 0 or n_neg == 0:
        return float("nan")
    _, inverse, counts = np.unique(p, return_inverse=True, return_counts=True)
    starts = np.concatenate([[0], np.cumsum(counts)[:-1]]).astype(np.float64)
    avg_ranks = starts + (counts.astype(np.float64) + 1.0) / 2.0  # rangos 1-based medios por grupo
    ranks = avg_ranks[inverse]
    return float((ranks[y == 1].sum() - n_pos * (n_pos + 1) / 2.0) / (n_pos * n_neg))


@dataclass(frozen=True)
class SplitScores:
    """Métricas out-of-fold de un candidato bajo un esquema de split."""

    auc: float
    brier: float
    brier_skill: float  # 1 - Brier/Brier_ref(prevalencia); >0 bate a la climatología


def _scores_from_oof(y: NDArray[np.int64], p: NDArray[np.float64]) -> SplitScores:
    prevalence = float(y.mean()) if y.size else 0.0
    brier = float(np.mean((p - y.astype(np.float64)) ** 2)) if y.size else float("nan")
    brier_ref = float(np.mean((y.astype(np.float64) - prevalence) ** 2)) if y.size else 0.0
    skill = 1.0 - brier / brier_ref if brier_ref > 0 else float("nan")
    return SplitScores(auc=auc_score(y, p), brier=brier, brier_skill=skill)


def _fit_predict_ridge(x_tr: NDArray[np.float64], y_tr: NDArray[np.float64], x_te: NDArray[np.float64], alpha: float = 1.0) -> NDArray[np.float64]:
    """Ridge del spike sobre features estandarizadas (train); predicción recortada a [0,1]."""
    mu = x_tr.mean(axis=0)
    sd = x_tr.std(axis=0)
    sd = np.where(sd > 0, sd, 1.0)
    coef, intercept = _fit_ridge((x_tr - mu) / sd, y_tr, alpha)
    pred = ((x_te - mu) / sd) @ coef + intercept
    return cast("NDArray[np.float64]", np.clip(pred, 0.0, 1.0))


def block_ids(coords: NDArray[np.int64], block: int = 2) -> NDArray[np.int64]:
    """Id determinista de bloque espacial por celda: (fila//block, col//block)."""
    if block <= 0:
        raise ValueError("block debe ser > 0")
    pair_row = (coords[:, 0] // block).astype(np.int64)
    pair_col = (coords[:, 1] // block).astype(np.int64)
    _, ids = np.unique(np.column_stack([pair_row, pair_col]), axis=0, return_inverse=True)
    return ids.astype(np.int64).reshape(-1)


def spatial_folds(coords: NDArray[np.int64], n_folds: int = 5, block: int = 2, seed: int = 0) -> list[NDArray[np.int64]]:
    """Folds por BLOQUES espaciales completos: ningún bloque parte entre folds.

    Los bloques únicos se barajan con semilla fija y se asignan round-robin a
    folds; cada fold de test es una unión de bloques enteros (sin fuga por
    autocorrelación entre celdas vecinas). Es el ÚNICO split de la puerta.
    """
    bids = block_ids(coords, block=block)
    unique_blocks = np.unique(bids)
    rng = np.random.default_rng(seed)
    shuffled = rng.permutation(unique_blocks)
    fold_of_block = {int(b): int(i % n_folds) for i, b in enumerate(shuffled)}
    fold_id = np.array([fold_of_block[int(b)] for b in bids], dtype=np.int64)
    return [np.flatnonzero(fold_id == k) for k in range(n_folds) if np.any(fold_id == k)]


def random_folds(n: int, n_folds: int = 5, seed: int = 0) -> list[NDArray[np.int64]]:
    """Folds aleatorios por celda: SOLO diagnóstico del gap (fuga espacial)."""
    rng = np.random.default_rng(seed)
    idx = rng.permutation(n)
    return [f.astype(np.int64) for f in np.array_split(idx, n_folds) if len(f) > 0]


def _oof_predictions(x: NDArray[np.float64], y: NDArray[np.int64], folds: list[NDArray[np.int64]]) -> NDArray[np.float64]:
    """Predicciones out-of-fold (ridge) para cada celda en su fold de test."""
    p = np.full(len(y), np.nan, dtype=np.float64)
    all_idx = np.arange(len(y))
    for te in folds:
        tr = np.setdiff1d(all_idx, te, assume_unique=False)
        if len(tr) == 0 or len(te) == 0:
            continue
        p[te] = _fit_predict_ridge(x[tr], y[tr].astype(np.float64), x[te])
    return p


@dataclass
class EvalReport:
    """Comparación baseline vs baseline+embedding bajo split espacial y aleatorio."""

    spatial_base: SplitScores
    spatial_combined: SplitScores
    random_base: SplitScores
    random_combined: SplitScores
    delta_auc_spatial: float  # AUC(combinado) - AUC(baseline) con split espacial: la puerta
    delta_auc_random: float  # idem con split aleatorio (diagnóstico)
    gap_random_minus_spatial: float  # delta_auc_random - delta_auc_spatial (inflación por fuga)
    delta_brier_skill_spatial: float
    n_cells: int


def evaluate_models(
    x_base: NDArray[np.float64],
    x_emb: NDArray[np.float64],
    y_bin: NDArray[np.int64],
    coords: NDArray[np.int64],
    n_folds: int = 5,
    block: int = 2,
    seed: int = 0,
) -> EvalReport:
    """Evalúa baseline vs baseline+embedding; la puerta usa el split ESPACIAL.

    Descarta filas con NaN en y o en cualquier feature (celdas sin cobertura:
    no se imputa). El split aleatorio se computa solo para el gap reportado.
    """
    ok = ~np.isnan(y_bin.astype(np.float64)) & ~np.isnan(x_base).any(axis=1) & ~np.isnan(x_emb).any(axis=1)
    xb, xe, y, co = x_base[ok], x_emb[ok], y_bin[ok], coords[ok]
    if len(y) < n_folds * 2:
        raise ValueError(f"celdas válidas insuficientes para {n_folds} folds: {len(y)}")
    x_comb = np.hstack([xb, xe])
    sp_folds = spatial_folds(co, n_folds=n_folds, block=block, seed=seed)
    rd_folds = random_folds(len(y), n_folds=n_folds, seed=seed)
    sp_base = _scores_from_oof(y, _oof_predictions(xb, y, sp_folds))
    sp_comb = _scores_from_oof(y, _oof_predictions(x_comb, y, sp_folds))
    rd_base = _scores_from_oof(y, _oof_predictions(xb, y, rd_folds))
    rd_comb = _scores_from_oof(y, _oof_predictions(x_comb, y, rd_folds))
    d_sp = sp_comb.auc - sp_base.auc
    d_rd = rd_comb.auc - rd_base.auc
    return EvalReport(
        spatial_base=sp_base,
        spatial_combined=sp_comb,
        random_base=rd_base,
        random_combined=rd_comb,
        delta_auc_spatial=float(d_sp),
        delta_auc_random=float(d_rd),
        gap_random_minus_spatial=float(d_rd - d_sp),
        delta_brier_skill_spatial=float(sp_comb.brier_skill - sp_base.brier_skill),
        n_cells=int(len(y)),
    )


@dataclass
class RealVerdict:
    """Veredicto EMB-001 extendido a fuente real (espejo de SpikeVerdict)."""

    go: bool
    delta_auc_spatial: float
    source: str
    reasons: list[str] = field(default_factory=list)


def decide_verdict_real(delta_auc_spatial: float, source: str, threshold: float = GATE_DELTA_AUC) -> RealVerdict:
    """GO solo si ΔAUC ESPACIAL >= umbral (0.03) Y la fuente es real.

    Extiende `decide_verdict` de DATA-010: con datos sintéticos no hay GO
    (la evidencia no autoriza adopción) aunque el Δ sea grande; con Δ NaN o
    bajo umbral tampoco (fuga espacial o señal insuficiente).
    """
    reasons: list[str] = []
    if source != "real":
        reasons.append(f"fuente={source!r}: evidencia sintética no autoriza adopción (solo pipeline/gate)")
    if math.isnan(delta_auc_spatial):
        reasons.append("ΔAUC espacial NaN (sin ambas clases en OOF): no medible")
        beats = False
    elif delta_auc_spatial >= threshold:
        reasons.append(f"ΔAUC espacial={delta_auc_spatial:.3f} >= umbral {threshold}")
        beats = True
    else:
        reasons.append(f"ΔAUC espacial={delta_auc_spatial:.3f} < umbral {threshold}: ganancia espacial insuficiente")
        beats = False
    go = beats and source == "real"
    reasons.insert(0, "GO" if go else "NO-GO")
    return RealVerdict(go=go, delta_auc_spatial=float(delta_auc_spatial), source=source, reasons=reasons)


def run_evaluation(seed: int = 0) -> tuple[EvalReport, RealVerdict]:
    """Evaluación completa sobre el store sintético del spike (tarea DATA-010).

    Etiqueta: fracción de agua permanente sintética >= 0.5 por celda de 60 px
    sobre el store 600x600x16 (celdas 10x10). Baseline topográfico real
    (RES-001) vs baseline+embedding stats-pooling, split espacial por bloques.
    """
    store = make_synthetic_store(height=600, width=600, n_dims=16, cell_px=60, seed=seed)
    pooled = stats_pool(store.data_q, cell_px=store.cell_px)
    x_emb = stats_table(pooled)
    x_base = baseline_features_real(store.dem, store.cell_px)
    y_bin = (store.water_fraction_cell >= 0.5).astype(np.int64)
    hc, wc = pooled.grid_shape
    coords = np.array([(i // wc, i % wc) for i in range(hc * wc)], dtype=np.int64)
    report = evaluate_models(x_base, x_emb, y_bin, coords)
    verdict = decide_verdict_real(report.delta_auc_spatial, source="synthetic")
    return report, verdict


# --------------------------------------------------------------------------
# main --demo: intento real acotado con timeout; fallback sintético etiquetado
# --------------------------------------------------------------------------


_T = TypeVar("_T")


def _call_with_timeout(fn: Callable[[], _T], timeout_s: float) -> _T:
    """Ejecuta `fn` en un hilo daemon con plazo; TimeoutError literal si expira.

    El hilo daemon no bloquea la salida del proceso si la lectura queda
    colgada en red (zarr/obstore no exponen un cancel cooperativo portable).
    """
    box: dict[str, Any] = {}

    def target() -> None:
        try:
            box["value"] = fn()
        except BaseException as exc:  # se re-lanza en el hilo principal con su tipo
            box["error"] = exc

    thread = threading.Thread(target=target, daemon=True)
    thread.start()
    thread.join(timeout_s)
    if thread.is_alive():
        raise TimeoutError(f"sin respuesta en {timeout_s:.0f}s (lectura real abortada por plazo del demo)")
    if "error" in box:
        raise box["error"]
    return cast(_T, box.get("value"))


def _demo_real(args: argparse.Namespace, fetch: FetchFn | None) -> BoundedRead:
    bbox = AOIBBox(*AOI_KUMASI)
    fetch_fn: FetchFn = fetch if fetch is not None else (lambda b, y, bands: fetch_real_window(b, y, bands=bands))
    return _call_with_timeout(lambda: read_bounded(fetch_fn, bbox, int(args.year), int(args.bands)), float(args.timeout))


def _demo(args: argparse.Namespace, fetch: FetchFn | None = None) -> int:
    bbox = AOIBBox(*AOI_KUMASI)
    zone = utm_zone_for_lon(bbox.min_lon)
    print(f"AOI Kumasi bbox={AOI_KUMASI} area={bbox.area_km2():.0f} km2 year={args.year} zona UTM={zone}")
    print(f"store={STORE_URL} endpoint={STORE_ENDPOINT} bandas={args.bands}")
    if not args.no_real:
        try:
            read = _demo_real(args, fetch)
            frac_nodata = nodata_fraction(read.data_q)
            print(
                f"LECTURA REAL ok: bytes_leidos={read.bytes_read} latency={read.latency_s:.2f}s "
                f"shape={read.data_q.shape} nodata_fraction={frac_nodata:.3f} source={read.source}"
            )
            try:
                pooled = stats_pool(read.data_q, cell_px=CELL_PX)
                print(
                    f"stats-pooling ok: cells={pooled.minimum.shape} grid={pooled.grid_shape} "
                    f"valid_fraction_media={float(np.nanmean(pooled.valid_fraction)):.2f}"
                )
            except ValueError as exc:
                print(f"stats-pooling no ejecutado: {exc}")
            print("verdict=NO-GO | lectura real ok pero sin etiqueta alineada en UTM30 en este demo (Δ no medido, no inventado)")
            return 0
        except TileNotCoveredError as exc:
            print(f"LECTURA REAL NO disponible: TileNotCoveredError: {exc}")
        except Exception as exc:  # motivo literal (red/deps/plazo), sin fingir lectura
            print(f"LECTURA REAL NO disponible: {type(exc).__name__}: {exc}")
        try:
            from mal_data_climate.ml.olmoearth_spike import probe_connectivity

            ok, detail = probe_connectivity(STORE_ENDPOINT, timeout_s=min(10.0, float(args.timeout)))
            print(f"probe conectividad endpoint: ok={ok} detalle={detail}")
        except Exception as exc:
            print(f"probe conectividad endpoint: no ejecutado ({type(exc).__name__}: {exc})")
    print("fallback: store SINTÉTICO etiquetado (no es lectura real de Source Cooperative)")
    report, verdict = run_evaluation()
    print(
        f"sintetico celdas={report.n_cells} "
        f"espacial AUC base={report.spatial_base.auc:.3f} combinado={report.spatial_combined.auc:.3f} "
        f"ΔAUC espacial={report.delta_auc_spatial:.3f} "
        f"BrierSkill base={report.spatial_base.brier_skill:.3f} combinado={report.spatial_combined.brier_skill:.3f} "
        f"(Δ={report.delta_brier_skill_spatial:.3f})"
    )
    print(
        f"sintetico aleatorio AUC base={report.random_base.auc:.3f} combinado={report.random_combined.auc:.3f} "
        f"ΔAUC aleatorio={report.delta_auc_random:.3f} gap random-espacial={report.gap_random_minus_spatial:.3f}"
    )
    print("verdict=" + " | ".join(verdict.reasons))
    return 0


def main(argv: list[str] | None = None, fetch: FetchFn | None = None) -> int:
    """CLI EMB-001: --demo intenta lectura real acotada; --no-real salta a sintético."""
    parser = argparse.ArgumentParser(description="EMB-001 OlmoEarth real acotado + split espacial (solo --demo)")
    parser.add_argument("--demo", action="store_true", help="intenta lectura real acotada con timeout; si no, sintético etiquetado")
    parser.add_argument("--no-real", action="store_true", help="no intentar la lectura real (offline, tests)")
    parser.add_argument("--timeout", type=float, default=30.0, help="segundos máximos para la lectura real del demo")
    parser.add_argument("--year", type=int, default=YEAR_DEFAULT)
    parser.add_argument("--bands", type=int, default=BANDS_DEFAULT, help="primeras N dims del embedding (64 = mitad de bytes)")
    args = parser.parse_args(argv)
    if not args.demo:
        parser.print_help()
        return 2
    return _demo(args, fetch=fetch)


if __name__ == "__main__":
    raise SystemExit(main())
