"""Variables topográficas derivadas de un DEM, y niveles de depresión.

Un DEM de 30 m describe la *forma* del terreno a 30 m; no describe la
precipitación a 30 m. CHIRPS (~5 km) y ERA5 (~10-25 km) no pueden localizar
un charco de decenas de metros, aunque el píxel del DEM sí pueda decir si
ese punto es cóncavo, plano y receptor de escorrentía. Este módulo separa
esas dos afirmaciones:

1. Deriva variables topográficas puras sobre arrays ``numpy`` (pendiente,
   curvaturas, acumulación de flujo, TWI, distancia a la red de drenaje y
   conectividad).
2. Clasifica cada celda en niveles **anidados y explícitos**::

       NONE < TOPOGRAPHIC_DEPRESSION < POTENTIAL_DEPRESSION
            < ACCUMULATION_DEPRESSION < HABITAT_POTENTIAL

   Ningún nivel afirma «hay un criadero de *Anopheles*». Como mucho,
   ``HABITAT_POTENTIAL`` afirma «la forma + la acumulación son compatibles
   con que se forme agua estancada si llueve aquí». La confirmación exige
   precipitación, persistencia de agua (p. ej. GSW temporal), suelo,
   vegetación y observación de campo.

Métodos y aproximaciones (honestas, no escondidas)
--------------------------------------------------
* **Pendiente (Horn, 1981)**: diferencias finitas 3x3 ponderadas por 1-2-1.
  Se devuelve ``tan(beta)`` (adimensional), no grados.
* **Curvaturas (perfil y plan)**: segundas derivadas por diferencias
  centrales (``r``, ``t``, ``s``) combinadas con el gradiente de Horn según
  las fórmulas clásicas tipo Evans/Zevenbergen. Con la convención aquí
  adoptada, curvatura de perfil negativa = cóncava en la dirección de la
  pendiente (retiene) y positiva = convexa (dispersa); curvatura plan
  negativa = convergente y positiva = divergente. En píxeles con
  ``tan(beta) < 1e-6`` la dirección de flujo es indefinida y ambas
  curvaturas se fijan a 0.0 (documentado, no es un cálculo).
* **Flujo (D8 simple)**: cada celda entrega todo su flujo a *un* vecino
  (el de máximo descenso ``dz/distancia``; desempate determinista
  N, NE, E, SE, S, SW, W, NW). **Sin relleno de depresiones ni breaching**:
  en una cubeta real la acumulación se detiene en el mínimo, que es justo
  el artefacto que el clasificador explota, pero también significa que
  microdepresiones ruidosas del DEM cortan el flujo. No hay dispersión
  (eso sería D-infinito/MFD), infiltración ni evaporación.
* **TWI** ``= ln(a / tan(beta))`` con ``a`` = área específica de captación
  aproximada ``acumulación_celdas * cellsize`` (ancho de contorno ≈
  ``cellsize``). En zonas planas ``tan(beta)`` se acota inferiormente con
  ``min_slope_tan`` (defecto 1e-3) para no dividir por cero; ese suelo
  domina el TWI en los llanos y debe declararse al comparar estudios.
* **Distancia a drenaje**: transformada euclidiana de distancia (EDT de
  scipy) a las celdas con acumulación ``>= drainage_threshold_cells``.
  Si no hay ninguna celda de drenaje, la distancia es NaN (indefinida),
  no 0 ni infinito.
* **Conectividad (versión simple)**: siguiendo el receptor D8 de cada
  celda, ¿se alcanza el borde del ráster? La fracción global es sobre
  celdas de drenaje. Una depresión cerrada *no* alcanza el borde: eso
  describe evacuación, no ausencia de hábitat (un charco es, en gran
  parte, una depresión que no evacua). Por eso la conectividad **no** es
  puerta del nivel de hábitat-potencial; se reporta como diagnóstico.

Tratamiento de nodata/bordes: el nodata es todo valor no finito (NaN o
infinito). Toda función es pura (copia la entrada, nunca la muta) y
devuelve NaN donde la celda o su vecindad 3x3 toca nodata (Horn y
segundas derivadas necesitan la plantilla completa). Los bordes del
ráster se completan por **extrapolación lineal** del par de celdas del
borde (no replicando el valor: replicar partiría a la mitad la pendiente
del borde e inventaría curvatura en un plano). La extrapolación conserva
exactamente gradiente y segundas derivadas de un plano, es finita en
todo el borde, pero sigue siendo una hipótesis fuera del ráster: en
curvas reales el valor del borde es menos fiable que el interior.

    python -m mal_data_climate.features.terrain_derived --demo
"""

from __future__ import annotations

import argparse
import math
from collections.abc import Sequence
from dataclasses import dataclass
from enum import IntEnum

import numpy as np
from numpy.typing import NDArray
from scipy import ndimage

FloatArray = NDArray[np.float64]
BoolArray = NDArray[np.bool_]
IntArray = NDArray[np.int64]

#: Umbral de ``tan(beta)`` por debajo del cual la dirección de pendiente se
#: considera indefinida para las curvaturas (ver docstring del módulo).
_FLAT_GRADIENT_TAN = 1e-6

