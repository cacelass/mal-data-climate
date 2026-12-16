"""Sabores ENSO EP/CP e interacción con el Atlántico Niño (CLIMATE-020).

Seguir Cai et al. (2025), *Nature Reviews Earth & Environmental Sciences*
6:503-520 (DOI 10.1038/s43017-025-00705-7): el ONI agrupado mezcla dos
sabores de El Niño con impactos opuestos en África occidental —el tipo
**EP** (Pacifico oriental, Niño1+2 dominante) seca el Sahel unas
**−0.73 mm/d** en el compuesto del paper, frente a **−0.12 mm/d** del tipo
**CP** (Pacifico central, Niño4 dominante)—; la La Niña CP llega más húmeda
que la EP, y la co-ocurrencia El Niño + Atlantic Niña (ATL3 fría) amplifica
el dipolo seco en la costa de Guinea / húmedo en el Sahel. Si el telecondado
depende del sabor, un único coeficiente ONI es una media que no aplica a
ningún evento real: este módulo lo sustituye por (a) la clasificación
EP/CP del DJF previo al JJAS objetivo, (b) interacciones
ONI×ATL3 y ONI×CANI, y (c) coeficientes por sabor con encogimiento
(shrinkage) hacia el agrupado allí donde los eventos EP son pocos.

**Clasificación DJF (criterio operativo, fijado aquí):** para el año
objetivo ``Y``, el invierno previo es DJF = dic(Y−1), ene(Y), feb(Y).

- ``ONI_DJF`` es el valor ONI asignado a enero —la triada DJF en la
  convención de ``evaluation.real_data`` (mes central)—.
- ``gradiente_DJF = mean(Niño1+2_anom − Niño4_anom)`` sobre los tres meses
  (anomalías mensuales ERSSTv5 de CPC, base 1991-2020).
- Si ``ONI_DJF ≥ +0.5`` hay El Niño: sabor **EP** si ``gradiente > 0 °C``
  (el este se calienta más que el centro) y **CP** en caso contrario.
- Simétrico para La Niña (``ONI_DJF ≤ −0.5``): sabor EP si el este *enfría*
  más que el centro (``gradiente < 0``), CP en caso contrario; el estrato de
  evaluación sigue siendo «La Niña» (sin split por sabor, como pide la tarea).
- En medio, neutral (sin sabor).

El umbral de gradiente 0 °C es el signo del dipolo zonal este-oeste: es la
lectura más simple del criterio EP/CP publicado (qué cuenca domina el
calentamiento), no una constante ajustada a la lluvia de Ghana. Se declara
explícitamente para que nadie lo cite como «el umbral de Cai et al.».

**Fuente CPC real (verificada con sondas el 2026-12-15):**
``nino12.ascii.txt`` y ``nino4.ascii.txt`` bajo ``/data/indices/`` devuelven
**404** (ver ``CPC_NINO12_PROBE_URL``/``CPC_NINO4_PROBE_URL``); el fichero
público equivalente es ``ersst5.nino.mth.91-20.ascii`` (una fila por mes
desde 1950 con VALOR y ANOM de Niño1+2, Niño3, Niño4 y Niño3.4). De ahí se
leen las columnas ANOM de Niño1+2 (4.ª) y Niño4 (8.ª) — nunca el VALOR.

**Shrinkage (pooling parcial simple):** para cada sabor ``f`` ∈ {EP, CP} con
``n_f ≥ 3`` años de entrenamiento, el coeficiente de sabor
``β_f`` (OLS del subconjunto, diseño [ATL3, ONI]) se mezcla con el agrupado:

    β_f_shrunk = w·β_f + (1−w)·β_pooled,   w = n_f / (n_f + K),  K = 5 años

K=5 es el prior en unidades de «años»: con 5 eventos del sabor, el ajuste de
sabor pesa la mitad. Con ``n_f < 3`` no se ajusta nada (β = β_pooled): es la
situación del EP en el periodo útil (2016 y 2019 son los únicos EP, y en
ningún split del test hay ≥3 EP en entrenamiento antes del año predicho —
ver doc 25). La Niña y los neutrales siempre usan el coeficiente agrupado.

**Evaluación:** walk-forward expansivo **MJ→JJAS por bandas** (como
CLIMATE-018: climatología SST recomputada por split solo con años < Y,
lluvia CHIRPS real vía ``evaluation.real_data``, años con JJAS imputado
fuera del score), modelos incumbente ``ATL3+ONI`` agrupado,
``+ONI×ATL3``, ``+CANI+ONI×CANI`` y EP/CP encogido. ΔCRPSS vs el incumbente
por banda y CRPSS estratificado por fase/sabor del DJF previo, declarando
sin estimar los estratos con ``n_test < 3``. Ver
``docs/references/25-enso-flavors.md``.

    python -m mal_data_climate.ml.enso_flavors --demo   # sintética etiquetada
    python -m mal_data_climate.ml.enso_flavors --real   # observada, offline
"""

from __future__ import annotations

import argparse
import hashlib
import urllib.request
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path

import numpy as np

from mal_data_climate.evaluation.hindcast import crps_gaussian, crps_skill
from mal_data_climate.ml.eani_cani import compute_atlantic_nino_indices, default_oistt_path, load_oistt_monthly, seasonal_mean

# ---------------------------------------------------------------------------
# Constantes CPC y del criterio
# ---------------------------------------------------------------------------

#: URL real usada (sonda 200 OK): ERSSTv5 mensual CPC con Niño1+2 y Niño4.
CPC_ERSST5_URL = "https://www.cpc.ncep.noaa.gov/data/indices/ersst5.nino.mth.91-20.ascii"

#: URLs probadas y **descartadas**: devuelven 404 (sondas 2026-12-15). Se
#: conservan como constantes para que quede rastro ejecutable del error.
CPC_NINO12_PROBE_URL = "https://www.cpc.ncep.noaa.gov/data/indices/nino12.ascii.txt"
CPC_NINO4_PROBE_URL = "https://www.cpc.ncep.noaa.gov/data/indices/nino4.ascii.txt"

#: Nombre de fichero local por defecto (data/raw/enso/, fuera de git).
CPC_DEFAULT_FILENAME = "ersst5.nino.mth.91-20.ascii"

#: Umbral ONI del criterio clásico NOAA (el de ``enso_scenarios``).
ONI_THRESHOLD = 0.5

#: Umbral del gradiente zonal Niño1+2 − Niño4 (°C): el signo del dipolo.
GRADIENT_THRESHOLD = 0.0

#: Fuerza del prior de pooling, en «años»: w = n_f / (n_f + SHRINK_K_YEARS).
SHRINK_K_YEARS = 5.0

#: Mínimo de eventos de un sabor en entrenamiento para ajustar β_f.
MIN_FLAVOR_TRAIN_YEARS = 3

#: Mínimo de años de test para estimar un CRPSS por estrato.
MIN_STRATUM_TEST_YEARS = 3

#: Estratos de evaluación (DJF previo), en el orden del informe.
STRATA: tuple[str, ...] = ("el_nino_ep", "el_nino_cp", "la_nina", "neutral")

#: Modelos del walk-forward (predictores MJ → lluvia JJAS).
MODEL_NAMES: tuple[str, ...] = ("atl3_oni", "atl3_oni_oni_x_atl3", "atl3_oni_cani_oni_x_cani", "ep_cp_shrunk")

#: Referencia de los ΔCRPSS: el incumbente ATL3+ONI agrupado.
REFERENCE_MODEL = "atl3_oni"

