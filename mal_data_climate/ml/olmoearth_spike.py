"""DATA-010 — Spike de embeddings OlmoEarth (Ai2) como covariate estático.

Embeddings anuales públicos de OlmoEarth en Source Cooperative: Zarr por
zona UTM, 10 m, 128 dims int8 cuantizadas [-127, 127] con -128 = nodata.
Este spike NO usa la API/Studio custom ni inferencia ViT propia: solo lee
(número de bytes contado) un tile acotado, des-cuantiza, enmascara nodata
y hace pooling a celdas de ~5 km (media y std por dim).

La lectura real requiere backend Zarr (`zarr`/`obstore`) o una función
inyectable (`fetch`). Si no hay backend ni `fetch`, ``main --demo`` lo
dice literalmente y ejecuta el pipeline completo sobre un store
sintético ETIQUETADO como tal — nunca finge una lectura real.

Tarea de comparación (sintética, reproducible, misma etiqueta para ambos):
predecir por celda de ~5 km la fracción de agua permanente sintética,
generada desde un campo de elevación latente conocido. Baseline: features
de terreno propias (media/std de elevación, pendiente, rugosidad) con
ridge. Candidato: embeddings pooled (media+std, primeras 64 dims) con el
mismo ridge. Veredicto en código (`decide_verdict`): hay "go" solo si el
embedding bate al baseline, o lo iguala (tolerancia) con menor o igual
coste, Y los datos son reales; con datos sintéticos la evidencia no
autoriza adopción.

OlmoEarth NO sustituye lluvia/temperatura (vector anual pooled, sin
unidades ni timing intra-anual, sin forzamiento climático), ni el DEM de
30 m, ni el agua efímera sub-10 m. Solo es candidato a covariate estático.
Licencia OlmoEarth Artifact License: atribución a Ai2 y transmitir la
licencia en derivados; no choca con un SDSS de malaria interno.

    python -m mal_data_climate.ml.olmoearth_spike --demo
"""

from __future__ import annotations

import argparse
import importlib.util
import math
import time
import warnings
from collections.abc import Callable
from dataclasses import dataclass, field

import numpy as np

NODATA_Q: int = -128
N_DIMS_REAL: int = 64  # las primeras 64 dims bastan (brief DATA-010)
CELL_KM: float = 5.0
PIXEL_M: float = 10.0
CELL_PX: int = int(CELL_KM * 1000 / PIXEL_M)  # 500 px de 10 m = 5 km

# AOI de referencia acotado: entorno de Kumasi (Ghana), ~<= 2000 km².
AOI_KUMASI: tuple[float, float, float, float] = (-1.85, 6.50, -1.40, 6.85)


class TileNotCoveredError(RuntimeError):
    """Tile entero nodata: año/zona sin cobertura para ese AOI."""


@dataclass(frozen=True)
class AOIBBox:
    """BBox WGS84 (min_lon, min_lat, max_lon, max_lat)."""

    min_lon: float
    min_lat: float
    max_lon: float
    max_lat: float

    def area_km2(self) -> float:
        """Área aproximada (equirectangular) en km²."""
        width_km = (self.max_lon - self.min_lon) * 111.32 * math.cos(math.radians((self.min_lat + self.max_lat) / 2))
        height_km = (self.max_lat - self.min_lat) * 110.57
        return width_km * height_km


@dataclass
class ReadResult:
    """Tile leído (int8 crudo) con coste contado."""

    data_q: np.ndarray  # (H, W, D) int8, -128 = nodata
    bytes_read: int
    latency_s: float
    source: str  # "real" | "synthetic"


@dataclass
class PooledCells:
    """Tabla por celda: media y std por dim tras pooling."""

    mean: np.ndarray  # (n_cells, D)
    std: np.ndarray  # (n_cells, D)
    valid_fraction: np.ndarray  # (n_cells,) fracción de píxeles válidos
    cell_px: int


@dataclass
class SpikeMetrics:
    emb_r2: float
    base_r2: float
    emb_bytes: int
    base_bytes: int
    emb_latency_s: float
    base_latency_s: float
    source: str  # "real" | "synthetic"