#: Direcciones D8 en orden de desempate: N, NE, E, SE, S, SW, W, NW.
#: La fila crece hacia el sur (convención ráster habitual, norte arriba).
_D8_OFFSETS: tuple[tuple[int, int], ...] = (
    (-1, 0),
    (-1, 1),
    (0, 1),
    (1, 1),
    (1, 0),
    (1, -1),
    (0, -1),
    (-1, -1),
)


# ── Validación ──────────────────────────────────────────────────────────────


def _validate_dem(z: NDArray[np.float64], cellsize: float) -> FloatArray:
    """Copia ``z`` como float64, NaN donde no finito; exige 2D y tamaño > 0."""
    if not math.isfinite(cellsize) or cellsize <= 0:
        raise ValueError(f"cellsize debe ser finito y > 0; recibido {cellsize!r}")
    grid = np.array(z, dtype=np.float64, copy=True)
    if grid.ndim != 2:
        raise ValueError(f"el DEM debe ser 2D; recibido shape {grid.shape}")
    if grid.size == 0:
        raise ValueError("el DEM está vacío")
    grid[~np.isfinite(grid)] = np.nan
    return grid


def _validate_threshold_cells(threshold_cells: int) -> int:
    if threshold_cells < 1:
        raise ValueError(f"threshold_cells debe ser >= 1; recibido {threshold_cells!r}")
    return int(threshold_cells)


def _padded_edge(grid: FloatArray) -> FloatArray:
    return np.pad(grid, 1, mode="edge")


def _padded_linear(grid: FloatArray) -> FloatArray:
    """Una celda de margen extrapolando linealmente desde el borde.

    Conserva exactamente cualquier plano (gradiente y segundas derivadas)
    también en el borde; con tamaño 1 en un eje replica ese eje. Si la
    segunda celda es nodata, el margen extrapolado es NaN y la nodata se
    propaga como en el interior.
    """
    out: FloatArray = _padded_edge(grid)
    for axis in (0, 1):
        size = grid.shape[axis]
        if size < 2:
            continue
        if axis == 0:
            out[0, :] = 2.0 * out[1, :] - out[2, :]
            out[-1, :] = 2.0 * out[-2, :] - out[-3, :]
        else:
            out[:, 0] = 2.0 * out[:, 1] - out[:, 2]
            out[:, -1] = 2.0 * out[:, -2] - out[:, -3]
    return out


def _padded_nan(grid: FloatArray) -> FloatArray:
    return np.pad(grid, 1, mode="constant", constant_values=np.nan)


# ── Pendiente (Horn) y gradientes ───────────────────────────────────────────


def horn_gradients(z: NDArray[np.float64], cellsize: float) -> tuple[FloatArray, FloatArray]:
    """Gradiente de Horn (1981): ``(dz/dx este, dz/dy norte)`` en m/m.

    Con vecindad ``z1..z9`` (NW,N,NE,W,C,E,SW,S,SE)::

        dz/dx = ((z3 + 2*z6 + z9) - (z1 + 2*z4 + z7)) / (8*cellsize)
        dz/dy = ((z1 + 2*z2 + z3) - (z7 + 2*z8 + z9)) / (8*cellsize)

    Es NaN en toda celda cuya vecindad 3x3 toque nodata. En los bordes del
    ráster la vecindad se completa por extrapolación lineal (ver módulo).
    """
    grid = _validate_dem(z, cellsize)
    p = _padded_linear(grid)
    nw, n, ne = p[:-2, :-2], p[:-2, 1:-1], p[:-2, 2:]
    w, e = p[1:-1, :-2], p[1:-1, 2:]
    sw, s, se = p[2:, :-2], p[2:, 1:-1], p[2:, 2:]
    dzdx: FloatArray = ((ne + 2.0 * e + se) - (nw + 2.0 * w + sw)) / (8.0 * cellsize)
    dzdy: FloatArray = ((nw + 2.0 * n + ne) - (sw + 2.0 * s + se)) / (8.0 * cellsize)
    # Horn no usa el píxel central (coeficiente 0): sin esta máscara una
    # celda nodata rodeada de datos válidos daría pendiente finita.
    invalid_centre = ~np.isfinite(grid)
    dzdx[invalid_centre] = np.nan
    dzdy[invalid_centre] = np.nan
    return dzdx, dzdy


def slope_horn(z: NDArray[np.float64], cellsize: float) -> FloatArray:
    """Pendiente de Horn como ``tan(beta) = sqrt(p^2 + q^2)`` (adimensional).

    ``tan(beta) = 0.05`` ≈ 2.9°, ``0.02`` ≈ 1.1°. NaN junto a nodata.
    """
    p, q = horn_gradients(z, cellsize)
    slope: FloatArray = np.sqrt(p * p + q * q)
    return slope


# ── Curvaturas de perfil y plan ─────────────────────────────────────────────