_MJ_MONTHS: tuple[int, ...] = (5, 6)
_JJAS_MONTHS: tuple[int, ...] = (6, 7, 8, 9)
_DJF_MONTHS_FROM_TARGET: tuple[tuple[int, int], ...] = ((-1, 12), (0, 1), (0, 2))

_FLAVOR_STRATUM: dict[str, str] = {"EP": "el_nino_ep", "CP": "el_nino_cp"}


# ---------------------------------------------------------------------------
# Utilidades de validación (estilo de los módulos vecinos)
# ---------------------------------------------------------------------------


def sha256_file(path: Path | str) -> str:
    """SHA-256 de un fichero por bloques de 1 MiB (procedencia CPC/ONI)."""
    hasher = hashlib.sha256()
    with open(path, "rb") as handle:
        for chunk in iter(lambda: handle.read(1 << 20), b""):
            hasher.update(chunk)
    return hasher.hexdigest()


def _int_array(values: Sequence[int] | np.ndarray, *, name: str) -> np.ndarray:
    arr = np.asarray(values)
    if arr.ndim != 1:
        raise ValueError(f"{name} debe ser 1D, recibido shape {arr.shape}")
    as_float = arr.astype(float)
    if not np.all(np.isfinite(as_float)) or not np.all(as_float == np.round(as_float)):
        raise ValueError(f"{name} deben ser enteros finitos")
    return as_float.astype(np.int64)


def _float_array(values: Sequence[float] | np.ndarray, *, name: str) -> np.ndarray:
    arr = np.asarray(values, dtype=float)
    if arr.ndim != 1:
        raise ValueError(f"{name} debe ser 1D, recibido shape {arr.shape}")
    if not np.all(np.isfinite(arr)):
        raise ValueError(f"{name} contiene valores no finitos")
    return arr


def _validate_shrinkage_params(shrink_k: float, min_flavor_years: int) -> None:
    if not np.isfinite(shrink_k) or shrink_k <= 0:
        raise ValueError(f"shrink_k debe ser finito y > 0, recibido {shrink_k}")
    if min_flavor_years < 1:
        raise ValueError(f"min_flavor_years debe ser ≥ 1, recibido {min_flavor_years}")


# ---------------------------------------------------------------------------
# Serie CPC ERSSTv5: Niño1+2 y Niño4 mensuales (anomalías 1991-2020)
# ---------------------------------------------------------------------------


@dataclass(frozen=True, eq=False)
class ErsstNinoSeries:
    """Anomalías mensuales CPC de Niño1+2 y Niño4 (°C, base 1991-2020)."""

    years: np.ndarray
    months: np.ndarray
    nino12_anom: np.ndarray
    nino4_anom: np.ndarray


def parse_ersst_nino_text(text: str) -> ErsstNinoSeries:
    """Parsea el ``ersst5.nino.mth.91-20.ascii`` de CPC.

    Columnas: ``YR MON NINO1+2 VALOR ANOM NINO3 VALOR ANOM NINO4 VALOR ANOM
    NINO3.4 VALOR ANOM`` (10 tokens). Se leen las ANOM de Niño1+2 (token 4,
    índice 3) y Niño4 (token 8, índice 7). La cabecera (``YR …``) y las
    líneas en blanco se saltan; cualquier otra línea mal formada, mes fuera
    de [1, 12], valor no finito o mes duplicado lanza ValueError — el
    fichero es la procedencia del criterio y no se rellena en silencio.
    """
    keys: set[tuple[int, int]] = set()
    rows: list[tuple[int, int, float, float]] = []
    for line in text.splitlines():
        parts = line.split()
        if not parts or parts[0] == "YR":
            continue
        if len(parts) != 10:
            raise ValueError(f"línea CPC con {len(parts)} columnas (se esperaban 10): {line!r}")
        try:
            year = int(parts[0])
            month = int(parts[1])
            nino12_anom = float(parts[3])
            nino4_anom = float(parts[7])
        except (ValueError, IndexError) as exc:
            raise ValueError(f"línea CPC no numérica en las columnas de año/mes/anomalía: {line!r}") from exc
        if not (1 <= month <= 12):
            raise ValueError(f"mes CPC fuera de [1, 12]: {month} en {line!r}")
        if not (np.isfinite(nino12_anom) and np.isfinite(nino4_anom)):
            raise ValueError(f"anomalía CPC no finita en {line!r}")
        key = (year, month)
        if key in keys:
            raise ValueError(f"mes CPC duplicado: {year:04d}-{month:02d}")
        keys.add(key)
        rows.append((year, month, nino12_anom, nino4_anom))
    if not rows:
        raise ValueError("el texto CPC no contiene ninguna fila mensual parseable")
    arr_years = np.array([r[0] for r in rows], dtype=np.int64)
    arr_months = np.array([r[1] for r in rows], dtype=np.int64)
    return ErsstNinoSeries(
        years=arr_years,
        months=arr_months,
        nino12_anom=np.array([r[2] for r in rows], dtype=float),
        nino4_anom=np.array([r[3] for r in rows], dtype=float),
    )


def load_ersst_nino(path: Path | str) -> ErsstNinoSeries:
    """Lee el fichero ERSSTv5 de CPC descargado a ``data/raw/enso/``."""
    target = Path(path)
    if not target.is_file():
        raise FileNotFoundError(f"load_ersst_nino: no existe el fichero CPC: {target}")
    return parse_ersst_nino_text(target.read_text(encoding="utf-8", errors="replace"))


def download_cpc_nino_series(url: str = CPC_ERSST5_URL, out_path: Path | str | None = None) -> dict[str, object]:
    """Descarga el fichero ERSSTv5 de CPC tal cual y devuelve la procedencia.

    Mismo patrón que ``evaluation.real_data.download_cpc_oni``: guarda el
    crudo (no una CSV reescrita) y reporta URL, fecha UTC, sha256 del crudo,
    número de filas y rango. Las URLs ``nino12.ascii.txt``/``nino4.ascii.txt``
    NO deben pasarse aquí: devuelven 404 (ver constantes de sonda).
    """
    destination = Path(out_path) if out_path is not None else Path("data/raw/enso") / CPC_DEFAULT_FILENAME
    with urllib.request.urlopen(url, timeout=60) as response:  # noqa: S310 - URL NOAA publica fijada por el contrato
        raw = response.read()
    text = raw.decode("utf-8", errors="replace")
    series = parse_ersst_nino_text(text)
    destination.parent.mkdir(parents=True, exist_ok=True)
    destination.write_bytes(raw)
    year_month = [(int(y), int(m)) for y, m in zip(series.years.tolist(), series.months.tolist(), strict=True)]
    first_year, first_month = min(year_month)
    last_year, last_month = max(year_month)
    return {
        "url": url,
        "product": "NOAA CPC ERSSTv5 monthly Nino indices (ersst5.nino.mth.91-20.ascii), anomalies vs 1991-2020",
        "retrieved_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "path": str(destination),
        "sha256": hashlib.sha256(raw).hexdigest(),
        "n_rows": int(len(year_month)),
        "date_min": f"{first_year:04d}-{first_month:02d}",
        "date_max": f"{last_year:04d}-{last_month:02d}",
        "probe_urls_404": [CPC_NINO12_PROBE_URL, CPC_NINO4_PROBE_URL],
    }


# ---------------------------------------------------------------------------
# Clasificación EP/CP del DJF previo
# ---------------------------------------------------------------------------


