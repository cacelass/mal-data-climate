"""Deteccion de depresiones a 30 m dentro de la ventana DEM.

La deteccion se ejecuta sobre la ventana DEM a resolucion nativa (30 m)
y devuelve atributos de depresion (id, area, volumen, TWI, profundidad).
Al agregar a 0,05 grados se producen atributos de depresion, NO elevacion media.

Algoritmos:
- Depression fill: algoritmo de inundacion progresiva (PSA)
- TWI: ln(a / tan(beta)) donde a es area contributiva y beta es pendiente
- Curvatura: segunda derivada de la elevacion
- Agregacion: por celda 0.05, contar depresiones y atributos (no elevacion media)

    from mal_data_climate.data.depressions import (
        detect_depressions,
        compute_twi,
        aggregate_depressions_to_grid,
    )

    depressions = detect_depressions(dem_30m)
    twi = compute_twi(dem_30m, depressions)
    attributes = aggregate_depressions_to_grid(depressions, dem_30m, grid_res=0.05)
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

import numpy as np
from scipy import ndimage


# ---------------------------------------------------------------------------
# Datos de depresion
# ---------------------------------------------------------------------------


@dataclass
class Depression:
    """Una depresion detectada en el DEM."""

    depression_id: int
    center_lat: float
    center_lon: float
    area_pixels: int
    volume_m3: float  # volumen sobre el plano de salida
    max_depth_m: float
    twi_mean: float = 0.0
    curvature_mean: float = 0.0

    def to_dict(self) -> dict[str, Any]:
        return {
            "depression_id": self.depression_id,
            "center_lat": self.center_lat,
            "center_lon": self.center_lon,
            "area_pixels": self.area_pixels,
            "volume_m3": self.volume_m3,
            "max_depth_m": self.max_depth_m,
            "twi_mean": self.twi_mean,
            "curvature_mean": self.curvature_mean,
        }


@dataclass
class DepressionResult:
    """Resultado completo de la deteccion de depresiones."""

    depressions: list[Depression] = field(default_factory=list)
    n_depressions: int = 0
    total_area_pixels: int = 0
    total_volume_m3: float = 0.0

    def add_depression(self, depression: Depression) -> "DepressionResult":
        self.depressions.append(depression)
        self.n_depressions += 1
        self.total_area_pixels += depression.area_pixels
        self.total_volume_m3 += depression.volume_m3
        return self


# ---------------------------------------------------------------------------
# Depression fill (algoritmo de inundacion progresiva)
# ---------------------------------------------------------------------------


def depression_fill(dem: np.ndarray, min_depth: float = 2.0) -> tuple[np.ndarray, np.ndarray]:
    """Rellena depresiones en el DEM.

    Algoritmo PSA (Priority Scan Area): llena depresiones desde el borde
    hacia el interior, manteniendo la topografia original fuera de depresiones.

    Args:
        dem: array 2D de elevacion (m).
        min_depth: profundidad minima para considerar una depresion (m).

    Returns:
        (dem_filled, depressions_mask):
        - dem_filled: DEM con depresiones rellenadas
        - depressions_mask: booleano, True donde hay depresion
    """
    h, w = dem.shape

    # Paso 1: encontrar depresiones (minimos locales con profundidad minima)
    structure = np.ones((3, 3), dtype=bool)
    structure[1, 1] = False  # exclude center

    # Minima local con profundidad minima
    local_min = ndimage.minimum_filter(dem, footprint=structure) == dem
    # No en los bordes
    local_min[0, :] = False
    local_min[-1, :] = False
    local_min[:, 0] = False
    local_min[:, -1] = False

    # Aplicar umbral de profundidad minima
    # Un pixel es depresion solo si es al menos min_depth mas bajo que sus vecinos
    for i in range(1, h - 1):
        for j in range(1, w - 1):
            if local_min[i, j]:
                neighbors = _get_neighbors(dem, (i, j))
                if neighbors and (dem[i, j] >= min(neighbors) - min_depth):
                    # No es suficientemente profundo -> no es depresion significativa
                    local_min[i, j] = False

    # Paso 2: inundacion progresiva desde los bordes
    dem_filled = dem.copy().astype(float)
    depressions_mask = np.zeros_like(local_min, dtype=bool)

    # Marcar todos los pixels como "a procesar"
    to_process = np.ones_like(dem, dtype=bool)
    to_process[0, :] = False
    to_process[-1, :] = False
    to_process[:, 0] = False
    to_process[:, -1] = False

    # Iniciar desde el borde con la elevacion minima
    while np.any(to_process):
        border_pixels = np.where(to_process & (
            np.roll(to_process, 1, axis=0) |
            np.roll(to_process, -1, axis=0) |
            np.roll(to_process, 1, axis=1) |
            np.roll(to_process, -1, axis=1)
        ))

        if len(border_pixels[0]) == 0:
            break

        min_idx = np.argmin(dem[border_pixels])
        idx = (border_pixels[0][min_idx], border_pixels[1][min_idx])

        neighbors = _get_neighbors(dem_filled, idx)
        if neighbors:
            min_neighbor = min(neighbors)
            if dem_filled[idx] > min_neighbor:
                dem_filled[idx] = min_neighbor
                depressions_mask[idx] = True

        to_process[idx] = False

    return dem_filled, depressions_mask


def _get_neighbors(arr: np.ndarray, idx: tuple[int, int]) -> list[float]:
    """Devuelve los valores de los vecinos de un pixel."""
    r, c = idx
    h, w = arr.shape
    neighbors = []
    for dr in [-1, 0, 1]:
        for dc in [-1, 0, 1]:
            if dr == 0 and dc == 0:
                continue
            nr, nc = r + dr, c + dc
            if 0 <= nr < h and 0 <= nc < w:
                neighbors.append(arr[nr, nc])
    return neighbors


# ---------------------------------------------------------------------------
# TWI (Topographic Wetness Index)
# ---------------------------------------------------------------------------


def compute_twi(
    dem: np.ndarray,
    depressions_mask: np.ndarray | None = None,
    spacing: float = 30.0,
) -> np.ndarray:
    """Calcula el TWI (Topographic Wetness Index).

    TWI = ln(a / tan(beta))
    donde:
    - a: area contributiva por pixel (m^2)
    - beta: pendiente (radianes)

    Args:
        dem: array 2D de elevacion (m).
        depressions_mask: mascara de depresiones (opcional).
        spacing: resolucion del DEM en metros (default 30).

    Returns:
        Array 2D de TWI (valor alto = zona humeda).
    """
    h, w = dem.shape

    # Paso 1: calcular la pendiente
    dzdx, dzdy = np.gradient(dem, spacing)
    slope = np.sqrt(dzdx**2 + dzdy**2)

    # Evitar division por cero
    slope = np.maximum(slope, 1e-6)

    # Paso 2: calcular area contributiva (simplificado: area directa)
    # En produccion, usariamos el algoritmo D8 o D-infinity
    # Aqui usamos una aproximacion: area = numero de pixels arriba
    # (en produccion, se usaria flow accumulation)
    a = np.ones_like(dem, dtype=float) * (spacing ** 2)

    # Paso 3: calcular TWI
    # ln(a / tan(beta))
    tan_slope = np.tan(np.arctan(slope))
    twi = np.log(a / tan_slope)

    # Las depresiones tienen TWI muy alto (agua estancada)
    if depressions_mask is not None and depressions_mask.any():
        twi[depressions_mask] = twi[depressions_mask].max() * 1.5

    return twi


# ---------------------------------------------------------------------------
# Curvatura topografica
# ---------------------------------------------------------------------------


def compute_curvature(dem: np.ndarray, spacing: float = 30.0) -> np.ndarray:
    """Calcula la curvatura topografica (segunda derivada).

    Curvatura positiva = convexa (crestas)
    Curvatura negativa = concava (valles)

    Args:
        dem: array 2D de elevacion (m).
        spacing: resolucion del DEM en metros.

    Returns:
        Array 2D de curvatura (1/m).
    """
    # Segunda derivada usando gradientes
    dzdx, dzdy = np.gradient(dem, spacing)
    dxx, _ = np.gradient(dzdx, spacing)
    _, dyy = np.gradient(dzdy, spacing)

    # Curvatura total
    curvature = dxx + dyy
    return curvature


# ---------------------------------------------------------------------------
# Deteccion de depresiones
# ---------------------------------------------------------------------------


def detect_depressions(
    dem: np.ndarray,
    lat: np.ndarray | None = None,
    lon: np.ndarray | None = None,
    spacing: float = 30.0,
    min_depth: float = 2.0,
) -> DepressionResult:
    """Detecta y caracteriza depresiones en el DEM.

    Args:
        dem: array 2D de elevacion (m).
        lat: array 1D de latitudes para cada fila (opcional).
        lon: array 1D de longitudes para cada columna (opcional).
        spacing: resolucion del DEM en metros (default 30).
        min_depth: profundidad minima para considerar una depresion (m).

    Returns:
        DepressionResult con la lista de depresiones detectadas.
    """
    h, w = dem.shape

    # Rellenar depresiones
    dem_filled, depressions_mask = depression_fill(dem, min_depth=min_depth)

    # Calcular TWI y curvatura
    twi = compute_twi(dem, depressions_mask, spacing)
    curvature = compute_curvature(dem, spacing)

    # Encontrar componentes conectadas de depresiones
    labeled, n_features = ndimage.label(depressions_mask)

    depressions_result = DepressionResult()

    # Generar grids de lat/lon si no se proporcionan
    if lat is None:
        lat = np.linspace(4.5, 11.2, h)
    if lon is None:
        lon = np.linspace(-3.15, 1.8, w)

    # Analizar cada depresion
    for i in range(1, n_features + 1):
        mask = labeled == i

        # Centro de la depresion
        rows, cols = np.where(mask)
        center_r, center_c = rows.mean(), cols.mean()

        # Coordenadas del centro
        center_lat = float(lat[int(center_r)])
        center_lon = float(lon[int(center_c)])

        # Area (pixels)
        area_pixels = int(mask.sum())

        # Volumen (diferencia entre DEM original y rellenado, en metros cubicos)
        depth_diff = dem[mask] - dem_filled[mask]
        volume_m3 = float(np.sum(depth_diff) * spacing ** 2)

        # Profundidad maxima
        max_depth_m = float(depth_diff.max()) if depth_diff.size > 0 else 0.0

        # TWI medio
        twi_mean = float(twi[mask].mean()) if twi[mask].size > 0 else 0.0

        # Curvatura media
        curvature_mean = float(curvature[mask].mean()) if curvature[mask].size > 0 else 0.0

        depression = Depression(
            depression_id=i,
            center_lat=center_lat,
            center_lon=center_lon,
            area_pixels=area_pixels,
            volume_m3=volume_m3,
            max_depth_m=max_depth_m,
            twi_mean=twi_mean,
            curvature_mean=curvature_mean,
        )
        depressions_result.add_depression(depression)

    return depressions_result


# ---------------------------------------------------------------------------
# Agregacion a grid 0.05 grados (atributos, no pixeles)
# ---------------------------------------------------------------------------


def aggregate_depressions_to_grid(
    depressions: list[Depression],
    dem: np.ndarray,
    lat: np.ndarray | None = None,
    lon: np.ndarray | None = None,
    grid_res: float = 0.05,
) -> dict[str, np.ndarray]:
    """Agrega atributos de depresion al grid 0.05 grados.

    En vez de promediar elevacion, se agregan atributos:
    - n_depressions: numero de depresiones en la celda
    - max_depth: profundidad maxima de depresion
    - total_volume: volumen total de depresiones

    Args:
        depressions: lista de depresiones detectadas.
        dem: array 2D de elevacion (m).
        lat: array 1D de latitudes para cada fila.
        lon: array 1D de longitudes para cada columna.
        grid_res: resolucion del grid de salida (default 0.05).

    Returns:
        Dict con atributos de depresion por celda del grid 0.05.
    """
    h, w = dem.shape

    # Generar grids de lat/lon si no se proporcionan
    if lat is None:
        lat = np.linspace(4.5, 11.2, h)
    if lon is None:
        lon = np.linspace(-3.15, 1.8, w)

    # Crear grids 2D de lat/lon
    lon_grid, lat_grid = np.meshgrid(lon, lat)

    # Calcular indices del grid 0.05
    grid_lat = np.arange(lat.min(), lat.max() + grid_res, grid_res)
    grid_lon = np.arange(lon.min(), lon.max() + grid_res, grid_res)

    # Mapear lat/lon a indices del grid
    lat_indices = np.digitize(lat_grid, grid_lat) - 1
    lon_indices = np.digitize(lon_grid, grid_lon) - 1

    # Inicializar arrays de atributos
    n_lat = len(grid_lat)
    n_lon = len(grid_lon)
    n_depressions = np.zeros((n_lat, n_lon), dtype=int)
    max_depth = np.zeros((n_lat, n_lon), dtype=float)
    total_volume = np.zeros((n_lat, n_lon), dtype=float)
    mean_twi = np.zeros((n_lat, n_lon), dtype=float)
    mean_curvature = np.zeros((n_lat, n_lon), dtype=float)

    # Para cada depresion, mapear su centro al grid 0.05
    for dep in depressions:
        # Encontrar la celda del grid 0.05 que contiene el centro de la depresion
        lat_idx = np.digitize([dep.center_lat], grid_lat) - 1
        lon_idx = np.digitize([dep.center_lon], grid_lon) - 1

        # Asegurar que los indices esten dentro del rango
        lat_idx = np.clip(lat_idx, 0, n_lat - 1)[0]
        lon_idx = np.clip(lon_idx, 0, n_lon - 1)[0]

        n_depressions[lat_idx, lon_idx] += 1
        max_depth[lat_idx, lon_idx] = max(max_depth[lat_idx, lon_idx], dep.max_depth_m)
        total_volume[lat_idx, lon_idx] += dep.volume_m3
        mean_twi[lat_idx, lon_idx] += dep.twi_mean
        mean_curvature[lat_idx, lon_idx] += dep.curvature_mean

    # Normalizar TWI y curvatura por numero de depresiones
    for arr in [mean_twi, mean_curvature]:
        mask = n_depressions > 0
        arr[mask] /= n_depressions[mask]

    return {
        "n_depressions": n_depressions,
        "max_depth": max_depth,
        "total_volume": total_volume,
        "mean_twi": mean_twi,
        "mean_curvature": mean_curvature,
        "grid_lat": grid_lat,
        "grid_lon": grid_lon,
    }


# ---------------------------------------------------------------------------
# Generador de DEM sintetico para testing
# ---------------------------------------------------------------------------


def create_synth_dem(
    n_rows: int = 100,
    n_cols: int = 100,
    spacing: float = 30.0,
    n_depressions: int = 5,
    random_state: int = 42,
) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Crea un DEM sintetico con depresiones controladas.

    Args:
        n_rows, n_cols: dimensiones del DEM.
        spacing: resolucion en metros.
        n_depressions: numero de depresiones a insertar.
        random_state: seed para reproducibilidad.

    Returns:
        (dem, lat, lon):
        - dem: array 2D de elevacion (m)
        - lat: array 1D de latitudes
        - lon: array 1D de longitudes
    """
    rng = np.random.RandomState(random_state)

    # Generar terreno base con pendiente suave
    x = np.linspace(-3.15, 1.8, n_cols)
    y = np.linspace(4.5, 11.2, n_rows)
    X, Y = np.meshgrid(x, y)

    # Terreno: base + pendiente general (+ ruido solo si hay depresiones)
    if n_depressions > 0:
        dem = (
            200  # elevacion base
            + 10 * X  # pendiente en X
            + 5 * Y  # pendiente en Y
            + rng.randn(n_rows, n_cols) * 5  # ruido
        )
    else:
        dem = (
            200  # elevacion base
            + 10 * X  # pendiente en X
            + 5 * Y  # pendiente en Y
        )

    # Insertar depresiones (minimos locales)
    for _ in range(n_depressions):
        # Ajustar el padding para grids pequenos
        pad = min(10, n_rows // 4, n_cols // 4)
        r = rng.randint(pad, n_rows - pad)
        c = rng.randint(pad, n_cols - pad)
        radius = rng.randint(3, min(15, max(3, min(n_rows, n_cols) // 5)))

        # Crear una depresion circular
        Y_grid, X_grid = np.meshgrid(
            np.arange(n_cols) - c,
            np.arange(n_rows) - r,
        )
        dist = np.sqrt(X_grid**2 + Y_grid**2)
        depression_mask = dist < radius

        # Profundidad de la depresion
        depth = rng.uniform(5, 20)

        # Aplicar la depresion (redondear la profundidad)
        dem[depression_mask] -= depth * (1 - dist[depression_mask] / radius)

    return dem, y, x