def curvatures(z: NDArray[np.float64], cellsize: float) -> tuple[FloatArray, FloatArray]:
    """Curvaturas ``(perfil, plan)`` en 1/m, método documentado en el módulo.

    Segundas derivadas por diferencias centrales sobre la plantilla 3x3::

        r = d2z/dx2,  t = d2z/dy2 (y norte),  s = d2z/dxdy

    combinadas con el gradiente de Horn ``(p, q)``::

        perfil = -(p^2*r + 2*p*q*s + q^2*t) / ((p^2+q^2) * (1+p^2+q^2)^1.5)
        plan   = -(q^2*r - 2*p*q*s + p^2*t) / (p^2+q^2)^1.5

    Convención de signos: perfil < 0 cóncavo en la dirección del flujo
    (retiene agua), > 0 convexo (dispersa); plan < 0 convergente,
    > 0 divergente. Si ``tan(beta) < 1e-6`` ambas valen 0.0 (dirección
    indefinida). NaN donde la plantilla toca nodata.
    """
    grid = _validate_dem(z, cellsize)
    p_grad, q_grad = horn_gradients(grid, cellsize)
    pad = _padded_linear(grid)
    nw, n, ne = pad[:-2, :-2], pad[:-2, 1:-1], pad[:-2, 2:]
    w, c, e = pad[1:-1, :-2], pad[1:-1, 1:-1], pad[1:-1, 2:]
    sw, s, se = pad[2:, :-2], pad[2:, 1:-1], pad[2:, 2:]
    h2 = cellsize * cellsize
    r: FloatArray = (e - 2.0 * c + w) / h2
    t: FloatArray = (n - 2.0 * c + s) / h2
    mixed: FloatArray = ((ne - nw) - (se - sw)) / (4.0 * h2)

    grad2 = p_grad * p_grad + q_grad * q_grad
    finite = np.isfinite(grad2) & np.isfinite(r) & np.isfinite(t) & np.isfinite(mixed)
    flat = finite & (grad2 < _FLAT_GRADIENT_TAN**2)
    usable = finite & ~flat

    profile: FloatArray = np.full(grid.shape, np.nan, dtype=np.float64)
    plan: FloatArray = np.full(grid.shape, np.nan, dtype=np.float64)
    denom_profile = grad2 * (1.0 + grad2) ** 1.5
    denom_plan = grad2**1.5
    np.divide(
        -(p_grad * p_grad * r + 2.0 * p_grad * q_grad * mixed + q_grad * q_grad * t),
        denom_profile,
        out=profile,
        where=usable,
    )
    np.divide(
        -(q_grad * q_grad * r - 2.0 * p_grad * q_grad * mixed + p_grad * p_grad * t),
        denom_plan,
        out=plan,
        where=usable,
    )
    profile[flat] = 0.0
    plan[flat] = 0.0
    return profile, plan


def profile_curvature(z: NDArray[np.float64], cellsize: float) -> FloatArray:
    """Curvatura de perfil (ver :func:`curvatures` para método y signos)."""
    return curvatures(z, cellsize)[0]


def plan_curvature(z: NDArray[np.float64], cellsize: float) -> FloatArray:
    """Curvatura plan (ver :func:`curvatures` para método y signos)."""
    return curvatures(z, cellsize)[1]


# ── Mínimos locales ─────────────────────────────────────────────────────────


def local_low_mask(z: NDArray[np.float64], cellsize: float) -> BoolArray:
    """Celdas válidas sin ningún vecino válido más bajo (mínimo/flat local).

    «Sin vecino más bajo» incluye las mesetas planas (todos los vecinos
    iguales cuentan como bajos locales) y los píxeles aislados válidos.
    Los vecinos nodata o fuera del ráster se ignoran. Es complementario a
    la curvatura: el fondo plano de una cubeta tiene curvatura 0 por
    construcción, pero sí es ``local_low``.
    """
    grid = _validate_dem(z, cellsize)
    pad = _padded_nan(grid)
    centre = pad[1:-1, 1:-1]
    has_lower = np.zeros(grid.shape, dtype=bool)
    for dr in (-1, 0, 1):
        for dc in (-1, 0, 1):
            if dr == 0 and dc == 0:
                continue
            neighbour = pad[1 + dr : 1 + dr + grid.shape[0], 1 + dc : 1 + dc + grid.shape[1]]
            has_lower |= np.isfinite(neighbour) & (neighbour < centre)
    return np.isfinite(grid) & ~has_lower


# ── Flujo D8 y acumulación ──────────────────────────────────────────────────


def _flow_receivers(grid: FloatArray, cellsize: float) -> IntArray:
    """Índice plano del receptor D8 de cada celda, -1 = sin receptor.

    Sin receptor: nodata, celda en el borde sin vecino más bajo, mínimo
    local o llano. Gana el máximo ``(z_celda - z_vecino)/distancia``;
    empate exacto resuelto por el orden de ``_D8_OFFSETS``.
    """
    n_rows, n_cols = grid.shape
    pad = _padded_nan(grid)
    centre = pad[1:-1, 1:-1]
    index_pad = np.full((n_rows + 2, n_cols + 2), -1, dtype=np.int64)
    index_pad[1:-1, 1:-1] = np.arange(n_rows * n_cols, dtype=np.int64).reshape(n_rows, n_cols)

    receiver = np.full(grid.shape, -1, dtype=np.int64)
    best_slope = np.zeros(grid.shape, dtype=np.float64)
    for dr, dc in _D8_OFFSETS:
        neighbour = pad[1 + dr : 1 + dr + n_rows, 1 + dc : 1 + dc + n_cols]
        neighbour_idx = index_pad[1 + dr : 1 + dr + n_rows, 1 + dc : 1 + dc + n_cols]
        distance = math.hypot(dr, dc) * cellsize
        with np.errstate(invalid="ignore"):
            drop_slope = (centre - neighbour) / distance
        candidate = np.isfinite(neighbour) & np.isfinite(centre) & (drop_slope > best_slope)
        receiver[candidate] = neighbour_idx[candidate]
        best_slope[candidate] = drop_slope[candidate]
    return receiver.ravel()