def classify_djf(
    oni_djf: float,
    gradient_djf: float,
    *,
    oni_threshold: float = ONI_THRESHOLD,
    gradient_threshold: float = GRADIENT_THRESHOLD,
) -> tuple[str, str | None]:
    """Estrato y sabor de un invierno DJF desde su ONI y su gradiente zonal.

    Devuelve ``(estrato, sabor)`` con estrato en :data:`STRATA` y sabor
    ``"EP"``/``"CP"`` (``None`` en neutral). EP si el signo del gradiente
    Niño1+2−Niño4 coincide con el del ONI y supera ``gradient_threshold`` en
    valor absoluto —signo del dipolo para El Niño y su simétrico para La
    Niña—; CP en caso contrario. Con el umbral por defecto (0 °C) el empate
    exacto a 0 cae en CP por convención documentada.
    """
    if not (np.isfinite(oni_djf) and np.isfinite(gradient_djf)):
        raise ValueError(f"oni_djf/gradient_djf no finitos: ({oni_djf!r}, {gradient_djf!r})")
    if not np.isfinite(oni_threshold) or oni_threshold <= 0:
        raise ValueError(f"oni_threshold debe ser finito y > 0, recibido {oni_threshold}")
    if not np.isfinite(gradient_threshold) or gradient_threshold < 0:
        raise ValueError(f"gradient_threshold debe ser finito y ≥ 0, recibido {gradient_threshold}")
    if oni_djf >= oni_threshold:
        flavor = "EP" if gradient_djf > gradient_threshold else "CP"
        return _FLAVOR_STRATUM[flavor], flavor
    if oni_djf <= -oni_threshold:
        flavor = "EP" if gradient_djf < -gradient_threshold else "CP"
        return "la_nina", flavor
    return "neutral", None


@dataclass(frozen=True)
class WinterClassification:
    """Clasificación de un invierno DJF previo a un año objetivo ``Y``."""

    target_year: int
    oni_djf: float
    nino12_djf: float
    nino4_djf: float
    gradient_djf: float
    stratum: str
    flavor: str | None


def compute_djf_classifications(
    target_years: Sequence[int],
    *,
    years: Sequence[int] | np.ndarray,
    months: Sequence[int] | np.ndarray,
    nino12_anom: Sequence[float] | np.ndarray,
    nino4_anom: Sequence[float] | np.ndarray,
    oni_monthly: Sequence[float] | np.ndarray,
    oni_threshold: float = ONI_THRESHOLD,
    gradient_threshold: float = GRADIENT_THRESHOLD,
) -> list[WinterClassification]:
    """Clasifica el DJF previo de cada año objetivo desde series mensuales.

    Las cuatro series mensuales deben venir alineadas (misma longitud, sin
    meses duplicados). ``ONI_DJF`` es el valor de enero (triada DJF, mes
    central en la convención de ``evaluation.real_data``);
    Niño1+2/Niño4/gradiente son medias dic(Y−1)–feb(Y). Un DJF incompleto
    lanza ValueError con el año: un invierno sin clasificar no se imputa.
    """
    y_arr = _int_array(years, name="years")
    m_arr = _int_array(months, name="months")
    n12 = _float_array(nino12_anom, name="nino12_anom")
    n4 = _float_array(nino4_anom, name="nino4_anom")
    oni = _float_array(oni_monthly, name="oni_monthly")
    if not (n12.size == n4.size == oni.size == y_arr.size == m_arr.size):
        raise ValueError(
            f"las series mensuales deben tener la misma longitud, recibido years={y_arr.size} months={m_arr.size} "
            f"nino12={n12.size} nino4={n4.size} oni={oni.size}"
        )
    if m_arr.size and (int(m_arr.min()) < 1 or int(m_arr.max()) > 12):
        raise ValueError("months deben estar en [1, 12]")
    lookup: dict[tuple[int, int], tuple[float, float, float]] = {}
    for idx in range(y_arr.size):
        key = (int(y_arr[idx]), int(m_arr[idx]))
        if key in lookup:
            raise ValueError(f"mes duplicado en las series mensuales: {key[0]:04d}-{key[1]:02d}")
        lookup[key] = (float(n12[idx]), float(n4[idx]), float(oni[idx]))
    targets = _int_array(np.asarray(list(target_years)), name="target_years")
    results: list[WinterClassification] = []
    for target in targets.tolist():
        year = int(target)
        keys = [(year + dy, month) for dy, month in _DJF_MONTHS_FROM_TARGET]
        missing = [f"{ky:04d}-{km:02d}" for ky, km in keys if (ky, km) not in lookup]
        if missing:
            raise ValueError(f"DJF incompleto para el año objetivo {year}: faltan {missing}")
        nino12_djf = float(np.mean([lookup[key][0] for key in keys]))
        nino4_djf = float(np.mean([lookup[key][1] for key in keys]))
        oni_djf = lookup[(year, 1)][2]
        gradient = nino12_djf - nino4_djf
        stratum, flavor = classify_djf(oni_djf, gradient, oni_threshold=oni_threshold, gradient_threshold=gradient_threshold)
        results.append(
            WinterClassification(
                target_year=year,
                oni_djf=float(oni_djf),
                nino12_djf=nino12_djf,
                nino4_djf=nino4_djf,
                gradient_djf=float(gradient),
                stratum=stratum,
                flavor=flavor,
            )
        )
    return results


# ---------------------------------------------------------------------------
# Shrinkage (pooling parcial) y OLS gaussiano
# ---------------------------------------------------------------------------


def shrink_coefficients(
    beta_pooled: Sequence[float] | np.ndarray,
    beta_flavor: Sequence[float] | np.ndarray,
    n_flavor: int,
    *,
    shrink_k: float = SHRINK_K_YEARS,
) -> np.ndarray:
    """Mezcla ``w·β_sabor + (1−w)·β_agrupado`` con ``w = n/(n+K)``.

    ``K`` (``shrink_k``, en años) es la fuerza del prior agrupado: con
    ``n=K`` el coeficiente de sabor pesa la mitad; con ``n=0`` se devuelve el
    agrupado puro. Función pura: mismos inputs → mismo vector.
    """
    pooled = _float_array(beta_pooled, name="beta_pooled")
    flavor = _float_array(beta_flavor, name="beta_flavor")
    if pooled.shape != flavor.shape:
        raise ValueError(f"beta_pooled y beta_flavor deben tener la misma forma, recibido {pooled.shape} y {flavor.shape}")
    if n_flavor < 0:
        raise ValueError(f"n_flavor debe ser ≥ 0, recibido {n_flavor}")
    if not np.isfinite(shrink_k) or shrink_k <= 0:
        raise ValueError(f"shrink_k debe ser finito y > 0, recibido {shrink_k}")
    weight = float(n_flavor) / (float(n_flavor) + float(shrink_k))
    return weight * flavor + (1.0 - weight) * pooled


def _ols_coef(x_train: np.ndarray, y_train: np.ndarray) -> np.ndarray:
    design = np.column_stack([np.ones(x_train.shape[0]), x_train])
    coef, *_ = np.linalg.lstsq(design, y_train, rcond=None)
    result: np.ndarray = np.asarray(coef, dtype=float)
    return result


def _predict_with_coef(coef: np.ndarray, x_row: np.ndarray) -> float:
    return float(np.concatenate([[1.0], np.asarray(x_row, dtype=float)]) @ coef)


def _residual_sigma(y_train: np.ndarray, y_hat: np.ndarray, n_params: int) -> float:
    resid = y_train - y_hat
    denom = max(int(y_train.size) - int(n_params), 1)
    sigma = float(np.sqrt(np.sum(resid**2) / denom))
    if not np.isfinite(sigma) or sigma <= 0.0:
        sigma = float(np.std(y_train, ddof=1)) if y_train.size > 1 else 0.0
    return sigma