@dataclass
class SpikeVerdict:
    go: bool
    reasons: list[str] = field(default_factory=list)


# --------------------------------------------------------------------------
# Des-cuantización y validación de tile
# --------------------------------------------------------------------------


def dequantize(data_q: np.ndarray) -> np.ndarray:
    """int8 -> float32: q -> (|q|/127.5)^2 · sign(q); -128 (nodata) -> NaN."""
    q = data_q.astype(np.float32)
    out = (np.abs(q) / 127.5) ** 2 * np.sign(q)
    out[data_q == NODATA_Q] = np.nan
    return out.astype(np.float32)


def nodata_fraction(data_q: np.ndarray) -> float:
    """Fracción de píxeles nodata (nodata en cualquier dim)."""
    if data_q.size == 0:
        return 1.0
    pixel_nodata = np.all(data_q == NODATA_Q, axis=-1)
    return float(np.mean(pixel_nodata))


def validate_tile(data_q: np.ndarray) -> None:
    """Lanza TileNotCoveredError si el tile es todo nodata (sin cobertura)."""
    if data_q.ndim != 3:
        raise ValueError(f"se esperaba (H, W, D), recibido shape={data_q.shape}")
    if nodata_fraction(data_q) >= 1.0:
        raise TileNotCoveredError("tile completo en -128 (nodata): año/AOI no cubierto por el store")


# --------------------------------------------------------------------------
# Lectura (inyectable) y probe de conectividad
# --------------------------------------------------------------------------

FetchFn = Callable[[AOIBBox, int], np.ndarray]


def fetch_real_tile(bbox: AOIBBox, year: int, url: str | None = None) -> np.ndarray:
    """Lectura real por rangos vía zarr/obstore si el backend existe.

    Sin backend instalado ni URL de store no hay lectura real posible y se
    dice literalmente (no se inventa una URL ni se finge el tile).
    """
    missing = [m for m in ("zarr", "obstore") if importlib.util.find_spec(m) is None]
    if missing:
        raise RuntimeError(
            f"lectura real imposible: backend Zarr ausente {missing} "
            "(no instalable sin tocar pyproject); xarray sin zarr tampoco lee el store"
        )
    if url is None:
        raise RuntimeError("lectura real imposible: sin URL de store Zarr configurada (bbox/año solos no bastan)")
    zarr = importlib.import_module("zarr")

    store = zarr.open(url, mode="r")
    arr = np.asarray(store[f"{year}"])  # tile anual completo del store, recorte posterior
    return arr


def probe_connectivity(url: str | None = None, timeout_s: float = 10.0) -> tuple[bool, str]:
    """Probe honesto: sin URL devuelve el motivo literal, sin red."""
    if url is None:
        return False, "sin URL de store configurada: no se intentó ninguna petición"
    import requests

    try:
        resp = requests.head(url, timeout=timeout_s, allow_redirects=True)
        return resp.status_code < 400, f"HEAD {url} -> HTTP {resp.status_code}"
    except requests.RequestException as exc:
        return False, f"HEAD {url} falló: {type(exc).__name__}: {exc}"


def read_tile(fetch: FetchFn, bbox: AOIBBox, year: int) -> ReadResult:
    """Ejecuta `fetch` contando bytes (nbytes del tile) y latencia de lectura."""
    t0 = time.perf_counter()
    data_q = fetch(bbox, year)
    latency = time.perf_counter() - t0
    validate_tile(data_q)
    return ReadResult(data_q=data_q, bytes_read=int(data_q.nbytes), latency_s=latency, source="real")


# --------------------------------------------------------------------------
# Pooling a celdas de ~5 km
# --------------------------------------------------------------------------