def flow_accumulation(z: NDArray[np.float64], cellsize: float) -> FloatArray:
    """Celdas que drenan a cada celda (ella incluida), flujo D8 simple.

    Orden topológico: se procesa de mayor a menor elevación y cada celda
    suma su acumulación a su receptor D8. **Sin relleno de depresiones**:
    la acumulación se estanca en mínimos locales (aproximación declarada).
    NaN en nodata; mínimo 1.0 en toda celda válida.
    """
    grid = _validate_dem(z, cellsize)
    receivers = _flow_receivers(grid, cellsize)
    flat = grid.ravel()
    accumulation = np.where(np.isfinite(flat), 1.0, 0.0)
    valid_idx = np.flatnonzero(np.isfinite(flat))
    order = valid_idx[np.argsort(-flat[valid_idx], kind="stable")]
    for idx in order:
        receiver = int(receivers[idx])
        if receiver >= 0:
            accumulation[receiver] += accumulation[idx]
    out: FloatArray = accumulation.reshape(grid.shape)
    out[~np.isfinite(grid)] = np.nan
    return out


# ── TWI ─────────────────────────────────────────────────────────────────────


def topographic_wetness_index(z: NDArray[np.float64], cellsize: float, *, min_slope_tan: float = 1e-3) -> FloatArray:
    """TWI ``= ln(a / tan(beta))`` con el ``a`` aproximado de este módulo.

    ``a = acumulación_celdas * cellsize`` [m] (acumulación D8 por el área
    de celda, dividida por un ancho de contorno aproximado de una celda).
    ``tan(beta)`` se acota por abajo en ``min_slope_tan`` para que los
    llanos den un valor finito; ese suelo *es* el resultado en zonas
    planas, no un detalle numérico. NaN junto a nodata.
    """
    if not math.isfinite(min_slope_tan) or min_slope_tan <= 0:
        raise ValueError(f"min_slope_tan debe ser finito y > 0; recibido {min_slope_tan!r}")
    grid = _validate_dem(z, cellsize)
    slope = slope_horn(grid, cellsize)
    accumulation = flow_accumulation(grid, cellsize)
    specific_area = accumulation * cellsize
    used_slope = np.maximum(slope, min_slope_tan)
    twi: FloatArray = np.full(grid.shape, np.nan, dtype=np.float64)
    usable = np.isfinite(specific_area) & np.isfinite(used_slope) & (specific_area > 0)
    ratio: FloatArray = np.full(grid.shape, np.nan, dtype=np.float64)
    with np.errstate(invalid="ignore", divide="ignore"):
        np.divide(specific_area, used_slope, out=ratio, where=usable)
        np.log(ratio, out=twi, where=usable)
    return twi


# ── Red de drenaje, distancia y conectividad ────────────────────────────────


def drainage_mask(z: NDArray[np.float64], cellsize: float, *, threshold_cells: int) -> BoolArray:
    """Celdas de drenaje: acumulación D8 ``>= threshold_cells``.

    El umbral está en *celdas*: al agregar el DEM el mismo área física son
    menos celdas, así que ``threshold_cells`` debe reescalarse (≈ área /
    ``cellsize^2``) si se quiere la misma red física a otra resolución.
    """
    threshold = _validate_threshold_cells(threshold_cells)
    accumulation = flow_accumulation(z, cellsize)
    return np.isfinite(accumulation) & (accumulation >= threshold)


def distance_to_drainage(z: NDArray[np.float64], cellsize: float, *, threshold_cells: int) -> FloatArray:
    """Distancia euclidiana en metros a la celda de drenaje más cercana.

    0.0 en las propias celdas de drenaje. NaN en nodata y en *todas* las
    celdas si no existe ninguna celda de drenaje (distancia indefinida).
    """
    grid = _validate_dem(z, cellsize)
    mask = drainage_mask(grid, cellsize, threshold_cells=threshold_cells)
    if not bool(mask.any()):
        return np.full(grid.shape, np.nan, dtype=np.float64)
    distance: FloatArray = np.asarray(ndimage.distance_transform_edt(~mask, sampling=(cellsize, cellsize)), dtype=np.float64)
    distance[~np.isfinite(grid)] = np.nan
    return distance