def _fit_predict_standard(x_train: np.ndarray, y_train: np.ndarray, x_test: np.ndarray) -> tuple[float, float]:
    coef = _ols_coef(x_train, y_train)
    design = np.column_stack([np.ones(x_train.shape[0]), x_train])
    sigma = _residual_sigma(y_train, design @ coef, int(coef.size))
    return _predict_with_coef(coef, x_test), sigma


def _ep_cp_predict(
    x_train: np.ndarray,
    y_train: np.ndarray,
    x_test: np.ndarray,
    train_strata: Sequence[str],
    test_stratum: str,
    *,
    shrink_k: float,
    min_flavor_years: int,
) -> tuple[float, float, bool]:
    """Predicción EP/CP con shrinkage; devuelve (mu, sigma, aplicado).

    Diseño base [ATL3, ONI] (el del incumbente). Se ajusta el agrupado y,
    para EP y CP por separado, un OLS de sabor solo si hay
    ``≥ min_flavor_years`` años de ese sabor en entrenamiento; cada β de
    sabor se encoge hacia el agrupado con peso ``n/(n+K)``. El año de test
    usa su β encogido si es El Niño EP/CP con ajuste de sabor disponible;
    La Niña/neutral (y cualquier sabor sin datos) usan el agrupado. σ sale
    de los residuos de entrenamiento del propio modelo de sabor.
    """
    _validate_shrinkage_params(shrink_k, min_flavor_years)
    strata_arr = np.array([str(s) for s in train_strata])
    if strata_arr.size != y_train.size:
        raise ValueError("train_strata debe tener la longitud de y_train")
    pooled = _ols_coef(x_train, y_train)
    coef_by_stratum: dict[str, np.ndarray] = {}
    for stratum in ("el_nino_ep", "el_nino_cp"):
        sel = strata_arr == stratum
        n_flavor = int(sel.sum())
        if n_flavor >= min_flavor_years:
            flavor_coef = _ols_coef(x_train[sel], y_train[sel])
            coef_by_stratum[stratum] = shrink_coefficients(pooled, flavor_coef, n_flavor, shrink_k=shrink_k)
    design = np.column_stack([np.ones(x_train.shape[0]), x_train])
    coef_rows = np.array([coef_by_stratum.get(str(s), pooled) for s in strata_arr.tolist()])
    y_hat = np.sum(design * coef_rows, axis=1)
    sigma = _residual_sigma(y_train, y_hat, int(pooled.size))
    test_coef = coef_by_stratum.get(test_stratum)
    if test_coef is None:
        return _predict_with_coef(pooled, x_test), sigma, False
    return _predict_with_coef(test_coef, x_test), sigma, True


def _design_row(model: str, atl3: float, oni: float, cani: float) -> np.ndarray:
    if model == "atl3_oni":
        return np.array([atl3, oni], dtype=float)
    if model == "atl3_oni_oni_x_atl3":
        return np.array([atl3, oni, oni * atl3], dtype=float)
    if model == "atl3_oni_cani_oni_x_cani":
        return np.array([atl3, oni, cani, oni * cani], dtype=float)
    if model == "ep_cp_shrunk":
        return np.array([atl3, oni], dtype=float)
    raise ValueError(f"modelo desconocido: {model!r} (válidos: {list(MODEL_NAMES)})")


def _design_matrix(model: str, atl3: np.ndarray, oni: np.ndarray, cani: np.ndarray) -> np.ndarray:
    if model == "atl3_oni":
        return np.column_stack([atl3, oni])
    if model == "atl3_oni_oni_x_atl3":
        return np.column_stack([atl3, oni, oni * atl3])
    if model == "atl3_oni_cani_oni_x_cani":
        return np.column_stack([atl3, oni, cani, oni * cani])
    if model == "ep_cp_shrunk":
        return np.column_stack([atl3, oni])
    raise ValueError(f"modelo desconocido: {model!r} (válidos: {list(MODEL_NAMES)})")


# ---------------------------------------------------------------------------
# CRPSS estratificado por fase/sabor
# ---------------------------------------------------------------------------


def stratified_crpps(
    test_strata: Sequence[str],
    crps_by_model: Mapping[str, np.ndarray],
    crps_climatology_by_year: np.ndarray,
    *,
    min_years: int = MIN_STRATUM_TEST_YEARS,
) -> tuple[dict[str, dict[str, float | None]], dict[str, int]]:
    """CRPSS por estrato DJF: ``1 − mean CRPS modelo / mean CRPS clima``.

    Un estrato con ``n < min_years`` años de test queda **sin estimar**
    (``None``): con 1-2 años el cociente es ruido con aspecto de número, y
    la tarea pide declararlo en vez de estimarlo. Devuelve
    ``(tabla estrato→modelo→CRPSS|None, conteos por estrato)``.
    """
    if min_years < 1:
        raise ValueError(f"min_years debe ser ≥ 1, recibido {min_years}")
    clim = _float_array(crps_climatology_by_year, name="crps_climatology_by_year")
    labels = [str(s) for s in test_strata]
    if len(labels) != clim.size:
        raise ValueError(f"test_strata ({len(labels)}) y crps_climatology ({clim.size}) deben tener la misma longitud")
    unknown = sorted({label for label in labels if label not in STRATA})
    if unknown:
        raise ValueError(f"estratos desconocidos: {unknown} (válidos: {list(STRATA)})")
    model_arrays: dict[str, np.ndarray] = {}
    for name, values in crps_by_model.items():
        arr = _float_array(values, name=f"crps[{name}]")
        if arr.size != clim.size:
            raise ValueError(f"crps del modelo {name!r} debe tener longitud {clim.size}, recibido {arr.size}")
        model_arrays[str(name)] = arr
    counts: dict[str, int] = {}
    table: dict[str, dict[str, float | None]] = {}
    label_arr = np.array(labels)
    for stratum in STRATA:
        sel = label_arr == stratum
        n_stratum = int(sel.sum())
        counts[stratum] = n_stratum
        if n_stratum < min_years:
            table[stratum] = {name: None for name in model_arrays}
        else:
            mean_clim = float(np.mean(clim[sel]))
            table[stratum] = {name: float(crps_skill(float(np.mean(arr[sel])), mean_clim)) for name, arr in model_arrays.items()}
    return table, counts


# ---------------------------------------------------------------------------
# Walk-forward (genérico, predictores anuales ya calculados)
# ---------------------------------------------------------------------------


@dataclass(frozen=True, eq=False)
class FlavorWalkForwardResult:
    """CRPS walk-forward expansivo MJ→JJAS para los modelos de sabor.

    ``years``/``strata`` cubren todos los años utilizables (entrenamiento +
    test); ``test_years``/``test_strata`` solo los de test. ``crpss_by_stratum``
    es ``None`` en los estratos con ``n_test < MIN_STRATUM_TEST_YEARS``
    (declarados sin estimar). ``ep_cp_applied_by_year`` marca los años de
    test en los que el modelo de sabor usó de verdad un coeficiente EP/CP
    encogido (no el agrupado).
    """

    years: np.ndarray
    strata: tuple[str, ...]
    test_years: np.ndarray
    test_strata: tuple[str, ...]
    observations: np.ndarray
    model_names: tuple[str, ...]
    reference_model: str
    mu_by_model: dict[str, np.ndarray]
    crps_by_model: dict[str, np.ndarray]
    crps_climatology_by_year: np.ndarray
    crps_climatology: float
    crps_by_model_mean: dict[str, float]
    crpss_by_model: dict[str, float]
    delta_crpps_vs_reference: dict[str, float]
    crpss_by_stratum: dict[str, dict[str, float | None]]
    n_by_stratum: dict[str, int]
    ep_cp_applied_by_year: np.ndarray