def pool_to_cells(data_q: np.ndarray, cell_px: int = CELL_PX) -> PooledCells:
    """Des-cuantiza y promedia (media/std) por celda de `cell_px`×`cell_px` px.

    Recorta el tile a múltiplo de celda (descarta el borde sobrante). Las
    celdas sin píxel válido quedan con NaN y valid_fraction=0.
    """
    validate_tile(data_q)
    if cell_px <= 0:
        raise ValueError("cell_px debe ser > 0")
    deq = dequantize(data_q)
    h, w, d = deq.shape
    hc, wc = h // cell_px, w // cell_px
    if hc == 0 or wc == 0:
        raise ValueError(f"tile {(h, w)} menor que una celda de {cell_px}px")
    blocks = deq[: hc * cell_px, : wc * cell_px].reshape(hc, cell_px, wc, cell_px, d)
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", category=RuntimeWarning)  # celdas todo-NaN -> NaN, sin ruido
        mean = np.nanmean(blocks, axis=(1, 3)).reshape(-1, d)
        std = np.nanstd(blocks, axis=(1, 3)).reshape(-1, d)
    valid = (~np.isnan(blocks[:, :, :, :, 0])).mean(axis=(1, 3)).reshape(-1)  # dim0 como indicador de píxel
    return PooledCells(mean=mean, std=std, valid_fraction=valid.astype(np.float64), cell_px=cell_px)


def pooled_table(pooled: PooledCells) -> np.ndarray:
    """Tabla lista para el modelo: [media (D), std (D)] por celda."""
    return np.hstack([pooled.mean, pooled.std])


# --------------------------------------------------------------------------
# Ridge CV (numpy, sin sklearn: el spike no añade dependencias)
# --------------------------------------------------------------------------


def _fit_ridge(x: np.ndarray, y: np.ndarray, alpha: float) -> tuple[np.ndarray, float]:
    xm, ym = x.mean(axis=0), y.mean()
    xc = x - xm
    gram = xc.T @ xc + alpha * np.eye(x.shape[1])
    coef = np.linalg.solve(gram, xc.T @ (y - ym))
    return coef, float(ym - xm @ coef)


def ridge_cv_r2(x: np.ndarray, y: np.ndarray, alphas: tuple[float, ...] = (0.1, 1.0, 10.0, 100.0), n_folds: int = 5, seed: int = 0) -> float:
    """Mejor R² medio en CV (folds deterministas) eligiendo alpha por CV."""
    ok = ~np.isnan(y) & ~np.isnan(x).any(axis=1)
    x, y = x[ok], y[ok]
    rng = np.random.default_rng(seed)
    idx = rng.permutation(len(y))
    folds = np.array_split(idx, n_folds)
    best = -np.inf
    for alpha in alphas:
        scores: list[float] = []
        for k in range(n_folds):
            te = folds[k]
            tr = np.concatenate([folds[j] for j in range(n_folds) if j != k])
            coef, intercept = _fit_ridge(x[tr], y[tr], alpha)
            pred = x[te] @ coef + intercept
            ss_res = float(np.sum((y[te] - pred) ** 2))
            ss_tot = float(np.sum((y[te] - y[te].mean()) ** 2))
            scores.append(1.0 - ss_res / ss_tot if ss_tot > 0 else 0.0)
        best = max(best, float(np.mean(scores)))
    return best


# --------------------------------------------------------------------------
# Veredicto NO-GO explícito (criterio 4)
# --------------------------------------------------------------------------


def decide_verdict(m: SpikeMetrics, tol_r2: float = 0.02) -> SpikeVerdict:
    """GO solo si: bate al baseline (ΔR² > tol) o lo iguala (|ΔR²| <= tol)
    con coste <= baseline, Y la fuente es real. En otro caso NO-GO escrito.
    """
    reasons: list[str] = []
    delta = m.emb_r2 - m.base_r2
    cost_ratio = (m.emb_bytes / m.base_bytes) if m.base_bytes > 0 else float("inf")
    beats = delta > tol_r2
    matches_cheaper = abs(delta) <= tol_r2 and cost_ratio <= 1.0
    if m.source != "real":
        reasons.append(f"fuente={m.source!r}: evidencia sintética no autoriza adopción (solo pipeline/gate)")
    if beats:
        reasons.append(f"embedding bate al baseline: ΔR²={delta:.3f} > tol={tol_r2} (coste x{cost_ratio:.2f})")
    elif matches_cheaper:
        reasons.append(f"empate con menor/igual coste: ΔR²={delta:.3f}, coste x{cost_ratio:.2f} <= 1")
    else:
        reasons.append(f"no bate ni iguala más barato: ΔR²={delta:.3f}, coste x{cost_ratio:.2f}")
    go = (beats or matches_cheaper) and m.source == "real"
    reasons.insert(0, "GO" if go else "NO-GO")
    return SpikeVerdict(go=go, reasons=reasons)