def _connected_from_receivers(grid: FloatArray, receivers: IntArray) -> BoolArray:
    """True si siguiendo receptores D8 se alcanza el borde del ráster."""
    n_rows, n_cols = grid.shape
    state = np.full(n_rows * n_cols, -1, dtype=np.int8)  # -1 desconocido, 0 no, 1 sí
    rows = np.arange(n_rows * n_cols, dtype=np.int64) // n_cols
    cols = np.arange(n_rows * n_cols, dtype=np.int64) % n_cols
    on_edge = np.isfinite(grid.ravel()) & ((rows == 0) | (rows == n_rows - 1) | (cols == 0) | (cols == n_cols - 1))

    for start in range(n_rows * n_cols):
        if state[start] >= 0 or not np.isfinite(grid.ravel()[start]):
            continue
        path: list[int] = []
        current = start
        result = 0
        # D8 estricto (descenso > 0) no puede ciclar; el tope es solo guarda.
        while len(path) <= n_rows * n_cols:
            if state[current] >= 0:
                result = int(state[current])
                break
            path.append(current)
            if bool(on_edge[current]):
                result = 1
                break
            receiver = int(receivers[current])
            if receiver < 0:
                result = 0
                break
            current = receiver
        for idx in path:
            state[idx] = np.int8(result)
    out: BoolArray = (state.reshape(grid.shape) == 1) & np.isfinite(grid)
    return out


def downstream_reaches_edge(z: NDArray[np.float64], cellsize: float) -> BoolArray:
    """Máscara de conectividad simple: ¿el flujo D8 alcanza el borde?

    Las celdas del borde cuentan como alcanzadas (salida del ráster). Un
    mínimo interior o un llano sin receptor cuentan como no conectados.
    Nodata: False. Ver limitaciones en el docstring del módulo.
    """
    grid = _validate_dem(z, cellsize)
    return _connected_from_receivers(grid, _flow_receivers(grid, cellsize))


def drainage_connectivity_fraction(z: NDArray[np.float64], cellsize: float, *, threshold_cells: int) -> float:
    """Fracción de celdas de drenaje cuyo flujo alcanza el borde del ráster.

    Versión simple y declarada: binaria por celda (alcanza / no alcanza),
    sin ponderar por volumen ni tiempo de recorrido. Si no hay celdas de
    drenaje devuelve 0.0 (convención conservadora: nada alcanza nada).
    """
    grid = _validate_dem(z, cellsize)
    mask = drainage_mask(grid, cellsize, threshold_cells=threshold_cells)
    if not bool(mask.any()):
        return 0.0
    connected = downstream_reaches_edge(grid, cellsize)
    return float(bool(connected[mask].mean()))


def connectivity_fraction(z: NDArray[np.float64], cellsize: float, *, threshold_cells: int) -> float:
    """Alias descriptivo de :func:`drainage_connectivity_fraction`."""
    return drainage_connectivity_fraction(z, cellsize, threshold_cells=threshold_cells)


# ── Agregación por bloques (degradación de resolución) ──────────────────────