def _build_result(
    years: np.ndarray,
    strata: tuple[str, ...],
    test_years: np.ndarray,
    test_strata: tuple[str, ...],
    observations: np.ndarray,
    mu_by_model: dict[str, np.ndarray],
    crps_by_model: dict[str, np.ndarray],
    crps_clim: np.ndarray,
    ep_cp_applied: np.ndarray,
) -> FlavorWalkForwardResult:
    if crps_clim.size == 0:
        raise ValueError("sin años de test: no hay CRPS que agregar")
    mean_clim = float(np.mean(crps_clim))
    means = {name: float(np.mean(values)) for name, values in crps_by_model.items()}
    crpss = {name: float(crps_skill(means[name], mean_clim)) for name in crps_by_model}
    delta = {name: float(crpss[name] - crpss[REFERENCE_MODEL]) for name in crps_by_model}
    table, counts = stratified_crpps(test_strata, crps_by_model, crps_clim, min_years=MIN_STRATUM_TEST_YEARS)
    return FlavorWalkForwardResult(
        years=np.asarray(years),
        strata=tuple(strata),
        test_years=np.asarray(test_years),
        test_strata=tuple(test_strata),
        observations=np.asarray(observations, dtype=float),
        model_names=tuple(mu_by_model.keys()),
        reference_model=REFERENCE_MODEL,
        mu_by_model=mu_by_model,
        crps_by_model=crps_by_model,
        crps_climatology_by_year=np.asarray(crps_clim, dtype=float),
        crps_climatology=mean_clim,
        crps_by_model_mean=means,
        crpss_by_model=crpss,
        delta_crpps_vs_reference=delta,
        crpss_by_stratum=table,
        n_by_stratum=counts,
        ep_cp_applied_by_year=np.asarray(ep_cp_applied, dtype=bool),
    )


def _validate_annual_flavor(
    years: np.ndarray,
    target: np.ndarray,
    atl3: np.ndarray,
    cani: np.ndarray,
    oni: np.ndarray,
    strata: Sequence[str],
    min_train_years: int,
) -> tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray, np.ndarray, tuple[str, ...]]:
    y_arr = _int_array(years, name="years")
    if y_arr.size < 2 or np.any(np.diff(y_arr) <= 0):
        raise ValueError("years debe ser estrictamente creciente")
    if min_train_years < 6:
        raise ValueError(f"min_train_years debe ser ≥ 6 (5 parámetros + margen), recibido {min_train_years}")
    if min_train_years >= y_arr.size:
        raise ValueError(f"min_train_years ({min_train_years}) debe ser < n años ({y_arr.size})")
    labels = tuple(str(s) for s in strata)
    if len(labels) != y_arr.size:
        raise ValueError(f"strata debe tener longitud {y_arr.size}, recibido {len(labels)}")
    unknown = sorted({label for label in labels if label not in STRATA})
    if unknown:
        raise ValueError(f"estratos desconocidos: {unknown} (válidos: {list(STRATA)})")
    cols = {
        "target": _float_array(target, name="target"),
        "atl3_mj": _float_array(atl3, name="atl3_mj"),
        "cani_mj": _float_array(cani, name="cani_mj"),
        "oni_mj": _float_array(oni, name="oni_mj"),
    }
    for name, arr in cols.items():
        if arr.size != y_arr.size:
            raise ValueError(f"{name} debe tener longitud {y_arr.size}, recibido {arr.size}")
    return y_arr, cols["target"], cols["atl3_mj"], cols["cani_mj"], cols["oni_mj"], labels


def evaluate_flavor_walk_forward(
    years: np.ndarray,
    target: np.ndarray,
    atl3_mj: np.ndarray,
    cani_mj: np.ndarray,
    oni_mj: np.ndarray,
    strata: Sequence[str],
    *,
    min_train_years: int = 8,
    shrink_k: float = SHRINK_K_YEARS,
    min_flavor_years: int = MIN_FLAVOR_TRAIN_YEARS,
) -> FlavorWalkForwardResult:
    """Walk-forward expansivo anual con los cuatro modelos de sabor.

    Para cada año de test Y se ajusta solo con años < Y: los tres modelos
    estándar por OLS gaussiano sobre su diseño MJ, y ``ep_cp_shrunk`` con
    coeficientes EP/CP encogidos hacia el agrupado (ver :func:`_ep_cp_predict`).
    La climatología es N(media, desv.) de entrenamiento; el CRPS es el
    gaussiano cerrado de ``evaluation.hindcast``. Ojo (fuga): los
    predictores deben llegar calculados sin futuro; para el camino con
    climatología SST expansiva por split usar
    :func:`evaluate_observed_flavor_walk_forward`.
    """
    _validate_shrinkage_params(shrink_k, min_flavor_years)
    y_arr, y_target, atl3_arr, cani_arr, oni_arr, labels = _validate_annual_flavor(
        years, target, atl3_mj, cani_mj, oni_mj, strata, min_train_years
    )
    designs = {model: _design_matrix(model, atl3_arr, oni_arr, cani_arr) for model in MODEL_NAMES}
    n_test = int(y_arr.size - min_train_years)
    obs = np.empty(n_test)
    mu_by: dict[str, np.ndarray] = {name: np.empty(n_test) for name in MODEL_NAMES}
    crps_by: dict[str, np.ndarray] = {name: np.empty(n_test) for name in MODEL_NAMES}
    crps_c = np.empty(n_test)
    applied = np.zeros(n_test, dtype=bool)
    for row, test_idx in enumerate(range(min_train_years, int(y_arr.size))):
        y_train = y_target[:test_idx]
        obs[row] = y_target[test_idx]
        test_stratum = labels[test_idx]
        for model in MODEL_NAMES:
            design_all = designs[model]
            if model == "ep_cp_shrunk":
                mu, sigma, was_applied = _ep_cp_predict(
                    design_all[:test_idx], y_train, design_all[test_idx], labels[:test_idx], test_stratum,
                    shrink_k=shrink_k, min_flavor_years=min_flavor_years,
                )
                applied[row] = was_applied
            else:
                mu, sigma = _fit_predict_standard(design_all[:test_idx], y_train, design_all[test_idx])
            mu_by[model][row] = mu
            crps_by[model][row] = crps_gaussian(float(obs[row]), mu, sigma)
        clim_mu = float(np.mean(y_train))
        clim_sigma = float(np.std(y_train, ddof=1)) if y_train.size > 1 else 0.0
        crps_c[row] = crps_gaussian(float(obs[row]), clim_mu, clim_sigma)
    return _build_result(
        y_arr, labels, y_arr[min_train_years:], labels[min_train_years:], obs, mu_by, crps_by, crps_c, applied
    )


# ---------------------------------------------------------------------------
# Walk-forward observado: SST OISST real + CHIRPS por bandas + CPC/ONI reales
# ---------------------------------------------------------------------------