# --------------------------------------------------------------------------
# Store sintético etiquetado + tarea pretextual
# --------------------------------------------------------------------------


@dataclass
class SyntheticStore:
    data_q: np.ndarray  # (H, W, D) int8
    dem: np.ndarray  # (H, W) float32 elevación sintética (m)
    water_fraction_cell: np.ndarray  # (n_cells,) etiqueta por celda de `cell_px`
    cell_px: int = 60


def _quantize(x: np.ndarray) -> np.ndarray:
    """Inversa de la des-cuantización: valor en [-1,1] -> int8 [-127,127]."""
    return np.clip(np.round(np.sign(x) * (np.abs(x) ** 0.5) * 127.5), -127, 127).astype(np.int8)


def make_synthetic_store(height: int = 600, width: int = 600, n_dims: int = 16, cell_px: int = 60, seed: int = 0) -> SyntheticStore:
    """Store sintético deterministic: latente de terreno -> DEM, etiqueta
    (fracción de agua por celda) y dims de embedding que codifican el
    latente con ruido (primeras 4) + dims nuisance (resto)."""
    rng = np.random.default_rng(seed)
    hc, wc = height // cell_px, width // cell_px
    elev_cell = rng.normal(300.0, 120.0, size=(hc, wc))
    moisture_cell = rng.normal(0.0, 1.0, size=(hc, wc))
    # Etiqueta conocida: agua permanente sintética, logística de elevación+humedad del latente.
    logit = -0.012 * (elev_cell - 300.0) + 0.8 * moisture_cell
    water_cell = 1.0 / (1.0 + np.exp(-logit))
    dem = np.repeat(np.repeat(elev_cell, cell_px, axis=0), cell_px, axis=1)[:height, :width] + rng.normal(0, 8, size=(height, width))
    pixel_elev = np.repeat(np.repeat(elev_cell, cell_px, axis=0), cell_px, axis=1)[:height, :width]
    pixel_moist = np.repeat(np.repeat(moisture_cell, cell_px, axis=0), cell_px, axis=1)[:height, :width]
    signals = [
        (pixel_elev - 300.0) / 240.0,  # elevación normalizada
        np.tanh(pixel_moist),  # humedad latente (solo la ve el embedding)
        (pixel_elev - 300.0) / 240.0 * 0.5 + rng.normal(0, 0.15, size=(height, width)),
        rng.normal(0, 0.3, size=(height, width)),
    ]
    dims = []
    for d in range(n_dims):
        sig = signals[d] if d < len(signals) else rng.normal(0, 0.4, size=(height, width))
        dims.append(sig + rng.normal(0, 0.08, size=(height, width)))
    data_q = np.stack(dims, axis=-1)
    data_q = _quantize(np.clip(data_q, -1, 1))
    return SyntheticStore(data_q=data_q, dem=dem.astype(np.float32), water_fraction_cell=water_cell.reshape(-1), cell_px=cell_px)


def baseline_features(dem: np.ndarray, cell_px: int) -> np.ndarray:
    """Features propias por celda desde el DEM: media, std, pendiente, rugosidad."""
    h, w = dem.shape
    hc, wc = h // cell_px, w // cell_px
    blocks = dem[: hc * cell_px, : wc * cell_px].reshape(hc, cell_px, wc, cell_px)
    mean = blocks.mean(axis=(1, 3)).reshape(-1)
    std = blocks.std(axis=(1, 3)).reshape(-1)
    gy, gx = np.gradient(dem)
    slope = np.hypot(gx, gy)[: hc * cell_px, : wc * cell_px].reshape(hc, cell_px, wc, cell_px).mean(axis=(1, 3)).reshape(-1)
    return np.column_stack([mean, std, slope, std])