def block_average_dem(z: NDArray[np.float64], cellsize: float, factor: int) -> tuple[FloatArray, float]:
    """Promedia bloques ``factor x factor`` ignorando nodata; devuelve el DEM grueso.

    Recorta a múltiplos de ``factor`` (descarta la franja incompleta del
    borde) y devuelve ``cellsize * factor``. Un bloque todo-nodata da NaN.
    La media por bloque *conserva* el volumen superficial pero destruye
    la forma sub-bloque: eso es justo la degradación que el test explota.
    """
    if factor < 1:
        raise ValueError(f"factor debe ser >= 1; recibido {factor!r}")
    grid = _validate_dem(z, cellsize)
    if factor == 1:
        return grid, float(cellsize)
    n_rows = (grid.shape[0] // factor) * factor
    n_cols = (grid.shape[1] // factor) * factor
    if n_rows == 0 or n_cols == 0:
        raise ValueError(f"factor {factor} mayor que el DEM {grid.shape}")
    blocks = grid[:n_rows, :n_cols].reshape(n_rows // factor, factor, n_cols // factor, factor)
    valid = np.isfinite(blocks)
    counts = valid.sum(axis=(1, 3))
    sums = np.where(valid, blocks, 0.0).sum(axis=(1, 3))
    coarse: FloatArray = np.full(counts.shape, np.nan, dtype=np.float64)
    np.divide(sums, counts, out=coarse, where=counts > 0)
    return coarse, float(cellsize) * factor


# ── Clasificador de depresiones en 4 niveles ────────────────────────────────


class DepressionLevel(IntEnum):
    """Niveles anidados: topográfica → potencial → acumulación → hábitat-potencial.

    ``NONE`` no es un quinto nivel positivo: es «la celda no cumple ni el
    requisito de forma». Que todo nivel superior exija el anterior es
    parte del contrato (monotonía), no una observación empírica.
    """

    NONE = 0
    TOPOGRAPHIC_DEPRESSION = 1
    POTENTIAL_DEPRESSION = 2
    ACCUMULATION_DEPRESSION = 3
    HABITAT_POTENTIAL = 4


@dataclass(frozen=True)
class DepressionThresholds:
    """Umbrales del clasificador. Valores heurísticos **sin calibrar** en campo.

    Documentados aquí para que nadie confunda el defecto con física
    medida: hay que ajustarlos (o sustituirlos) con datos de persistencia
    de agua y presencia larvaria antes de usarlos para decidir.
    """

    #: Forma cóncava/convergente o mínimo local, con pendiente hasta aquí.
    topographic_max_slope_tan: float = 0.20
    #: Capacidad potencial: además, pendiente casi llana (tan≈0.05 ≈ 2.9°).
    potential_max_slope_tan: float = 0.05
    #: La curvatura debe estar por debajo de estos valores (0 = signo).
    max_profile_curvature_for_topographic: float = 0.0
    max_plan_curvature_for_topographic: float = 0.0
    #: Acumulación real: área aguas arriba mínima (m², invariante a resolución).
    min_upstream_area_m2: float = 20_000.0
    #: …y TWI mínimo para hablar de acumulación (no basta una celda plana aislada).
    min_twi: float = 7.0
    #: Hábitat-potencial exige además pendiente muy llana (tan 0.02 ≈ 1.1°)…
    habitat_max_slope_tan: float = 0.02
    #: …TWI más exigente…
    habitat_min_twi: float = 9.0
    #: …proximidad a la red de drenaje (suministro de agua plausible)…
    habitat_max_distance_to_drainage_m: float = 150.0
    #: …y resolución suficiente: por encima de este ``cellsize`` nunca se
    #: etiqueta hábitat-potencial (un charco de decenas de m no se resuelve
    #: a 240 m; degradar sin inventar certeza).
    habitat_max_cellsize_m: float = 90.0

    def __post_init__(self) -> None:
        non_negative = (
            "topographic_max_slope_tan",
            "potential_max_slope_tan",
            "habitat_max_slope_tan",
            "habitat_max_distance_to_drainage_m",
        )
        for name in non_negative:
            value = float(getattr(self, name))
            if not math.isfinite(value) or value < 0:
                raise ValueError(f"{name} debe ser finito y >= 0; recibido {value!r}")
        positive = ("min_upstream_area_m2", "habitat_max_cellsize_m")
        for name in positive:
            value = float(getattr(self, name))
            if not math.isfinite(value) or value <= 0:
                raise ValueError(f"{name} debe ser finito y > 0; recibido {value!r}")
        for name in ("max_profile_curvature_for_topographic", "max_plan_curvature_for_topographic", "min_twi", "habitat_min_twi"):
            value = float(getattr(self, name))
            if not math.isfinite(value):
                raise ValueError(f"{name} debe ser finito; recibido {value!r}")


@dataclass(frozen=True)
class TerrainDerived:
    """Todas las derivadas de un DEM, calculadas una sola vez por ``derive_terrain``."""

    slope_tan: FloatArray
    profile_curvature: FloatArray
    plan_curvature: FloatArray
    topographic_wetness_index: FloatArray
    flow_accumulation_cells: FloatArray
    drainage_mask: BoolArray
    distance_to_drainage_m: FloatArray
    connected_to_edge: BoolArray
    drainage_connectivity_fraction: float
    local_low_mask: BoolArray
    valid_mask: BoolArray
    cellsize: float

    @property
    def accumulation_area_m2(self) -> FloatArray:
        """Área aguas arriba en m² (``celdas * cellsize^2``); NaN permanece NaN."""
        area: FloatArray = self.flow_accumulation_cells * (self.cellsize**2)
        return area


def derive_terrain(
    z: NDArray[np.float64],
    cellsize: float,
    *,
    threshold_cells: int = 50,
    min_slope_tan_for_twi: float = 1e-3,
) -> TerrainDerived:
    """Calcula el paquete completo de derivadas de ``TerrainDerived``.

    ``threshold_cells`` define la red de drenaje (distancia y conectividad)
    en celdas: reescalarlo al cambiar de resolución (ver ``drainage_mask``).
    """
    threshold = _validate_threshold_cells(threshold_cells)
    grid = _validate_dem(z, cellsize)
    profile, plan = curvatures(grid, cellsize)
    accumulation = flow_accumulation(grid, cellsize)
    drain = drainage_mask(grid, cellsize, threshold_cells=threshold)
    connected = downstream_reaches_edge(grid, cellsize)
    fraction = float(bool(connected[drain].mean())) if bool(drain.any()) else 0.0
    return TerrainDerived(
        slope_tan=slope_horn(grid, cellsize),
        profile_curvature=profile,
        plan_curvature=plan,
        topographic_wetness_index=topographic_wetness_index(grid, cellsize, min_slope_tan=min_slope_tan_for_twi),
        flow_accumulation_cells=accumulation,
        drainage_mask=drain,
        distance_to_drainage_m=distance_to_drainage(grid, cellsize, threshold_cells=threshold),
        connected_to_edge=connected,
        drainage_connectivity_fraction=fraction,
        local_low_mask=local_low_mask(grid, cellsize),
        valid_mask=np.isfinite(grid),
        cellsize=float(cellsize),
    )


def classify_depressions(derived: TerrainDerived, thresholds: DepressionThresholds | None = None) -> NDArray[np.int8]:
    """Clasifica cada celda en un ``DepressionLevel`` (array int8 con sus códigos).

    Reglas anidadas (cada nivel exige el anterior; ver ``DepressionThresholds``):

    1. **Topográfica**: pendiente ≤ ``topographic_max_slope_tan`` y forma
       cóncava/convergente (curvatura de perfil o plan bajo su umbral) *o*
       mínimo local. Solo habla de la forma: una ladera cóncava seca es
       «topográfica» y nada más.
    2. **Potencial** (capacidad de retener si llegara agua): nivel anterior
       con pendiente ≤ ``potential_max_slope_tan``. Todavía no se ha mirado
       ninguna acumulación: capacidad ≠ ocurrencia.
    3. **Acumulación** (acumulación real según el D8): potencial con área
       aguas arriba ≥ ``min_upstream_area_m2`` y TWI ≥ ``min_twi``. Es la
       primera afirmación hidrológica, y hereda todas las limitaciones
       del D8 sin relleno.
    4. **Hábitat-potencial**: acumulación con pendiente ≤
       ``habitat_max_slope_tan``, TWI ≥ ``habitat_min_twi``, distancia a
       drenaje ≤ ``habitat_max_distance_to_drainage_m`` y
       ``cellsize ≤ habitat_max_cellsize_m``. Es *potencial*: sin lluvia,
       persistencia, suelo ni larvas observados. La guarda de resolución
       prohíbe esta etiqueta en DEMs gruesos aunque lo demás se cumpla.

    La conectividad al borde no es puerta de ningún nivel (ver módulo):
    una cubeta cerrada que no evacua es, precisamente, candidata a charco.
    Nodata y celdas con derivadas no finitas quedan en ``NONE`` salvo el
    mínimo local, que puede sostener el nivel 1 por sí solo.
    """
    limits = thresholds if thresholds is not None else DepressionThresholds()
    shape = derived.slope_tan.shape
    for name, array in (
        ("profile_curvature", derived.profile_curvature),
        ("plan_curvature", derived.plan_curvature),
        ("topographic_wetness_index", derived.topographic_wetness_index),
        ("flow_accumulation_cells", derived.flow_accumulation_cells),
        ("distance_to_drainage_m", derived.distance_to_drainage_m),
        ("local_low_mask", derived.local_low_mask),
        ("valid_mask", derived.valid_mask),
    ):
        if array.shape != shape:
            raise ValueError(f"{name} tiene shape {array.shape} y slope_tan {shape}")
    if not math.isfinite(derived.cellsize) or derived.cellsize <= 0:
        raise ValueError(f"cellsize del TerrainDerived inválido: {derived.cellsize!r}")

    slope = derived.slope_tan
    twi = derived.topographic_wetness_index
    valid = derived.valid_mask & np.isfinite(slope)
    concave_or_low = (
        (derived.profile_curvature < limits.max_profile_curvature_for_topographic)
        | (derived.plan_curvature < limits.max_plan_curvature_for_topographic)
        | derived.local_low_mask
    )
    topographic = valid & (slope <= limits.topographic_max_slope_tan) & concave_or_low
    potential = topographic & (slope <= limits.potential_max_slope_tan)
    accumulation = potential & (derived.accumulation_area_m2 >= limits.min_upstream_area_m2) & np.isfinite(twi) & (twi >= limits.min_twi)
    habitat = (
        accumulation
        & (slope <= limits.habitat_max_slope_tan)
        & (twi >= limits.habitat_min_twi)
        & (derived.distance_to_drainage_m <= limits.habitat_max_distance_to_drainage_m)
        & (derived.cellsize <= limits.habitat_max_cellsize_m)
    )

    levels: NDArray[np.int8] = np.zeros(shape, dtype=np.int8)
    levels[topographic] = np.int8(DepressionLevel.TOPOGRAPHIC_DEPRESSION)
    levels[potential] = np.int8(DepressionLevel.POTENTIAL_DEPRESSION)
    levels[accumulation] = np.int8(DepressionLevel.ACCUMULATION_DEPRESSION)
    levels[habitat] = np.int8(DepressionLevel.HABITAT_POTENTIAL)
    return levels


def classify_dem(
    z: NDArray[np.float64],
    cellsize: float,
    thresholds: DepressionThresholds | None = None,
    *,
    threshold_cells: int = 50,
) -> tuple[NDArray[np.int8], TerrainDerived]:
    """``derive_terrain`` + ``classify_depressions`` en una llamada."""
    derived = derive_terrain(z, cellsize, threshold_cells=threshold_cells)
    return classify_depressions(derived, thresholds), derived


# ── DEM sintético (demo y tests) ────────────────────────────────────────────


def synthetic_dem(*, seed: int = 42, n_rows: int = 64, n_cols: int = 64) -> FloatArray:
    """DEM **sintético** determinista: plano suave + cubeta + ruido suavizado.

    No pretende parecerse a ningún terreno real. Sirve para ejercitar las
    derivadas y el clasificador sin datos, y la demo lo etiqueta como
    sintético en su salida. Misma semilla ⇒ mismo DEM, bit a bit.
    """
    if n_rows < 8 or n_cols < 8:
        raise ValueError(f"se necesitan al menos 8x8 celdas; recibido {n_rows}x{n_cols}")
    rng = np.random.default_rng(seed)
    rows = np.arange(n_rows, dtype=np.float64)[:, None]
    cols = np.arange(n_cols, dtype=np.float64)[None, :]
    # Coordenadas en metros desde el centro (celda nominal de 30 m).
    east_m = (cols - (n_cols - 1) / 2.0) * 30.0
    south_m = (rows - (n_rows - 1) / 2.0) * 30.0
    centre_r, centre_c = (n_rows - 1) / 2.0, (n_cols - 1) / 2.0
    dist_cells = np.sqrt((rows - centre_r) ** 2 + (cols - centre_c) ** 2)

    dem: FloatArray = (
        150.0
        - 0.012 * east_m
        - 0.008 * south_m
        + 1.5 * np.sin(east_m / 400.0) * np.cos(south_m / 500.0)
        - 7.0 * np.exp(-((dist_cells / 9.0) ** 2))  # cubeta sintética central
    )
    noise = rng.normal(0.0, 0.35, size=(n_rows, n_cols))
    for _ in range(2):  # suavizado 3x3 simple: ruido de píxel sin romper la forma
        padded = _padded_edge(noise)
        noise = (
            padded[:-2, :-2]
            + padded[:-2, 1:-1]
            + padded[:-2, 2:]
            + padded[1:-1, :-2]
            + padded[1:-1, 1:-1]
            + padded[1:-1, 2:]
            + padded[2:, :-2]
            + padded[2:, 1:-1]
            + padded[2:, 2:]
        ) / 9.0
    result: FloatArray = np.asarray(dem + noise, dtype=np.float64)
    return result


def _level_counts(levels: NDArray[np.int8]) -> list[int]:
    counts = np.bincount(levels.ravel().astype(np.int64), minlength=len(DepressionLevel))
    return [int(counts[int(level)]) for level in DepressionLevel]


# ── Demo ────────────────────────────────────────────────────────────────────


def main(argv: Sequence[str] | None = None) -> int:
    """``--demo`` genera un DEM sintético (semilla fija) y clasifica sus celdas.

    Sin ``--demo`` no hay ruta real en este módulo: imprime el aviso y
    devuelve 2, para que una ejecución accidental no se confunda con un
    resultado sobre datos reales.
    """
    parser = argparse.ArgumentParser(
        prog="python -m mal_data_climate.features.terrain_derived",
        description="Derivadas topográficas y niveles de depresión (RES-001).",
    )
    parser.add_argument("--demo", action="store_true", help="ejecuta la demo con DEM sintético")
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--size", type=int, default=64, help="lado del DEM sintético (size x size)")
    parser.add_argument("--cellsize", type=float, default=30.0)
    parser.add_argument("--coarse-factor", type=int, default=8)
    args = parser.parse_args(argv)

    if not bool(args.demo):
        print("SYNTHETIC DEMO ONLY: este módulo no lee datos reales; ejecuta con --demo (DEM sintético etiquetado).")
        return 2

    seed = int(args.seed)
    size = int(args.size)
    cellsize = float(args.cellsize)
    factor = int(args.coarse_factor)
    if factor < 2:
        raise ValueError(f"--coarse-factor debe ser >= 2; recibido {factor}")

    labels = [level.name for level in DepressionLevel]
    dem = synthetic_dem(seed=seed, n_rows=size, n_cols=size)
    levels, derived = classify_dem(dem, cellsize)
    print(f"[SYNTHETIC] DEM sintético seed={seed} shape={dem.shape} cellsize={cellsize:g} m (no son datos reales)")
    print(
        f"[SYNTHETIC] derivadas: slope/TWI/acumulación finitos en "
        f"{int(np.isfinite(derived.topographic_wetness_index).sum())}/{derived.valid_mask.size} celdas válidas; "
        f"connectivity_fraction(drenaje→borde)={derived.drainage_connectivity_fraction:.3f}"
    )
    for name, count in zip(labels, _level_counts(levels), strict=True):
        print(f"[SYNTHETIC] nivel {name}: {count} celdas")

    coarse, coarse_cellsize = block_average_dem(dem, cellsize, factor)
    # Mismo área física de drenaje ⇒ umbral en celdas reescalado por 1/factor^2.
    coarse_threshold = max(1, math.ceil(50 / (factor * factor)))
    coarse_levels, coarse_derived = classify_dem(coarse, coarse_cellsize, threshold_cells=coarse_threshold)
    print(
        f"[SYNTHETIC] degradación x{factor}: shape={coarse.shape} cellsize={coarse_cellsize:g} m "
        f"(threshold_cells={coarse_threshold}); derivadas finitas: "
        f"slope {int(np.isfinite(coarse_derived.slope_tan).sum())}/{coarse.size}, "
        f"TWI {int(np.isfinite(coarse_derived.topographic_wetness_index).sum())}/{coarse.size}"
    )
    for name, count in zip(labels, _level_counts(coarse_levels), strict=True):
        print(f"[SYNTHETIC] degradado nivel {name}: {count} celdas")
    print("[SYNTHETIC] nota: HABITAT_POTENTIAL se suprime a resolución gruesa por guarda de cellsize; no es un criadero confirmado.")
    return 0


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