def _validate_coords(
    latitudes: Sequence[float] | np.ndarray,
    longitudes: Sequence[float] | np.ndarray,
    *,
    n_lat: int,
    n_lon: int,
) -> tuple[np.ndarray, np.ndarray]:
    lats = np.asarray(latitudes, dtype=float)
    lons = np.asarray(longitudes, dtype=float)
    if lats.ndim != 1 or lons.ndim != 1:
        raise ValueError(f"latitudes/longitudes deben ser 1D, recibido {lats.shape} y {lons.shape}")
    if lats.size != n_lat or lons.size != n_lon:
        raise ValueError(f"coordenadas no coinciden con el campo: {lats.size} lats / {lons.size} lons vs {(n_lat, n_lon)}")
    if not (np.all(np.isfinite(lats)) and np.all(np.isfinite(lons))):
        raise ValueError("latitudes/longitudes contienen valores no finitos")
    return lats, lons


def evaluate_observed_flavor_walk_forward(
    sst: np.ndarray,
    latitudes: Sequence[float] | np.ndarray,
    longitudes: Sequence[float] | np.ndarray,
    sst_months: Sequence[int] | np.ndarray,
    sst_years: Sequence[int] | np.ndarray,
    oni_monthly: np.ndarray,
    nino12_monthly: np.ndarray,
    nino4_monthly: np.ndarray,
    precip_by_band: Mapping[str, np.ndarray],
    precip_months: Sequence[int] | np.ndarray,
    precip_years: Sequence[int] | np.ndarray,
    precip_imputed_by_band: Mapping[str, np.ndarray] | None = None,
    *,
    min_train_years: int = 8,
    shrink_k: float = SHRINK_K_YEARS,
    min_flavor_years: int = MIN_FLAVOR_TRAIN_YEARS,
) -> dict[str, FlavorWalkForwardResult]:
    """Walk-forward JJAS observado por banda, sin fuga de climatología SST.

    Idéntico protocolo a CLIMATE-018 (``eani_cani.evaluate_observed_walk_forward``):
    en cada split la climatología SST se estima solo con años < Y y los
    predictores MJ (ATL3/CANI de ``eani_cani``) salen de ahí; el ONI entra
    crudo alineado por ``evaluation.real_data.align_enso``. Añade: Niño1+2 y
    Niño4 mensuales alineados con la SST (para el gradiente DJF, también
    mensual y sin climatología propia que recomputar —es un producto CPC ya
    en anomalías—) y los modelos de sabor de :data:`MODEL_NAMES`. Se excluyen
    del *score* los años cuyo JJAS tenga algún mes imputado (LOCF de la
    caché CHIRPS). Los estratos DJF se calculan una vez por año objetivo:
    el DJF previo es estrictamente anterior a los predictores MJ del mismo
    año, así que no hay fuga respecto al objetivo JJAS.
    """
    _validate_shrinkage_params(shrink_k, min_flavor_years)
    if min_train_years < 6:
        raise ValueError(f"min_train_years debe ser ≥ 6, recibido {min_train_years}")
    arr = np.asarray(sst, dtype=float)
    if arr.ndim != 3:
        raise ValueError(f"sst debe ser 3D (tiempo, lat, lon), recibido shape {arr.shape}")
    if np.any(np.isinf(arr)):
        raise ValueError("el campo SST contiene infinitos")
    lats, lons = _validate_coords(latitudes, longitudes, n_lat=arr.shape[1], n_lon=arr.shape[2])
    sm = _int_array(sst_months, name="sst_months")
    sy = _int_array(sst_years, name="sst_years")
    if sm.size != arr.shape[0] or sy.size != arr.shape[0]:
        raise ValueError(f"sst_months/sst_years deben tener longitud {arr.shape[0]}")
    if sm.size and (int(sm.min()) < 1 or int(sm.max()) > 12):
        raise ValueError("sst_months deben estar en [1, 12]")
    oni = _float_array(oni_monthly, name="oni_monthly")
    nino12 = _float_array(nino12_monthly, name="nino12_monthly")
    nino4 = _float_array(nino4_monthly, name="nino4_monthly")
    for name, series in (("oni_monthly", oni), ("nino12_monthly", nino12), ("nino4_monthly", nino4)):
        if series.ndim != 1 or series.size != arr.shape[0]:
            raise ValueError(f"{name} debe ser 1D alineado con la SST ({arr.shape[0]} meses), recibido shape {series.shape}")
    if not precip_by_band:
        raise ValueError("precip_by_band no puede estar vacío")
    pm = _int_array(precip_months, name="precip_months")
    py = _int_array(precip_years, name="precip_years")
    if pm.size != py.size:
        raise ValueError(f"precip_months ({pm.size}) y precip_years ({py.size}) deben tener la misma longitud")
    if pm.size and (int(pm.min()) < 1 or int(pm.max()) > 12):
        raise ValueError("precip_months deben estar en [1, 12]")
    oni_years, oni_mj = seasonal_mean(oni, sm, sy, _MJ_MONTHS)
    oni_by_year = {int(y): float(v) for y, v in zip(oni_years.tolist(), oni_mj.tolist(), strict=True)}
    # Clasificación DJF de todos los años precipitación (una vez; anterior a MJ).
    classifications = compute_djf_classifications(
        sorted({int(y) for y in py.tolist()}),
        years=sy, months=sm, nino12_anom=nino12, nino4_anom=nino4, oni_monthly=oni,
    )
    class_by_year = {c.target_year: c for c in classifications}
    sst_first_year = int(sy.min())
    split_cache: dict[int, dict[int, tuple[float, float, float]]] = {}

    def mj_predictors_for_split(test_year: int) -> dict[int, tuple[float, float, float]]:
        cached = split_cache.get(test_year)
        if cached is not None:
            return cached
        if test_year - 1 < sst_first_year:
            raise ValueError(f"sin climatología SST expansiva para el split {test_year} (SST empieza en {sst_first_year})")
        indices = compute_atlantic_nino_indices(arr, lats, lons, sm, sy, (sst_first_year, test_year - 1))
        ann_years, atl3_mj = seasonal_mean(indices.atl3, sm, sy, _MJ_MONTHS)
        _, cani_mj = seasonal_mean(indices.cani, sm, sy, _MJ_MONTHS)
        by_year = {
            int(year): (float(a), float(c), float(oni_by_year[int(year)]))
            for year, a, c in zip(ann_years.tolist(), atl3_mj.tolist(), cani_mj.tolist(), strict=True)
        }
        split_cache[test_year] = by_year
        return by_year

    def design_for(model: str, year_list: np.ndarray, mj_by_year: Mapping[int, tuple[float, float, float]]) -> np.ndarray:
        rows = []
        for year in year_list.tolist():
            year_int = int(year)
            if year_int not in mj_by_year:
                raise ValueError(f"sin predictores MJ para el año {year_int} (SST incompleta)")
            atl3_v, cani_v, oni_v = mj_by_year[year_int]
            rows.append(_design_row(model, atl3_v, oni_v, cani_v))
        return np.array(rows, dtype=float)

    results: dict[str, FlavorWalkForwardResult] = {}
    for band, monthly in precip_by_band.items():
        series = _float_array(monthly, name=f"precip[{band}]")
        if series.size != pm.size:
            raise ValueError(f"banda {band!r}: la precipitación debe tener longitud {pm.size}, recibido {series.size}")
        if precip_imputed_by_band is not None and band in precip_imputed_by_band:
            imputed = np.asarray(precip_imputed_by_band[band], dtype=bool)
            if imputed.size != pm.size:
                raise ValueError(f"banda {band!r}: máscara de imputados de longitud {imputed.size} != {pm.size}")
        else:
            imputed = np.zeros(pm.size, dtype=bool)
        years_list: list[int] = []
        target_list: list[float] = []
        for year in sorted(set(py.tolist())):
            sel = (py == year) & np.isin(pm, np.array(_JJAS_MONTHS))
            if int(sel.sum()) != len(_JJAS_MONTHS):
                continue
            if bool(np.any(imputed[sel])):
                continue
            if int(year) not in oni_by_year or int(year) not in class_by_year:
                continue
            years_list.append(int(year))
            target_list.append(float(np.mean(series[sel])))
        years_arr = np.asarray(years_list, dtype=np.int64)
        target_arr = np.asarray(target_list, dtype=float)
        if years_arr.size <= min_train_years:
            raise ValueError(f"banda {band!r}: solo {years_arr.size} años JJAS utilizables (≤ min_train_years={min_train_years})")
        strata_all = tuple(class_by_year[int(y)].stratum for y in years_arr.tolist())
        n_test = int(years_arr.size - min_train_years)
        obs = np.empty(n_test)
        mu_by: dict[str, np.ndarray] = {name: np.empty(n_test) for name in MODEL_NAMES}
        crps_by: dict[str, np.ndarray] = {name: np.empty(n_test) for name in MODEL_NAMES}
        crps_c = np.empty(n_test)
        applied = np.zeros(n_test, dtype=bool)
        for row, test_idx in enumerate(range(min_train_years, int(years_arr.size))):
            test_year = int(years_arr[test_idx])
            mj_by_year = mj_predictors_for_split(test_year)
            y_train = target_arr[:test_idx]
            obs[row] = float(target_arr[test_idx])
            for model in MODEL_NAMES:
                x_train = design_for(model, years_arr[:test_idx], mj_by_year)
                x_test = design_for(model, years_arr[test_idx : test_idx + 1], mj_by_year)[0]
                if model == "ep_cp_shrunk":
                    mu, sigma, was_applied = _ep_cp_predict(
                        x_train, y_train, x_test, strata_all[:test_idx], strata_all[test_idx],
                        shrink_k=shrink_k, min_flavor_years=min_flavor_years,
                    )
                    applied[row] = was_applied
                else:
                    mu, sigma = _fit_predict_standard(x_train, y_train, x_test)
                mu_by[model][row] = mu
                crps_by[model][row] = crps_gaussian(float(obs[row]), mu, sigma)
            clim_mu = float(np.mean(y_train))
            clim_sigma = float(np.std(y_train, ddof=1)) if y_train.size > 1 else 0.0
            crps_c[row] = crps_gaussian(float(obs[row]), clim_mu, clim_sigma)
        results[str(band)] = _build_result(
            years_arr, strata_all, years_arr[min_train_years:], strata_all[min_train_years:], obs, mu_by, crps_by, crps_c, applied
        )
    return results