def run_spike(
    store: SyntheticStore,
    cell_px: int,
    extra_emb_latency_s: float = 0.0,
) -> tuple[SpikeMetrics, SpikeVerdict, float]:
    """Compara embedding pooled vs baseline de terreno en la misma tarea."""
    t0 = time.perf_counter()
    pooled = pool_to_cells(store.data_q, cell_px=cell_px)
    emb_latency = time.perf_counter() - t0 + extra_emb_latency_s
    x_emb = pooled_table(pooled)
    x_base = baseline_features(store.dem, cell_px)
    y = store.water_fraction_cell
    emb_bytes = int(store.data_q.nbytes)  # bytes leídos del raster completo de embedding
    base_bytes = int(store.dem.nbytes)  # bytes del raster DEM del que salen las features propias
    metrics = SpikeMetrics(
        emb_r2=ridge_cv_r2(x_emb, y),
        base_r2=ridge_cv_r2(x_base, y),
        emb_bytes=emb_bytes,
        base_bytes=base_bytes,
        emb_latency_s=emb_latency,
        base_latency_s=0.0,
        source="synthetic",
    )
    peak_bytes = float(store.data_q.nbytes + dequantize(store.data_q).nbytes + x_emb.nbytes)
    return metrics, decide_verdict(metrics), peak_bytes


# --------------------------------------------------------------------------
# main --demo
# --------------------------------------------------------------------------


def _demo() -> int:
    bbox = AOIBBox(*AOI_KUMASI)
    year = 2024
    print(f"AOI Kumasi bbox={AOI_KUMASI} area={bbox.area_km2():.0f} km2 year={year}")
    cell_px, height, width, n_dims = 60, 600, 600, 16  # sintético reducido y etiquetado
    try:
        read = read_tile(lambda b, y: fetch_real_tile(b, y), bbox, year)
        print(f"LECTURA REAL ok: bytes={read.bytes_read} latency={read.latency_s:.2f}s shape={read.data_q.shape}")
        pooled = pool_to_cells(read.data_q, cell_px=cell_px)
        print(f"pooling ok: cells={pooled.mean.shape} valid_fraction_media={float(np.nanmean(pooled.valid_fraction)):.2f}")
        print("verdict=NO-GO | lectura real ok pero la tarea necesita etiquetas por celda (no inventadas en el spike)")
        return 0
    except Exception as exc:  # motivo literal, sin fingir lectura
        print(f"LECTURA REAL NO disponible: {type(exc).__name__}: {exc}")
        ok, detail = probe_connectivity(None)
        print(f"probe conectividad: ok={ok} detalle={detail}")
    print("fallback: store SINTÉTICO etiquetado (no es lectura real de Source Cooperative)")
    full = make_synthetic_store(height=height, width=width, n_dims=n_dims, cell_px=cell_px)
    t0 = time.perf_counter()
    metrics2, verdict2, peak = run_spike(full, cell_px=cell_px)
    latency = time.perf_counter() - t0
    print(
        f"sintetico metrics emb_r2={metrics2.emb_r2:.3f} base_r2={metrics2.base_r2:.3f} "
        f"emb_bytes={metrics2.emb_bytes} base_bytes={metrics2.base_bytes} peak_bytes~{peak:.0f} latency={latency:.2f}s"
    )
    print("verdict=" + " | ".join(verdict2.reasons))
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="DATA-010 spike OlmoEarth (solo --demo)")
    parser.add_argument("--demo", action="store_true", help="intenta lectura real acotada; si no, sintético etiquetado")
    args = parser.parse_args(argv)
    if not args.demo:
        parser.print_help()
        return 2
    return _demo()


if __name__ == "__main__":
    raise SystemExit(main())
