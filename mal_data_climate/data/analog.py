"""Trayectorias Monte Carlo por anos-analog, no por celda independiente.

Una celda aislada no tiene memoria del ano que vive: si se remuestrea cada
celda por separado, un pixel puede caer en un ano de La Nina y su vecino en
uno de El Nino. El resultado tiene dos fallos encadenados:

1. Mapas incoherentes: el campo pierde la estructura espacial que ENSO mueve
   en bloques regionales.
2. Incertidumbre regional subestimada: al promediar celdas independientes, la
   varianza comun se cancela y el P10-P90 del agregado sale demasiado estrecho.

La solucion es muestrear **anos completos**: un miembro del ensemble es el
campo espacial entero de un ano historico (12 meses x lat x lon), elegido por
su similitud con la fase ENSO del ano objetivo. Todos los pixeles de un
miembro comparten el mismo ano, asi que la correlacion espacial se conserva y
la varianza regional no se cancela.

    from mal_data_climate.data.analog import (
        get_ensemble_stats,
        sample_analog_ensemble,
        select_analog_years,
    )

    anios = select_analog_years(20, target_year=2023, years=range(1981, 2025), ensos=oni)
    ensemble = sample_analog_ensemble(500, campos_anuales, years=range(1981, 2025), ensos=oni, target_year=2023)
    stats = get_ensemble_stats(ensemble, region_mask=mascara_ghana)

``campos_anuales`` tiene forma ``(n_anios, 12, lat, lon)`` o ``(n_anios,
n_celdas)``: la primera dimension es el ano, nunca la celda.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from typing import Any

import numpy as np

#: Umbral del ONI para declarar El Nino o La Nina (NOAA).
ONI_THRESHOLD = 0.5

#: Etiquetas de fase ENSO.
ENSO_EL_NINO = "el_nino"
ENSO_LA_NINA = "la_nina"
ENSO_NEUTRO = "neutro"

#: Penalizacion de una fase distinta a la del ano objetivo. Es mayor que
#: cualquier diferencia de ONI razonable: primero se agrupa por fase y despues
#: se ordena por cercania dentro de la fase.
_PHASE_PENALTY = 10.0


def enso_phase(oni: float) -> str:
    """Fase ENSO de un ONI medio: El Nino, La Nina o neutro."""
    if oni > ONI_THRESHOLD:
        return ENSO_EL_NINO
    if oni < -ONI_THRESHOLD:
        return ENSO_LA_NINA
    return ENSO_NEUTRO


def _annual_oni(ensos: Mapping[int, float | Sequence[float]]) -> dict[int, float]:
    """ONI anual medio por ano a partir de valores anuales o mensuales."""
    annual: dict[int, float] = {}
    for year, value in ensos.items():
        if isinstance(value, (int, float, np.integer, np.floating)):
            annual[int(year)] = float(value)
            continue
        monthly = np.asarray(list(value), dtype=float)
        monthly = monthly[np.isfinite(monthly)]
        if monthly.size:
            annual[int(year)] = float(monthly.mean())
    return annual


def _spread_years(candidates: Sequence[int], n_years: int) -> list[int]:
    """Anos repartidos por todo el registro (objetivo climatologico)."""
    positions = np.linspace(0, len(candidates) - 1, n_years)
    return [int(candidates[int(round(float(position)))]) for position in positions]


def select_analog_years(
    n_years: int,
    target_year: int | None = None,
    years: Sequence[int] | None = None,
    ensos: Mapping[int, float | Sequence[float]] | None = None,
) -> list[int]:
    """Anos historicos completos mas parecidos al ano objetivo.

    ``ensos`` admite un ONI anual (``{2023: 1.2}``) o los 12 valores mensuales
    (``{2023: [..] }``); se compara la media anual. La puntuacion de cada ano
    candidato es la penalizacion por fase distinta mas la desviacion absoluta
    de su ONI anual frente al del objetivo. Los anos se devuelven de mas a
    menos parecido.

    Sin ``target_year`` no hay fase a la que condicionar: se devuelven anos
    repartidos por todo el registro, que es el caso climatologico. Sin ``ensos``
    tampoco se puede condicionar: se aplica el mismo reparto.
    """
    if n_years <= 0:
        raise ValueError("n_years tiene que ser positivo")
    if years is None:
        if ensos is None:
            raise ValueError("hace falta years o ensos para conocer los anos candidatos")
        years = sorted(int(year) for year in ensos)

    candidates = sorted({int(year) for year in years})
    if not candidates:
        raise ValueError("no hay anos candidatos")
    if n_years >= len(candidates):
        return candidates
    if target_year is None or ensos is None:
        return _spread_years(candidates, n_years)

    annual = _annual_oni(ensos)
    if target_year not in annual:
        raise ValueError(f"el ano objetivo {target_year} no esta en la serie ENSO")
    target_oni = annual[target_year]
    target_phase = enso_phase(target_oni)

    scored: list[tuple[float, int]] = []
    for year in candidates:
        oni = annual.get(year)
        if oni is None:
            continue
        score = abs(oni - target_oni)
        if enso_phase(oni) != target_phase:
            score += _PHASE_PENALTY
        scored.append((score, year))
    if not scored:
        raise ValueError("ningun ano candidato tiene ONI")
    scored.sort()
    return [year for _, year in scored[:n_years]]


def sample_analog_ensemble(
    n_members: int,
    year_fields: np.ndarray,
    *,
    years: Sequence[int] | None = None,
    ensos: Mapping[int, float | Sequence[float]] | None = None,
    target_year: int | None = None,
    n_analog_years: int | None = None,
    seed: int | None = None,
) -> np.ndarray:
    """Muestrea ``n_members`` anos completos del historico.

    ``year_fields`` tiene el ano en el primer eje: ``(n_anios, 12, lat, lon)``
    o ``(n_anios, n_celdas)``. Cada miembro del resultado es uno de esos
    campos copiado entero, nunca una celda sorteada por separado. Si hay mas
    miembros que anos-analog se muestrea con reemplazo; si no, sin reemplazo.
    """
    if n_members <= 0:
        raise ValueError("n_members tiene que ser positivo")

    fields = np.asarray(year_fields)
    if fields.ndim < 2:
        raise ValueError("year_fields necesita el ano en el primer eje")

    if years is None:
        if ensos is None:
            year_list = list(range(fields.shape[0]))
        else:
            year_list = sorted(int(year) for year in ensos)
    else:
        year_list = [int(year) for year in years]
    if len(year_list) != fields.shape[0]:
        raise ValueError("years y year_fields tienen que tener el mismo numero de anos")

    n_select = n_analog_years if n_analog_years is not None else min(n_members, len(year_list))
    analogs = select_analog_years(n_select, target_year=target_year, years=year_list, ensos=ensos)

    position = {year: index for index, year in enumerate(year_list)}
    candidates = [position[year] for year in analogs]
    rng = np.random.default_rng(seed)
    replace = n_members > len(candidates)
    chosen = rng.choice(candidates, size=n_members, replace=replace)
    return fields[chosen].copy()


def compute_quantiles(
    ensemble: np.ndarray,
    percentiles: Sequence[float] = (10, 50, 90),
) -> np.ndarray:
    """Cuantiles por celda a lo largo de los miembros (eje 0)."""
    values = np.asarray(ensemble, dtype=float)
    if values.ndim < 2:
        raise ValueError("el ensemble necesita al menos 2 dimensiones (miembros, ...)")
    return np.asarray(np.percentile(values, list(percentiles), axis=0))


def _regional_series(ensemble: np.ndarray, region_mask: np.ndarray) -> np.ndarray:
    """Valor regional de cada miembro: media de las celdas de la region."""
    values = np.asarray(ensemble, dtype=float)
    mask = np.asarray(region_mask, dtype=bool)

    if values.ndim == 2:
        if mask.ndim == 2:
            mask = mask.ravel()
        if mask.ndim != 1 or mask.size != values.shape[1]:
            raise ValueError("la mascara no encaja con las celdas del ensemble")
        return values[:, mask].mean(axis=1)

    if values.ndim == 4:
        if mask.shape != values.shape[2:]:
            raise ValueError("la mascara no encaja con (lat, lon) del ensemble")
        flat = values.reshape(values.shape[0], values.shape[1], -1)
        return flat[:, :, mask.ravel()].mean(axis=2)

    raise ValueError("el ensemble debe ser (miembros, celdas) o (miembros, tiempo, lat, lon)")


def regional_quantiles(
    ensemble: np.ndarray,
    region_mask: np.ndarray,
    percentiles: Sequence[float] = (10, 50, 90),
) -> np.ndarray:
    """Cuantiles del agregado regional a lo largo de los miembros.

    Con un ensemble 2D devuelve un vector ``(n_percentiles,)``. Con uno 4D
    devuelve ``(n_percentiles, tiempo)``: el agregado regional de cada mes,
    no un unico valor anual.
    """
    series = _regional_series(ensemble, region_mask)
    return np.asarray(np.percentile(series, list(percentiles), axis=0))


def get_ensemble_stats(
    ensemble: np.ndarray,
    region_mask: np.ndarray | None = None,
) -> dict[str, Any]:
    """Resumen del ensemble: P10/P50/P90 y desviacion por celda y por region.

    Las claves ``p10``, ``p50``, ``p90`` y ``std`` tienen la forma espacial del
    ensemble (sin el eje de miembros). Si se pasa ``region_mask``, la clave
    ``regional`` anade esos mismos estadisticos para el agregado regional.
    """
    values = np.asarray(ensemble, dtype=float)
    quantiles = compute_quantiles(values, (10, 50, 90))
    stats: dict[str, Any] = {
        "p10": quantiles[0],
        "p50": quantiles[1],
        "p90": quantiles[2],
        "std": np.std(values, axis=0),
    }
    if region_mask is not None:
        regional = regional_quantiles(values, region_mask, (10, 50, 90))
        stats["regional"] = {
            "p10": regional[0],
            "p50": regional[1],
            "p90": regional[2],
            "std": np.std(_regional_series(values, region_mask), axis=0),
        }
    return stats