# ---------------------------------------------------------------------------
# Fixture sintética etiquetada (demo) y validación real
# ---------------------------------------------------------------------------


@dataclass(frozen=True, eq=False)
class SyntheticFlavorFixture:
    """Datos inventados y etiquetados para demo/tests (NO observaciones)."""

    years: np.ndarray
    target_jjas: np.ndarray
    atl3_mj: np.ndarray
    cani_mj: np.ndarray
    oni_mj: np.ndarray
    strata: tuple[str, ...]


def make_synthetic_flavor_fixture(n_years: int = 40, *, seed: int = 42) -> SyntheticFlavorFixture:
    """Lluvia construida con pendiente ONI por sabor: EP −40, CP −5 mm/°C."""
    if n_years < 10:
        raise ValueError(f"n_years debe ser ≥ 10 para tener walk-forward, recibido {n_years}")
    rng = np.random.default_rng(seed)
    years = 2000 + np.arange(n_years)
    cycle = ("el_nino_ep", "el_nino_cp", "la_nina", "neutral")
    strata = tuple(cycle[i % 4] for i in range(n_years))
    atl3 = rng.normal(0.0, 1.0, n_years)
    cani = rng.normal(0.0, 1.0, n_years)
    oni = rng.normal(0.0, 1.0, n_years)
    slope = np.array([{"el_nino_ep": -40.0, "el_nino_cp": -5.0, "la_nina": 10.0, "neutral": 0.0}[s] for s in strata])
    target = 150.0 + 8.0 * atl3 + slope * oni + rng.normal(0.0, 12.0, n_years)
    return SyntheticFlavorFixture(
        years=years.astype(np.int64),
        target_jjas=np.asarray(target, dtype=float),
        atl3_mj=np.asarray(atl3, dtype=float),
        cani_mj=np.asarray(cani, dtype=float),
        oni_mj=np.asarray(oni, dtype=float),
        strata=strata,
    )


def _align_cpc_to_sst(cpc: ErsstNinoSeries, sst_years: np.ndarray, sst_months: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    lookup12 = {(int(y), int(m)): float(v) for y, m, v in zip(cpc.years.tolist(), cpc.months.tolist(), cpc.nino12_anom.tolist(), strict=True)}
    lookup4 = {(int(y), int(m)): float(v) for y, m, v in zip(cpc.years.tolist(), cpc.months.tolist(), cpc.nino4_anom.tolist(), strict=True)}
    keys = [(int(y), int(m)) for y, m in zip(sst_years.tolist(), sst_months.tolist(), strict=True)]
    missing = [key for key in keys if key not in lookup12]
    if missing:
        raise ValueError(f"sin Niño1+2/Niño4 CPC para {len(missing)} meses de la SST (primeros: {missing[:5]})")
    nino12 = np.array([lookup12[key] for key in keys], dtype=float)
    nino4 = np.array([lookup4[key] for key in keys], dtype=float)
    return nino12, nino4


def _run_real(sst_path: Path | None, cache_dir: Path | None, oni_csv: Path | None, cpc_path: Path | None, refresh_cpc: bool) -> int:
    """Validación real (CLIMATE-020): CPC + SST + CHIRPS + ONI observados.

    Lee la SST OISST de ``data/raw/sst/``, la caché CHIRPS, el ONI de
    ``data/raw/enso/oni.csv`` y el ERSSTv5 de ``data/raw/enso/`` (o lo
    descarga con ``--refresh-cpc``), y reporta la tabla de eventos DJF, el
    ΔCRPSS por banda/modelo y el CRPSS por estrato tal cual. Sin red salvo
    ``--refresh-cp``; sin ficheros locales, FileNotFoundError con la ruta.
    """
    import pandas as pd

    from mal_data_climate.evaluation.real_data import align_enso, default_cache_dir, load_real_precip

    root = Path(__file__).resolve().parents[2]
    sst_file = sst_path if sst_path is not None else default_oistt_path(root)
    oni_file = oni_csv if oni_csv is not None else root / "data" / "raw" / "enso" / "oni.csv"
    cpc_file = cpc_path if cpc_path is not None else root / "data" / "raw" / "enso" / CPC_DEFAULT_FILENAME
    cache = cache_dir if cache_dir is not None else default_cache_dir()
    cpc_provenance: dict[str, object] | None = None
    if refresh_cpc:
        cpc_provenance = download_cpc_nino_series(CPC_ERSST5_URL, cpc_file)
    for required in (sst_file, oni_file, cpc_file):
        if not required.is_file():
            raise FileNotFoundError(f"--real: falta el fichero de datos: {required}")
    if not cache.is_dir():
        raise FileNotFoundError(f"--real: falta la caché CHIRPS: {cache}")

    sst_data = load_oistt_monthly(sst_file)
    cpc = load_ersst_nino(cpc_file)
    nino12_monthly, nino4_monthly = _align_cpc_to_sst(cpc, sst_data.years, sst_data.months)
    precip = load_real_precip(cache, start="2000-01-01", end=f"{int(sst_data.years.max())}-12-01")
    oni_frame = pd.read_csv(oni_file)
    sst_dates = pd.to_datetime({"year": sst_data.years, "month": sst_data.months, "day": np.ones(sst_data.years.size, dtype=int)})
    oni_monthly = align_enso(oni_frame, sst_dates)
    results = evaluate_observed_flavor_walk_forward(
        sst_data.sst,
        sst_data.latitudes,
        sst_data.longitudes,
        sst_data.months,
        sst_data.years,
        oni_monthly,
        nino12_monthly,
        nino4_monthly,
        precip.precip_by_biome,
        np.asarray([int(d.month) for d in precip.dates], dtype=np.int64),
        np.asarray([int(d.year) for d in precip.dates], dtype=np.int64),
        precip.imputed_by_biome,
    )
    print("VALIDACION REAL — CPC ERSSTv5 + SST OISST + lluvia CHIRPS + ONI observados (sin datos sinteticos)")
    print(
        f"CPC Nino1+2/Nino4: url={CPC_ERSST5_URL} fichero={cpc_file.name} sha256={sha256_file(cpc_file)} "
        f"filas={cpc.years.size} anios={int(cpc.years.min())}-{int(cpc.years.max())}"
    )
    print(f"  sondas descartadas (404): {CPC_NINO12_PROBE_URL} ; {CPC_NINO4_PROBE_URL}")
    if cpc_provenance is not None:
        print(f"  descarga --refresh-cpc: retrieved_at={cpc_provenance.get('retrieved_at')} sha256={cpc_provenance.get('sha256')}")
    print(
        f"ONI: {oni_file.name} sha256={sha256_file(oni_file)} ; SST: {sst_file.name} "
        f"meses={sst_data.sst.shape[0]} anios={int(sst_data.years.min())}-{int(sst_data.years.max())}"
    )
    print(f"Precipitacion CHIRPS 2000-01..{int(sst_data.years.max())}-12 (cache, hasta fin de la SST); meses ausentes en cache: {list(precip.missing_months)}")
    first = next(iter(results.values()))
    classifications = compute_djf_classifications(
        [int(y) for y in first.years.tolist()],
        years=sst_data.years, months=sst_data.months,
        nino12_anom=nino12_monthly, nino4_anom=nino4_monthly, oni_monthly=oni_monthly,
    )
    print("\nEventos DJF previos (anios utilizables; ONI_DJF = triada DJF en enero; grad = Nino1+2 - Nino4):")
    for item in classifications:
        print(
            f"  {item.target_year} oni_djf={item.oni_djf:+.2f} grad={item.gradient_djf:+.2f} "
            f"nino12={item.nino12_djf:+.2f} nino4={item.nino4_djf:+.2f} estrato={item.stratum} sabor={item.flavor}"
        )
    print(f"\nWalk-forward JJAS observado (MJ -> JJAS, min_train=8, shrink_k={SHRINK_K_YEARS:g}, min_flavor_train={MIN_FLAVOR_TRAIN_YEARS})")
    for band, result in results.items():
        applied_years = [int(y) for y in result.test_years[result.ep_cp_applied_by_year].tolist()]
        print(f"\n[{band}] utilizables={result.years.tolist()} (n={result.years.size})")
        print(f"  test={result.test_years.tolist()} (n_test={result.test_years.size}) ep_cp aplicado en test: {applied_years}")
        print(f"  CRPS climatologia={result.crps_climatology:.3f}")
        for model in result.model_names:
            print(
                f"  {model:24s} CRPS={result.crps_by_model_mean[model]:8.3f} "
                f"CRPSS={result.crpss_by_model[model]:+.4f} delta_vs_atl3_oni={result.delta_crpps_vs_reference[model]:+.4f}"
            )
        print("  CRPSS por estrato DJF previo (n<3: sin estimar):")
        for stratum in STRATA:
            n_stratum = result.n_by_stratum[stratum]
            cells = result.crpss_by_stratum[stratum]
            if cells[REFERENCE_MODEL] is None:
                print(f"    {stratum:12s} n={n_stratum} sin estimar (n<{MIN_STRATUM_TEST_YEARS})")
            else:
                parts = " ".join(f"{model}={cells[model]:+.4f}" if cells[model] is not None else f"{model}=sin" for model in result.model_names)
                print(f"    {stratum:12s} n={n_stratum} {parts}")
    print("\nOJO: n_test pequeno, pocos eventos EP (ver tabla) y relaciones no estacionarias; el signo observado es el que hay.")
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="python -m mal_data_climate.ml.enso_flavors",
        description="Sabores ENSO EP/CP e interacciones con el Atlántico Niño (demo sintética / validación real).",
    )
    parser.add_argument("--demo", action="store_true", help="ejecuta con datos sintéticos etiquetados")
    parser.add_argument("--real", action="store_true", help="validación con CPC + SST OISST + CHIRPS + ONI reales locales")
    parser.add_argument("--refresh-cpc", action="store_true", help="redescargar el ERSSTv5 de CPC antes de --real")
    parser.add_argument("--sst-path", type=Path, default=None, help="NetCDF OISST mensual (defecto: data/raw/sst/ del repo)")
    parser.add_argument("--cache-dir", type=Path, default=None, help="caché CHIRPS (defecto: evaluation.real_data.default_cache_dir)")
    parser.add_argument("--oni-csv", type=Path, default=None, help="CSV ONI year,month,oni (defecto: data/raw/enso/oni.csv)")
    parser.add_argument("--cpc-path", type=Path, default=None, help="ERSSTv5 CPC (defecto: data/raw/enso/ersst5.nino.mth.91-20.ascii)")
    args = parser.parse_args(argv)
    if args.demo and args.real:
        print("uso: --demo (sintetica) o --real (observada), no ambos")
        return 2
    if args.refresh_cpc and not args.real:
        print("uso: --refresh-cpc solo tiene sentido con --real")
        return 2
    if args.real:
        try:
            return _run_real(args.sst_path, args.cache_dir, args.oni_csv, args.cpc_path, bool(args.refresh_cpc))
        except (FileNotFoundError, ValueError) as exc:
            print(f"error --real: {exc}")
            return 2
    if not args.demo:
        print("uso: --demo para la demo sintetica; --real para la validacion observada")
        return 0

    print("DEMO SINTETICA — datos inventados y etiquetados, NO una prediccion real")
    fixture = make_synthetic_flavor_fixture()
    result = evaluate_flavor_walk_forward(
        fixture.years, fixture.target_jjas, fixture.atl3_mj, fixture.cani_mj, fixture.oni_mj, fixture.strata, min_train_years=15
    )
    print(f"\nWalk-forward JJAS sintetico ({result.test_years.size} anios de test, MJ -> JJAS; pendiente ONI plantada: EP -40, CP -5):")
    print(f"  CRPS climatologia={result.crps_climatology:.3f}")
    for model in result.model_names:
        print(
            f"  {model:24s} CRPS={result.crps_by_model_mean[model]:8.3f} CRPSS={result.crpss_by_model[model]:+.4f} "
            f"delta_vs_atl3_oni={result.delta_crpps_vs_reference[model]:+.4f}"
        )
    print(f"  DeltaCRPSS literal ep_cp_shrunk vs atl3_oni: {result.delta_crpps_vs_reference['ep_cp_shrunk']:+.4f}")
    print("  OJO: fixture con la senal de sabor plantada; no demuestra skill en datos reales (ver --real).")
    return 0


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
