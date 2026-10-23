"""Verificacion mecanica de las cifras de `references/02-eda.md` (criterio R-7).

Cada test **recalcula del dato** una cifra del informe y comprueba que el
texto del informe dice ese valor. Si el informe se queda viejo, el test falla
diciendo el valor esperado y el que dice el informe.

Los datos crudos viven en `data/raw/` (ignorado por git): en un clon sin datos
estos tests hacen `pytest.skip` y no rompen la suite. Sin red: todo se lee de
disco.
"""

from __future__ import annotations

import hashlib
import json
import re
from pathlib import Path
from typing import Any, Iterable, Iterator

import numpy as np
import pandas as pd
import pytest
import xarray as xr
from scipy import stats

from mal_data_climate.data.download.chirps import read_chirps_monthly
from mal_data_climate.data.download.dem import dem_to_grid
from mal_data_climate.data.download.enso import CLIMATOLOGY_YEARS, read_nina34, read_oni
from mal_data_climate.data.download.jrc_gsw import gsw_to_grid

RAIZ = Path(__file__).resolve().parents[1]
INFORME = RAIZ / "references" / "02-eda.md"
NOTEBOOKS = RAIZ / "notebooks"
RAW = RAIZ / "data" / "raw"
INTERIM = RAIZ / "data" / "interim"
PROCESSED = RAIZ / "data" / "processed"

MENSUAL_NC = RAW / "chirps" / "ghana_chirps_monthly_1981_2024.nc"
DIARIO_NC = RAW / "chirps" / "ghana_chirps_daily_2023_2024.nc"
DEM_TIF = RAW / "dem" / "ghana_dem_glo30.tif"
GSW_TIF = RAW / "jrc_gsw" / "ghana_gsw_occurrence.tif"
ONI_CSV = RAW / "enso" / "oni.csv"
NINA34_CSV = RAW / "enso" / "nina34.csv"
MANIFEST = RAW / "manifest.json"
CLIM_PARQUET = INTERIM / "ghana_chirps_cell_climatology.parquet"
CELLS_PARQUET = PROCESSED / "ghana_cells.parquet"
REGIONAL_CSV = PROCESSED / "ghana_regional_monthly.csv"

NECESARIOS = (
    MENSUAL_NC,
    DIARIO_NC,
    DEM_TIF,
    GSW_TIF,
    ONI_CSV,
    NINA34_CSV,
    MANIFEST,
    CLIM_PARQUET,
    CELLS_PARQUET,
    REGIONAL_CSV,
)


# ─────────────────────────────────────────────────────────────────────────────
#  Utilidades de formato y asercion
# ─────────────────────────────────────────────────────────────────────────────
def es(valor: float, decimales: int) -> str:
    """Numero en formato espanol: '.' separa los miles y ',' los decimales."""
    return f"{valor:,.{decimales}f}".replace(",", "\x00").replace(".", ",").replace("\x00", ".")


def es_cientifico(valor: float, decimales: int = 2) -> str:
    """Numero en notacion cientifica con formato espanol (1,15e-07)."""
    mantisa, _, exponente = f"{valor:.{decimales}e}".partition("e")
    signo = "+" if int(exponente) >= 0 else "-"
    return f"{mantisa.replace('.', ',')}e{signo}{abs(int(exponente)):02d}"


def texto_informe() -> str:
    """El texto del informe, tal cual (sin normalizar)."""
    return INFORME.read_text(encoding="utf-8")


def afirma(texto: str, etiqueta: str, valor_texto: str, valor: float, decimales: int, contexto: str | None = None) -> None:
    """El dato da EXACTAMENTE lo que dice el informe, y el informe lo dice.

    `valor_texto` es el literal tal y como aparece en el informe; `contexto` es
    la frase completa en la que tiene que aparecer (mas fuerte que el numero
    suelto).
    """
    esperado = es(valor, decimales)
    assert esperado == valor_texto, f"{etiqueta}: el dato da {esperado} y el informe dice {valor_texto}"
    frase = contexto or valor_texto
    assert frase in texto, f"{etiqueta}: el informe no dice {frase!r} (el dato da {esperado})"


# ─────────────────────────────────────────────────────────────────────────────
#  Carga de datos (una sola vez; se salta si no hay datos)
# ─────────────────────────────────────────────────────────────────────────────
@pytest.fixture(scope="module")
def datos() -> dict[str, Any]:
    """Datos reales del EDA. Sin datos crudos, los tests se saltan."""
    faltan = [str(p.relative_to(RAIZ)) for p in NECESARIOS if not p.exists()]
    if faltan:
        pytest.skip(f"faltan datos del EDA ({faltan[0]}): no hay nada que verificar")

    ds_m = read_chirps_monthly(MENSUAL_NC)
    with xr.open_dataset(DIARIO_NC) as abierto:
        ds_d = abierto.load()

    return {
        "ds_m": ds_m,
        "ds_d": ds_d,
        "dem": dem_to_grid(DEM_TIF),
        "gsw": gsw_to_grid(GSW_TIF),
        "oni": read_oni(ONI_CSV),
        "nina": read_nina34(NINA34_CSV),
        "clim": pd.read_parquet(CLIM_PARQUET),
        "celdas": pd.read_parquet(CELLS_PARQUET),
        "regional": pd.read_csv(REGIONAL_CSV, parse_dates=["date"]),
        "manifest": json.loads(MANIFEST.read_text(encoding="utf-8")),
    }


# ─────────────────────────────────────────────────────────────────────────────
#  Recalculo de todas las cifras del informe
# ─────────────────────────────────────────────────────────────────────────────
def _rachas(diario: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """(maximo por celda, longitudes de todas las rachas) de las rachas de dias True."""
    rellenado = np.zeros((diario.shape[0] + 2,) + diario.shape[1:], dtype=np.int8)
    rellenado[1:-1] = diario.astype(np.int8)
    cambios = np.diff(rellenado, axis=0)
    inicios = np.argwhere(cambios == 1)
    fines = np.argwhere(cambios == -1)
    n_lon = diario.shape[2]
    o_ini = np.lexsort((inicios[:, 0], inicios[:, 1] * n_lon + inicios[:, 2]))
    o_fin = np.lexsort((fines[:, 0], fines[:, 1] * n_lon + fines[:, 2]))
    longitudes = fines[o_fin, 0] - inicios[o_ini, 0]
    celdas = inicios[o_ini, 1:]
    maximo = np.zeros(diario.shape[1:], dtype=np.int32)
    if longitudes.size:
        indice = np.ravel_multi_index((celdas[:, 0], celdas[:, 1]), diario.shape[1:])
        np.maximum.at(maximo.ravel(), indice, longitudes)
    return maximo, longitudes


def _meses_diario_vs_mensual(ds_m: xr.Dataset, ds_d: xr.Dataset) -> pd.DataFrame:
    """Mes a mes: la suma diaria frente al mensual (la cuenta de la celda 8 del 0-0).

    Una fila por mes de la serie diaria 2023-2024, con las celdas que
    discrepan en cada sentido y la diferencia regional (en %).
    """
    times_d = pd.DatetimeIndex(np.asarray(ds_d["time"].values))
    # La suma diaria se acumula en float32, como en el notebook 0-0: el exceso
    # maximo que sale es 0,000214 mm (en float64 sale 0,000114; los dos son
    # ruido de redondeo por debajo de 0,001 mm).
    diario_float32 = np.asarray(ds_d["precip"].values)
    filas: list[dict[str, Any]] = []
    for ym in sorted(set(times_d.strftime("%Y-%m"))):
        mensual = np.asarray(ds_m["precip"].sel(time=f"{ym}-01").values, dtype="float64")
        diario = diario_float32[times_d.strftime("%Y-%m") == ym]
        dias_validos = np.sum(~np.isnan(diario), axis=0)
        con_datos = dias_validos > 0
        suma = np.nansum(diario, axis=0)
        diario_cero = con_datos & (suma == 0) & (mensual > 0)
        mensual_cero = con_datos & (suma > 0) & (mensual == 0)
        filas.append(
            {
                "ym": ym,
                "mes": int(ym[-2:]),
                "celdas_con_datos": int(con_datos.sum()),
                "diario_cero_mensual_pos": int(diario_cero.sum()),
                "mensual_cero_diario_pos": int(mensual_cero.sum()),
                "max_mensual_diario_cero": float(mensual[diario_cero].max()) if diario_cero.any() else np.nan,
                "min_dias_diario_cero": int(dias_validos[diario_cero].min()) if diario_cero.any() else np.nan,
                "max_dias_diario_cero": int(dias_validos[diario_cero].max()) if diario_cero.any() else np.nan,
                "exceso_max": float((suma - mensual)[con_datos].max()) if con_datos.any() else np.nan,
                "dif_regional_pct": float(100 * (suma[con_datos].mean() / mensual[con_datos].mean() - 1)) if con_datos.any() else np.nan,
            }
        )
    return pd.DataFrame(filas)


def _calcular(datos: dict[str, Any]) -> dict[str, float]:
    """Todas las cifras del informe, recalculadas desde los datos."""
    c: dict[str, float] = {}
    ds_m, ds_d = datos["ds_m"], datos["ds_d"]
    clim, celdas, regional = datos["clim"], datos["celdas"], datos["regional"]
    precip_m = np.asarray(ds_m["precip"].values, dtype="float64")
    precip_d = np.asarray(ds_d["precip"].values, dtype="float64")
    times_m = pd.DatetimeIndex(np.asarray(ds_m["time"].values))
    times_d = pd.DatetimeIndex(np.asarray(ds_d["time"].values))

    # ── rejilla y celdas ────────────────────────────────────────────────────
    n_lat, n_lon = int(ds_m.sizes["lat"]), int(ds_m.sizes["lon"])
    c["rejilla_celdas"] = n_lat * n_lon
    c["celdas_con_dato"] = len(clim)
    c["celdas_ocenano"] = n_lat * n_lon - len(clim)
    c["meses"] = len(times_m)
    c["anios"] = int(times_m.year.nunique())
    c["nulos_mensual_pct"] = 100.0 * float(np.isnan(precip_m).mean())
    c["nulos_diario_pct"] = 100.0 * float(np.isnan(precip_d).mean())
    c["nulos_dem_pct"] = 100.0 * float(np.isnan(datos["dem"]).mean())
    c["nulos_gsw_pct"] = 100.0 * float(np.isnan(datos["gsw"]).mean())

    # ── celdas con al menos un dia valido (serie 2023-2024) ───────────────
    con_dia = ~np.isnan(precip_d).all(axis=0)
    c["celdas_con_dia"] = int(con_dia.sum())
    c["celdas_sin_dia"] = c["celdas_con_dato"] - c["celdas_con_dia"]
    c["celdas_sin_dia_rejilla"] = n_lat * n_lon - c["celdas_con_dia"]

    # ── precipitacion por celda (interim) ──────────────────────────────────
    c["celda_anual_media"] = float(clim["precip_anual_mm"].mean())
    c["celda_anual_mediana"] = float(clim["precip_anual_mm"].median())
    c["celda_anual_min"] = float(clim["precip_anual_mm"].min())
    c["celda_anual_max"] = float(clim["precip_anual_mm"].max())
    c["celda_anual_std"] = float(clim["precip_anual_mm"].std())
    c["celda_diaria_media"] = float(clim["precip_mean_mm_dia"].mean())
    c["celda_diaria_min"] = float(clim["precip_mean_mm_dia"].min())
    c["celda_diaria_max"] = float(clim["precip_mean_mm_dia"].max())
    c["celda_max_mes_media"] = float(clim["precip_max_month_mm"].mean())
    c["celda_max_mes_min"] = float(clim["precip_max_month_mm"].min())
    c["celda_max_mes_max"] = float(clim["precip_max_month_mm"].max())

    # ── distribucion de los valores mensuales (mm) ─────────────────────────
    columnas_mes = [f"month_{m:02d}" for m in range(1, 13)]
    mensuales = clim[columnas_mes].to_numpy(dtype="float64").ravel()
    mensuales = mensuales[~np.isnan(mensuales)]
    c["mensuales_validos"] = float(mensuales.size)
    c["mensuales_min"] = float(mensuales.min())
    c["mensuales_max"] = float(mensuales.max())
    c["mensuales_media"] = float(mensuales.mean())
    c["mensuales_mediana"] = float(np.median(mensuales))
    c["mensuales_std"] = float(mensuales.std())
    c["mensuales_skew"] = float(stats.skew(mensuales))
    c["mensuales_kurtosis"] = float(stats.kurtosis(mensuales))

    # ── serie regional ─────────────────────────────────────────────────────
    anual = regional.groupby(regional["date"].dt.year)["precip_regional_mm_mes"].sum()
    c["regional_anual_media"] = float(anual.mean())
    c["regional_anual_min"] = float(anual.min())
    c["regional_anual_max"] = float(anual.max())
    c["regional_tasa_diaria_media"] = float(regional["precip_regional_mm_dia"].mean())
    c["regional_anual_equiv_diaria"] = float(anual.mean()) / 365.0
    c["regional_meses"] = float(len(regional))
    for mes, valor in regional.groupby(regional["date"].dt.month)["precip_regional_mm_dia"].mean().items():
        c[f"climatologia_mes_{mes:02d}"] = float(valor)

    # ── topografia y agua (tabla por celda) ────────────────────────────────
    c["elev_min"] = float(celdas["elev_mean_m"].min())
    c["elev_max"] = float(celdas["elev_mean_m"].max())
    c["elev_mediana"] = float(celdas["elev_mean_m"].median())
    c["elev_media"] = float(celdas["elev_mean_m"].mean())
    c["gsw_media"] = float(celdas["gsw_occurrence_max"].mean())
    c["gsw_mediana"] = float(celdas["gsw_occurrence_max"].median())
    c["gsw_max"] = float(celdas["gsw_occurrence_max"].max())
    c["cv_seasonal_media"] = float(celdas["cv_seasonal"].mean())
    c["cv_seasonal_min"] = float(celdas["cv_seasonal"].min())
    c["cv_seasonal_max"] = float(celdas["cv_seasonal"].max())
    c["mes_max_num_media"] = float(celdas["month_max_precip_num"].mean())
    c["mes_max_num_min"] = float(celdas["month_max_precip_num"].min())
    c["mes_max_num_max"] = float(celdas["month_max_precip_num"].max())
    c["temporada_humeda_media"] = float(celdas["humid_season_length_months"].mean())
    c["temporada_humeda_min"] = float(celdas["humid_season_length_months"].min())
    c["temporada_humeda_max"] = float(celdas["humid_season_length_months"].max())

    # ── depresiones (sinks) ────────────────────────────────────────────────
    sinks = int(celdas["is_sink"].sum())
    c["sinks"] = sinks
    c["sinks_pct"] = 100.0 * sinks / len(celdas)

    # ── ENSO ───────────────────────────────────────────────────────────────
    regional_oni = regional.dropna(subset=["oni"]).reset_index(drop=True)
    for lag in (0, 1, 2, 3):
        c[f"corr_oni_lag{lag}"] = float(regional_oni["precip_regional_mm_dia"].corr(regional_oni["oni"].shift(-lag)))
    fases = regional_oni.copy()
    fases["phase"] = "neutral"
    fases.loc[fases["oni"] >= 0.5, "phase"] = "elnino"
    fases.loc[fases["oni"] <= -0.5, "phase"] = "lanina"
    for nombre in ("elnino", "lanina", "neutral"):
        grupo = fases[fases["phase"] == nombre]
        c[f"fase_{nombre}_media"] = float(grupo["precip_regional_mm_dia"].mean())
        c[f"fase_{nombre}_n"] = float(len(grupo))

    # ── rachas de lluvia (proxy) ───────────────────────────────────────────
    for umbral in (1.0, 5.0):
        mojado = precip_d >= umbral
        for anio in (2023, 2024):
            seleccion = times_d.year == anio
            maximo, longitudes = _rachas(mojado[seleccion])
            con_dato = ~np.isnan(precip_d[seleccion]).all(axis=0)
            n_celdas = int(con_dato.sum())
            clave = f"racha_{int(umbral)}_{anio}"
            c[f"{clave}_celdas"] = float(n_celdas)
            c[f"{clave}_n"] = float(longitudes.size)
            c[f"{clave}_mediana"] = float(np.median(longitudes)) if longitudes.size else float("nan")
            c[f"{clave}_p95"] = float(np.percentile(longitudes, 95)) if longitudes.size else float("nan")
            c[f"{clave}_max"] = float(longitudes.max()) if longitudes.size else 0.0
            c[f"{clave}_pct7"] = 100.0 * float((con_dato & (maximo >= 7)).sum()) / n_celdas
            c[f"{clave}_pct14"] = 100.0 * float((con_dato & (maximo >= 14)).sum()) / n_celdas
            c[f"{clave}_max_mediana"] = float(np.median(maximo[con_dato]))
            c[f"{clave}_n14"] = float(int((con_dato & (maximo >= 14)).sum()))

    # ── rachas: sinks vs no-sinks y correlaciones ──────────────────────────
    lat_a_i = {round(float(v), 6): i for i, v in enumerate(np.asarray(ds_d["lat"].values))}
    lon_a_j = {round(float(v), 6): j for j, v in enumerate(np.asarray(ds_d["lon"].values))}

    def a_rejilla(valores: Iterable[Any]) -> np.ndarray:
        salida = np.full((int(ds_d.sizes["lat"]), int(ds_d.sizes["lon"])), np.nan)
        for lat_c, lon_c, valor in zip(celdas["lat"], celdas["lon"], valores):
            i = lat_a_i.get(round(float(lat_c), 6))
            j = lon_a_j.get(round(float(lon_c), 6))
            if i is not None and j is not None:
                salida[i, j] = valor
        return salida

    elev_rejilla = a_rejilla(celdas["elev_mean_m"].values)
    gsw_rejilla = a_rejilla(celdas["gsw_occurrence_max"].values)
    sink_rejilla = a_rejilla(celdas["is_sink"].values.astype(float))
    for umbral in (1.0, 5.0):
        maximo, _ = _rachas(precip_d >= umbral)
        con_dato = ~np.isnan(precip_d).all(axis=0)
        m = con_dato & ~np.isnan(elev_rejilla)
        clave = f"racha_{int(umbral)}_"
        c[f"{clave}n_sink"] = float(int((m & (sink_rejilla == 1)).sum()))
        c[f"{clave}n_no_sink"] = float(int((m & (sink_rejilla == 0)).sum()))
        c[f"{clave}pct7_sink"] = 100.0 * float((maximo[m & (sink_rejilla == 1)] >= 7).mean())
        c[f"{clave}pct14_sink"] = 100.0 * float((maximo[m & (sink_rejilla == 1)] >= 14).mean())
        c[f"{clave}pct7_no_sink"] = 100.0 * float((maximo[m & (sink_rejilla == 0)] >= 7).mean())
        c[f"{clave}pct14_no_sink"] = 100.0 * float((maximo[m & (sink_rejilla == 0)] >= 14).mean())
        c[f"{clave}media_sink"] = float(np.nanmean(maximo[m & (sink_rejilla == 1)]))
        c[f"{clave}media_no_sink"] = float(np.nanmean(maximo[m & (sink_rejilla == 0)]))
        c[f"{clave}spearman_elev"] = float(stats.spearmanr(maximo[m], elev_rejilla[m])[0])
        c[f"{clave}spearman_gsw"] = float(stats.spearmanr(maximo[m], gsw_rejilla[m])[0])

    # ── diario vs mensual (celdas-mes) ─────────────────────────────────────
    meses = _meses_diario_vs_mensual(ds_m, ds_d)
    c["celdas_mes"] = float(meses["celdas_con_datos"].sum())
    c["sentido1"] = float(meses["diario_cero_mensual_pos"].sum())
    c["sentido2"] = float(meses["mensual_cero_diario_pos"].sum())
    c["sentido1_pct"] = 100.0 * c["sentido1"] / c["celdas_mes"]
    c["exceso_max"] = float(meses["exceso_max"].max())
    c["max_mensual_diario_cero"] = float(meses["max_mensual_diario_cero"].max())
    c["min_dias_diario_cero"] = float(meses["min_dias_diario_cero"].min())
    c["max_dias_diario_cero"] = float(meses["max_dias_diario_cero"].max())
    for _, fila in meses.iterrows():
        clave = fila["ym"].replace("-", "_")
        c[f"dif_regional_{clave}"] = float(fila["dif_regional_pct"])
        c[f"celdas_diario_cero_{clave}"] = float(fila["diario_cero_mensual_pos"])
    c["dif_regional_min"] = float(meses["dif_regional_pct"].min())
    # La mayor perdida regional va en la estacion seca (nov-feb): el maximo de
    # |dif| en la estacion humeda (abr-oct) y el caso de transicion de marzo.
    humeda = meses[meses["mes"].isin([4, 5, 6, 7, 8, 9, 10])]
    c["dif_regional_max_abr_oct"] = float(humeda["dif_regional_pct"].abs().max())
    c["celdas_diario_cero_abr_oct"] = float(humeda["diario_cero_mensual_pos"].sum())
    c["dif_regional_2024_03"] = float(meses.loc[meses["ym"] == "2024-03", "dif_regional_pct"].iloc[0])
    c["celdas_diario_cero_2024_03"] = float(meses.loc[meses["ym"] == "2024-03", "diario_cero_mensual_pos"].iloc[0])

    # ── dias de la serie diaria ────────────────────────────────────────────
    c["dias_diarios"] = float(len(times_d))
    c["dias_con_saltos"] = float((np.diff(times_d.values).astype("timedelta64[D]").astype(int) != 1).sum())

    # ── ficheros en disco ──────────────────────────────────────────────────
    for nombre, ruta in (
        ("mensual", MENSUAL_NC),
        ("diario", DIARIO_NC),
        ("dem", DEM_TIF),
        ("gsw", GSW_TIF),
        ("oni", ONI_CSV),
        ("nina", NINA34_CSV),
        ("manifest", MANIFEST),
    ):
        c[f"bytes_{nombre}"] = float(ruta.stat().st_size)

    # ── ENSO: filas, nulos y cardinalidad ──────────────────────────────────
    for nombre, tabla in (("oni", datos["oni"]), ("nina", datos["nina"])):
        c[f"{nombre}_filas"] = float(len(tabla))
        c[f"{nombre}_cols"] = float(tabla.shape[1])
        c[f"{nombre}_nulos"] = float(int(tabla.isna().sum().sum()))
        c[f"{nombre}_nulos_pct"] = 100.0 * float(tabla.isna().sum().sum()) / float(tabla.size)
        c[f"{nombre}_year_min"] = float(tabla["year"].min())
        c[f"{nombre}_year_max"] = float(tabla["year"].max())
        for columna in tabla.columns:
            c[f"{nombre}_card_{columna}"] = float(tabla[columna].nunique())
            c[f"{nombre}_nulos_{columna}"] = float(int(tabla[columna].isna().sum()))
    return c


@pytest.fixture(scope="module")
def cifras(datos: dict[str, Any]) -> dict[str, float]:
    """Cifras del informe recalculadas desde los datos (una sola vez)."""
    return _calcular(datos)


# ─────────────────────────────────────────────────────────────────────────────
#  1. Precipitacion: regional, por celda y distribucion
# ─────────────────────────────────────────────────────────────────────────────
def test_precip_regional_anual_y_tasa_diaria(datos: dict[str, Any], cifras: dict[str, float]) -> None:
    """§1.2 y §2.1: total anual regional y media diaria."""
    texto = texto_informe()
    afirma(texto, "total anual regional medio", "1.178,3", cifras["regional_anual_media"], 1, contexto="1.178,3 mm/año")
    afirma(texto, "rango anual regional minimo", "853,2", cifras["regional_anual_min"], 1, contexto="853,2 – 1.385,4")
    afirma(texto, "rango anual regional maximo", "1.385,4", cifras["regional_anual_max"], 1, contexto="853,2 – 1.385,4")
    afirma(texto, "media de las tasas diarias mensuales", "3,217", cifras["regional_tasa_diaria_media"], 3, contexto="3,217 mm/día")
    afirma(texto, "total anual regional en mm/dia", "3,23", cifras["regional_anual_equiv_diaria"], 2, contexto="3,23 mm/día")


def test_relacion_entre_total_anual_y_tasa_diaria(datos: dict[str, Any], cifras: dict[str, float]) -> None:
    """El total anual NO es la tasa diaria x 365: las dos cifras no se multiplican."""
    assert cifras["regional_anual_media"] / 365.0 != pytest.approx(cifras["regional_tasa_diaria_media"], abs=0.01)
    assert round(cifras["regional_anual_media"] / 365.0, 2) == 3.23
    assert round(cifras["regional_tasa_diaria_media"], 3) == 3.217


def test_precip_por_celda(datos: dict[str, Any], cifras: dict[str, float]) -> None:
    """§2.1: valores por celda (anual, diario y mes mas lluvioso)."""
    texto = texto_informe()
    afirma(texto, "precipitacion anual media por celda", "1.178,3", cifras["celda_anual_media"], 1, contexto="1.178,3 mm/año")
    afirma(texto, "precipitacion anual mediana por celda", "1.134,5", cifras["celda_anual_mediana"], 1, contexto="mediana 1.134,5")
    afirma(texto, "precipitacion anual minima por celda", "681,4", cifras["celda_anual_min"], 1, contexto="mín 681,4")
    afirma(texto, "precipitacion anual maxima por celda", "2.249,8", cifras["celda_anual_max"], 1, contexto="máx 2.249,8")
    afirma(texto, "desviacion tipica anual por celda", "211,8", cifras["celda_anual_std"], 1, contexto="std 211,8")
    afirma(texto, "media diaria por celda", "3,23", cifras["celda_diaria_media"], 2, contexto="media diaria **3,23 mm/día**")
    afirma(texto, "media diaria minima por celda", "1,87", cifras["celda_diaria_min"], 2, contexto="mín 1,87")
    afirma(texto, "media diaria maxima por celda", "6,16", cifras["celda_diaria_max"], 2, contexto="máx 6,16")
    afirma(texto, "mes mas lluvioso medio", "225,6", cifras["celda_max_mes_media"], 1, contexto="**225,6 mm/mes**")
    afirma(texto, "mes mas lluvioso minimo", "143,2", cifras["celda_max_mes_min"], 1, contexto="mín 143,2")
    afirma(texto, "mes mas lluvioso maximo", "547,3", cifras["celda_max_mes_max"], 1, contexto="máx 547,3")


def test_distribucion_de_valores_mensuales(datos: dict[str, Any], cifras: dict[str, float]) -> None:
    """§2.1: distribucion de los totales mensuales en mm."""
    texto = texto_informe()
    afirma(texto, "valores mensuales validos", "149.892", cifras["mensuales_validos"], 0, contexto="149.892 valores válidos")
    minimo = es_cientifico(cifras["mensuales_min"])
    assert minimo == "1,15e-07", f"rango minimo mensual: el dato da {minimo}"
    assert "1,15e-07 – 547,30" in texto
    afirma(texto, "rango maximo mensual", "547,30", cifras["mensuales_max"], 2, contexto="1,15e-07 – 547,30")
    afirma(texto, "media mensual", "98,19", cifras["mensuales_media"], 2, contexto="media 98,19")
    afirma(texto, "mediana mensual", "100,88", cifras["mensuales_mediana"], 2, contexto="mediana 100,88")
    afirma(texto, "sesgo mensual", "0,38", cifras["mensuales_skew"], 2, contexto="skew 0,38")
    afirma(texto, "curtosis mensual", "-0,63", cifras["mensuales_kurtosis"], 2, contexto="kurtosis -0,63")


def test_climatologia_mensual_regional(datos: dict[str, Any], cifras: dict[str, float]) -> None:
    """§2.1: perfil anual regional en mm/dia."""
    texto = texto_informe()
    esperado = (
        ("Ene", "0,24", 1),
        ("Feb", "0,73", 2),
        ("Mar", "2,12", 3),
        ("Abr", "3,35", 4),
        ("May", "4,42", 5),
        ("Jun", "5,66", 6),
        ("Jul", "5,07", 7),
        ("Ago", "5,02", 8),
        ("Sep", "6,16", 9),
        ("Oct", "4,21", 10),
        ("Nov", "1,19", 11),
        ("Dic", "0,43", 12),
    )
    for nombre, literal, mes in esperado:
        afirma(texto, f"climatologia regional {nombre}", literal, cifras[f"climatologia_mes_{mes:02d}"], 2, contexto=f"{nombre} {literal}")


# ─────────────────────────────────────────────────────────────────────────────
#  2. Rejilla, celdas con dato y datasets crudos
# ─────────────────────────────────────────────────────────────────────────────
def test_rejilla_y_celdas_con_dato(datos: dict[str, Any], cifras: dict[str, float]) -> None:
    """§1.2 y §2.1: rejilla, celdas con dato y oceánicas."""
    texto = texto_informe()
    afirma(texto, "celdas de la rejilla", "14.000", cifras["rejilla_celdas"], 0, contexto="14.000 celdas")
    afirma(texto, "celdas con dato", "12.491", cifras["celdas_con_dato"], 0, contexto="12.491 de 14.000")
    afirma(texto, "celdas oceánicas", "1.509", cifras["celdas_ocenano"], 0, contexto="1.509 oceánicas")
    afirma(texto, "meses del mensual", "528", cifras["meses"], 0, contexto="528 meses")
    afirma(texto, "años del mensual", "44", cifras["anios"], 0, contexto="44 años")


def test_datasets_crudos_tamanos_y_nulos(datos: dict[str, Any], cifras: dict[str, float]) -> None:
    """§1.1: volumen en disco, nulos y cobertura de los ficheros crudos."""
    texto = texto_informe()
    afirma(texto, "bytes del NetCDF mensual", "29.589.642", cifras["bytes_mensual"], 0, contexto="29.589.642 B")
    afirma(texto, "bytes del NetCDF diario", "40.959.017", cifras["bytes_diario"], 0, contexto="40.959.017 B")
    afirma(texto, "bytes del DEM", "921.361.717", cifras["bytes_dem"], 0, contexto="921.361.717 B")
    afirma(texto, "bytes del GSW", "576.734.790", cifras["bytes_gsw"], 0, contexto="576.734.790 B")
    afirma(texto, "bytes de oni.csv", "11.691", cifras["bytes_oni"], 0, contexto="11.691 B")
    afirma(texto, "bytes de nina34.csv", "31.121", cifras["bytes_nina"], 0, contexto="31.121 B")
    afirma(texto, "nulos del mensual", "10,78", cifras["nulos_mensual_pct"], 2, contexto="10,78%")
    afirma(texto, "nulos del diario", "11,00", cifras["nulos_diario_pct"], 2, contexto="11,00%")
    afirma(texto, "nulos del DEM", "4,21", cifras["nulos_dem_pct"], 2, contexto="4,21%")
    afirma(texto, "nulos del GSW", "8,47", cifras["nulos_gsw_pct"], 2, contexto="8,47%")


def test_unidades_de_los_netcdf(datos: dict[str, Any]) -> None:
    """§1.1: el mensual es una acumulacion en mm y el diario va en mm/dia."""
    texto = texto_informe()
    assert datos["ds_m"]["precip"].attrs.get("units") == "mm"
    assert datos["ds_d"]["precip"].attrs.get("units") == "mm/day"
    assert "units=mm" in texto
    assert "units=mm/day" in texto


def test_serie_diaria_cobertura(datos: dict[str, Any], cifras: dict[str, float]) -> None:
    """§1.1 y §2.5: 731 dias consecutivos y celdas con cobertura diaria."""
    texto = texto_informe()
    assert cifras["dias_diarios"] == 731.0
    assert cifras["dias_con_saltos"] == 0.0
    afirma(texto, "dias de la serie diaria", "731", cifras["dias_diarios"], 0, contexto="731 días")
    afirma(texto, "celdas con al menos un dia valido", "12.460", cifras["celdas_con_dia"], 0, contexto="12.460 de 12.491")
    afirma(texto, "celdas sin ningun dia valido", "31", cifras["celdas_sin_dia"], 0, contexto="31 sin ningún día válido")


def test_enso_filas_nulos_y_cardinalidad(datos: dict[str, Any], cifras: dict[str, float]) -> None:
    """§1.1: ficheros ENSO (filas, nulos, cobertura y cardinalidad)."""
    texto = texto_informe()
    assert cifras["oni_filas"] == 924.0
    assert cifras["oni_cols"] == 3.0
    assert cifras["oni_nulos"] == 4.0
    assert "924 filas × 3 columnas" in texto
    assert "4 nulos (0,144%)" in texto
    assert round(cifras["oni_nulos_pct"], 3) == 0.144
    assert "1950-01..2026-12" in texto
    assert cifras["oni_year_min"] == 1950.0
    assert cifras["oni_year_max"] == 2026.0
    assert "`year` 77" in texto
    assert cifras["oni_card_year"] == 77.0
    assert "`month` 12" in texto
    assert cifras["oni_card_month"] == 12.0
    assert "`oni` 308" in texto
    assert cifras["oni_card_oni"] == 308.0

    assert cifras["nina_filas"] == 948.0
    assert cifras["nina_cols"] == 4.0
    assert cifras["nina_nulos"] == 6.0
    assert "948 filas × 4 columnas" in texto
    assert "6 nulos (0,158%)" in texto
    assert round(cifras["nina_nulos_pct"], 3) == 0.158
    assert "3 en `sst_c` + 3 en `sst_anom_c`" in texto
    assert cifras["nina_nulos_sst_c"] == 3.0
    assert cifras["nina_nulos_sst_anom_c"] == 3.0
    assert "1948-01..2026-12" in texto
    assert cifras["nina_year_min"] == 1948.0
    assert cifras["nina_year_max"] == 2026.0
    assert "`year` 79" in texto
    assert cifras["nina_card_year"] == 79.0
    assert "`sst_c` 325" in texto
    assert cifras["nina_card_sst_c"] == 325.0
    assert "`sst_anom_c` 783" in texto
    assert cifras["nina_card_sst_anom_c"] == 783.0


def test_manifest_json(datos: dict[str, Any], cifras: dict[str, float]) -> None:
    """§1.1: el manifiesto existe, con su tamaño real y sus 5 entradas."""
    texto = texto_informe()
    afirma(texto, "bytes de manifest.json", "3.534", cifras["bytes_manifest"], 0, contexto="3.534 B")
    afirma(texto, "KB de manifest.json", "3,5", cifras["bytes_manifest"] / 1000.0, 1, contexto="3,5 KB")
    entradas = datos["manifest"]
    assert len(entradas) == 5
    assert "chirps_daily" in entradas
    assert entradas["chirps_daily"]["files"][0]["bytes"] == int(cifras["bytes_diario"])
    sha = entradas["chirps_daily"]["files"][0]["sha256"]
    assert f"{sha[:8]}…{sha[-6:]}" in texto


# ─────────────────────────────────────────────────────────────────────────────
#  3. Topografia, depresiones y estacionalidad
# ─────────────────────────────────────────────────────────────────────────────
def test_dem_y_gsw(datos: dict[str, Any], cifras: dict[str, float]) -> None:
    """§1.1 y §2.1/§2.2: elevacion y agua superficial por celda."""
    texto = texto_informe()
    afirma(texto, "elevacion minima", "0,0", cifras["elev_min"], 1, contexto="min 0,0 m")
    afirma(texto, "elevacion maxima", "825,42", cifras["elev_max"], 2, contexto="max 825,42 m")
    afirma(texto, "elevacion mediana", "191,82", cifras["elev_mediana"], 2, contexto="mediana 191,82 m")
    afirma(texto, "elevacion media", "206,66", cifras["elev_media"], 2, contexto="media 206,66 m")
    afirma(texto, "gsw media", "14,35", cifras["gsw_media"], 2, contexto="media 14,35")
    assert "mediana 0, máximo 100" in texto
    assert cifras["gsw_mediana"] == 0.0
    assert cifras["gsw_max"] == 100.0


def test_sinks(datos: dict[str, Any], cifras: dict[str, float]) -> None:
    """§2.2: numero y porcentaje de celdas sink."""
    texto = texto_informe()
    afirma(texto, "celdas sink", "305", cifras["sinks"], 0, contexto="305 celdas sink")
    afirma(texto, "porcentaje de sinks", "2,44", cifras["sinks_pct"], 2, contexto="305 de 12.491 celdas con dato (2,44%)")
    assert round(cifras["sinks_pct"], 2) == 2.44


def test_indicadores_estacionales(datos: dict[str, Any], cifras: dict[str, float]) -> None:
    """§2.2: coeficiente de variacion estacional, mes maximo y temporada humeda."""
    texto = texto_informe()
    afirma(texto, "cv estacional medio", "0,795", cifras["cv_seasonal_media"], 3, contexto="media 0,795")
    afirma(texto, "cv estacional minimo", "0,51", cifras["cv_seasonal_min"], 2, contexto="0,51–1,24")
    afirma(texto, "cv estacional maximo", "1,24", cifras["cv_seasonal_max"], 2, contexto="0,51–1,24")
    afirma(texto, "mes maximo medio", "7,97", cifras["mes_max_num_media"], 2, contexto="media 7,97")
    afirma(texto, "mes maximo minimo", "5", cifras["mes_max_num_min"], 0, contexto="(5–10)")
    afirma(texto, "mes maximo maximo", "10", cifras["mes_max_num_max"], 0, contexto="(5–10)")
    afirma(texto, "temporada humeda media", "6,08", cifras["temporada_humeda_media"], 2, contexto="media 6,08")
    afirma(texto, "temporada humeda minimo", "3", cifras["temporada_humeda_min"], 0, contexto="(3–8)")
    afirma(texto, "temporada humeda maximo", "8", cifras["temporada_humeda_max"], 0, contexto="(3–8)")


# ─────────────────────────────────────────────────────────────────────────────
#  4. ENSO
# ─────────────────────────────────────────────────────────────────────────────
def test_enso_correlaciones_y_fases(datos: dict[str, Any], cifras: dict[str, float]) -> None:
    """§2.3: correlacion con ONI por lag y media por fase ENSO."""
    texto = texto_informe()
    lags = "-0,027 / -0,028 / -0,032 / -0,035"
    afirma(texto, "correlacion ONI lag 0", "-0,027", cifras["corr_oni_lag0"], 3, contexto=lags)
    afirma(texto, "correlacion ONI lag 1", "-0,028", cifras["corr_oni_lag1"], 3, contexto=lags)
    afirma(texto, "correlacion ONI lag 2", "-0,032", cifras["corr_oni_lag2"], 3, contexto=lags)
    afirma(texto, "correlacion ONI lag 3", "-0,035", cifras["corr_oni_lag3"], 3, contexto=lags)
    afirma(texto, "media en fase El Nino", "2,87", cifras["fase_elnino_media"], 2, contexto="2,87 mm/día")
    afirma(texto, "n de meses El Nino", "141", cifras["fase_elnino_n"], 0, contexto="n=141 meses")
    afirma(texto, "media en fase La Nina", "2,78", cifras["fase_lanina_media"], 2, contexto="2,78 mm/día")
    afirma(texto, "n de meses La Nina", "137", cifras["fase_lanina_n"], 0, contexto="n=137")
    afirma(texto, "media en fase neutral", "3,65", cifras["fase_neutral_media"], 2, contexto="3,65 mm/día")
    afirma(texto, "n de meses neutral", "250", cifras["fase_neutral_n"], 0, contexto="n=250")


# ─────────────────────────────────────────────────────────────────────────────
#  5. Rachas de lluvia (proxy)
# ─────────────────────────────────────────────────────────────────────────────
def test_rachas_por_umbral_y_ano(datos: dict[str, Any], cifras: dict[str, float]) -> None:
    """§2.5: la tabla de rachas (4 filas: 2 umbrales x 2 años)."""
    texto = texto_informe()
    esperado = (
        ("racha_1_2023", "747.075", 22, "48,33", "1,77", 6),
        ("racha_1_2024", "638.244", 19, "74,33", "1,69", 8),
        ("racha_5_2023", "643.487", 17, "22,96", "0,10", 5),
        ("racha_5_2024", "568.078", 18, "34,33", "0,17", 6),
    )
    for clave, n_rachas, maximo, pct7, pct14, max_mediana in esperado:
        etiqueta = clave.replace("_", " ")
        afirma(texto, f"{etiqueta}: nº de rachas", n_rachas, cifras[f"{clave}_n"], 0, contexto=n_rachas)
        afirma(texto, f"{etiqueta}: racha maxima", es(cifras[f"{clave}_max"], 0), cifras[f"{clave}_max"], 0, contexto=f"{maximo} días")
        afirma(texto, f"{etiqueta}: % racha >= 7", pct7, cifras[f"{clave}_pct7"], 2, contexto=f"{pct7}%")
        afirma(texto, f"{etiqueta}: % racha >= 14", pct14, cifras[f"{clave}_pct14"], 2, contexto=f"{pct14}%")
        afirma(
            texto,
            f"{etiqueta}: mediana de la racha maxima",
            es(cifras[f"{clave}_max_mediana"], 0),
            cifras[f"{clave}_max_mediana"],
            0,
            contexto=f"{max_mediana} días",
        )
        assert cifras[f"{clave}_celdas"] == 12460.0
        assert round(cifras[f"{clave}_mediana"]) == 1
        assert es(cifras[f"{clave}_p95"], 0) in texto


def test_rachas_sink_vs_no_sink(datos: dict[str, Any], cifras: dict[str, float]) -> None:
    """§2.5: las rachas NO discriminan los sinks."""
    texto = texto_informe()
    afirma(texto, "n de celdas sink con lluvia", "305", cifras["racha_1_n_sink"], 0, contexto="n=305")
    afirma(texto, "n de celdas no-sink con lluvia", "12.155", cifras["racha_1_n_no_sink"], 0, contexto="n=12.155")
    afirma(texto, "% racha >=7 en sinks", "77,4", cifras["racha_1_pct7_sink"], 1, contexto="77,4%")
    afirma(texto, "% racha >=14 en sinks", "3,9", cifras["racha_1_pct14_sink"], 1, contexto="3,9%")
    afirma(texto, "% racha >=7 en no-sinks", "78,6", cifras["racha_1_pct7_no_sink"], 1, contexto="78,6%")
    afirma(texto, "% racha >=14 en no-sinks", "3,3", cifras["racha_1_pct14_no_sink"], 1, contexto="3,3%")
    afirma(texto, "spearman racha-elevacion", "-0,082", cifras["racha_1_spearman_elev"], 3, contexto="-0,082")
    afirma(texto, "spearman racha-gsw", "-0,069", cifras["racha_1_spearman_gsw"], 3, contexto="-0,069")
    afirma(texto, "spearman racha-elevacion (umbral 5)", "-0,116", cifras["racha_5_spearman_elev"], 3, contexto="-0,116")
    afirma(texto, "spearman racha-gsw (umbral 5)", "-0,091", cifras["racha_5_spearman_gsw"], 3, contexto="-0,091")
    assert round(cifras["racha_1_media_sink"], 1) == 8.8
    assert round(cifras["racha_1_media_no_sink"], 1) == 8.8


# ─────────────────────────────────────────────────────────────────────────────
#  6. Diario vs mensual (la rareza de §1.3)
# ─────────────────────────────────────────────────────────────────────────────
def test_denominador_de_celdas_mes(datos: dict[str, Any], cifras: dict[str, float]) -> None:
    """§1.3: el denominador es 12.460 celdas x 24 meses = 299.040 celdas-mes."""
    texto = texto_informe()
    assert cifras["celdas_mes"] == 299040.0
    assert cifras["celdas_mes"] == cifras["celdas_con_dia"] * 24.0
    afirma(texto, "denominador de celdas-mes", "299.040", cifras["celdas_mes"], 0, contexto="299.040 celdas-mes")


def test_celdas_mes_diario_cero_mensual_positivo(datos: dict[str, Any], cifras: dict[str, float]) -> None:
    """§1.3: 34.255 celdas-mes (11,45%) con diario=0 y mensual>0."""
    texto = texto_informe()
    afirma(texto, "celdas-mes con diario=0", "34.255", cifras["sentido1"], 0, contexto="34.255 celdas-mes")
    afirma(texto, "porcentaje de celdas-mes con diario=0", "11,45", cifras["sentido1_pct"], 2, contexto="34.255 celdas-mes (11,45%)")
    afirma(texto, "celdas-mes con diario>0 y mensual=0", "0", cifras["sentido2"], 0, contexto="0 celdas-mes")
    afirma(texto, "maximo mensual en celdas con diario=0", "5,00", cifras["max_mensual_diario_cero"], 2, contexto="5,00 mm")
    assert round(cifras["sentido1_pct"], 2) == 11.45
    assert round(cifras["sentido1_pct"], 2) != 11.46
    assert round(cifras["min_dias_diario_cero"]) == 28


def test_el_diario_nunca_supera_al_mensual(datos: dict[str, Any], cifras: dict[str, float]) -> None:
    """§1.3: max(suma diaria - mensual) = 0,000214 mm (redondeo de floats)."""
    texto = texto_informe()
    afirma(texto, "exceso maximo del diario sobre el mensual", "0,000214", cifras["exceso_max"], 6, contexto="0,000214 mm")


def test_diferencia_regional_mensual(datos: dict[str, Any], cifras: dict[str, float]) -> None:
    """§1.3: la diferencia regional llega al -29,9% en dic-2024."""
    texto = texto_informe()
    afirma(texto, "diferencia regional dic-2024", "29,9", abs(cifras["dif_regional_2024_12"]), 1, contexto="−29,9 %")
    afirma(texto, "diferencia regional dic-2023", "16,9", abs(cifras["dif_regional_2023_12"]), 1, contexto="−16,9 %")
    afirma(texto, "diferencia regional ene-2024", "11,8", abs(cifras["dif_regional_2024_01"]), 1, contexto="−11,8 %")
    assert cifras["dif_regional_2024_12"] < 0 and cifras["dif_regional_2023_12"] < 0 and cifras["dif_regional_2024_01"] < 0
    assert round(cifras["dif_regional_min"], 1) == -29.9


def test_contraste_de_unidades_de_la_celda_de_referencia(datos: dict[str, Any]) -> None:
    """El mensual es la acumulacion del mes: en la celda de referencia, la suma
    de los dias diarios da el mismo valor que el mensual (notebook 0-0)."""
    ds_m, ds_d = datos["ds_m"], datos["ds_d"]
    precip_d = np.asarray(ds_d["precip"].values, dtype="float64")
    times_d = pd.DatetimeIndex(np.asarray(ds_d["time"].values))
    i = int(np.argmin(np.abs(np.asarray(ds_m["lat"].values) - 5.525)))
    j = int(np.argmin(np.abs(np.asarray(ds_m["lon"].values) + 0.225)))
    for ym in ("2023-01", "2023-06", "2023-11"):
        mensual = float(np.asarray(ds_m["precip"].sel(time=f"{ym}-01").values, dtype="float64")[i, j])
        dias = precip_d[times_d.strftime("%Y-%m") == ym][:, i, j]
        dias = dias[~np.isnan(dias)]
        assert abs(float(dias.sum()) - mensual) < 1e-2


# ─────────────────────────────────────────────────────────────────────────────
#  6 bis. Relaciones escritas en prosa: tienen que morder (criterio R-2)
#
#  Las pruebas anteriores comprueban CIFRAS sueltas. Estas comprueban las
#  RELACIONES que el informe escribe en prosa (la equivalencia entre el total
#  anual y la tasa diaria, y la atribucion de la perdida regional a una
#  estacion). Una relacion escrita solo en el texto no la muerde nadie: estas
#  dos la atan al calculo, para que cambiar el signo, la estacion o la flecha
#  en el informe ponga el test en rojo.
# ─────────────────────────────────────────────────────────────────────────────
#: Operadores que convierte "3,217 mm/dia" en "1.178,3 mm/ano" (o al reves).
_OPERADOR_IMPLICACION = r"(?:⇒|→|=>|->|×|\*\s*365|x\s*365|=)"

#: La flecha falsa, en cualquiera de las dos direcciones y con cualquier
#: operador de implicacion.
_FLECHA_FALSA = re.compile(
    rf"3,217[^.\n]{{0,60}}?{_OPERADOR_IMPLICACION}[^.\n]{{0,60}}?1\.178,3"
    rf"|1\.178,3[^.\n]{{0,60}}?{_OPERADOR_IMPLICACION}[^.\n]{{0,60}}?3,217"
)


def _linea(texto: str, prefijo: str) -> str:
    """La unica linea del informe que empieza por `prefijo`.

    Las aserciones de una relacion se aplican a SU linea, no a todo el
    documento: si el mismo texto aparece en la cabecera, el test no puede
    dar por buena una linea equivocada.
    """
    candidatas = [linea for linea in texto.splitlines() if linea.strip().startswith(prefijo)]
    assert len(candidatas) == 1, f"se esperaba una sola linea que empiece por {prefijo!r} y hay {len(candidatas)}"
    return candidatas[0]


def test_relacion_escrita_entre_el_total_anual_y_la_tasa_diaria(datos: dict[str, Any], cifras: dict[str, float]) -> None:
    """§1.2: la RELACION entre las dos cifras, tal y como esta escrita.

    El dato dice que 1.178,3 mm/ano equivalen a 3,23 mm/dia (1.178,3/365) y
    no a 3,217 mm/dia. Que las dos cifras existan no basta: la flecha que las
    une tambien tiene que ser la correcta. Si alguien reintroduce
    "3,217 mm/dia => 1.178,3 mm/ano", este test falla.
    """
    texto = texto_informe()
    # La relacion correcta esta escrita (en su linea de §1.2).
    fila = _linea(texto, "| `data/processed/ghana_regional_monthly.csv`")
    assert "1.178,3/365" in fila, "el informe debe escribir la relacion correcta (1.178,3/365)"
    assert "3,23 mm/día" in fila, "el informe debe escribir el equivalente diario (3,23 mm/día)"
    # Y la flecha falsa no, en ninguna forma (en ninguna parte del informe).
    assert "3,217 mm/día ⇒ 1.178,3 mm/año" not in texto, "el informe afirma una relacion falsa entre la tasa diaria y el total anual"
    falsas = _FLECHA_FALSA.findall(texto)
    assert not falsas, f"el informe hace depender el total anual de la tasa diaria: {falsas}"
    # Y los numeros del dato son los que dice.
    assert round(cifras["regional_anual_equiv_diaria"], 2) == 3.23
    assert round(cifras["regional_tasa_diaria_media"], 3) == 3.217


def test_atribucion_estacional_de_la_diferencia_regional(datos: dict[str, Any], cifras: dict[str, float]) -> None:
    """§1.3: la perdida regional es de la ESTACION SECA; en la humeda es ~0.

    El mes a mes se RECALCULA desde los NetCDF (no se lee del informe):
      - los meses con perdida apreciable (> 0,1 %) son de la estacion seca
        (nov-feb), y ninguno de la estacion humeda (abr-oct);
      - los meses de la estacion humeda tienen |dif| despreciable y ninguna
        celda-mes con diario=0.
    Y el informe tiene que decirlo con esos numeros: si se cambia el signo,
    la estacion o una cifra en el texto, este test falla.
    """
    texto = texto_informe()
    meses = _meses_diario_vs_mensual(datos["ds_m"], datos["ds_d"])
    seca = meses[meses["mes"].isin([11, 12, 1, 2])]
    humeda = meses[meses["mes"].isin([4, 5, 6, 7, 8, 9, 10])]

    # ── lo que dicen los datos ─────────────────────────────────────────────
    assert (seca["dif_regional_pct"] < 0).all(), "en la estacion seca el diario regional pierde frente al mensual"
    assert (humeda["dif_regional_pct"].abs() <= 0.001).all(), "en la estacion humeda la diferencia regional debe ser despreciable"
    assert (humeda["diario_cero_mensual_pos"] == 0).all(), "en la estacion humeda no puede haber celdas-mes con diario=0"
    con_perdida = set(meses.loc[meses["dif_regional_pct"] <= -0.1, "mes"])
    assert con_perdida <= {11, 12, 1, 2}, f"la perdida apreciable deberia ser solo de nov-feb, y aparece en {con_perdida}"
    # Los tres meses citados son los mas secos del ano.
    for ym in ("2024-12", "2023-12", "2024-01"):
        mes = int(ym[-2:])
        assert mes in con_perdida
        assert cifras[f"climatologia_mes_{mes:02d}"] <= 0.5, f"{ym} deberia estar entre los meses mas secos"

    # ── lo que dice el informe (en SU viñeta) ──────────────────────────────
    vineta = _linea(texto, "- **Efecto regional**:")
    assert "la pérdida es de la **estación seca** (nov–feb)" in vineta, "el informe debe atribuir la perdida regional a la estacion seca (nov-feb)"
    for ym, etiqueta in (("2024-12", "dic-2024"), ("2023-12", "dic-2023"), ("2024-01", "ene-2024")):
        dif = float(meses.loc[meses["ym"] == ym, "dif_regional_pct"].iloc[0])
        literal = f"**−{es(abs(dif), 1)} %** ({etiqueta})"
        assert literal in vineta, f"perdida regional de {etiqueta}: el dato da {literal} y el informe no la dice"
    assert "En la **estación húmeda** (abr–oct)" in vineta, "el informe debe decir que en la estacion humeda la diferencia es despreciable"
    maximo_humeda = es(float(humeda["dif_regional_pct"].abs().max()), 4)
    assert f"**≤ {maximo_humeda} %**" in vineta, f"la diferencia regional en abr-oct vale como maximo {maximo_humeda} % y el informe no lo dice"
    assert "no hay **ninguna** celda-mes con diario=0" in vineta, "el informe debe decir que en abr-oct no hay celdas-mes con diario=0"
    transicion = f"marzo es transicional (2024: **−{es(abs(cifras['dif_regional_2024_03']), 3)} %**, {int(cifras['celdas_diario_cero_2024_03'])} celdas-mes)"
    assert transicion in vineta, f"el informe debe decir el caso de transicion de marzo 2024: {transicion!r}"
    # Y la atribucion invertida de las rondas anteriores no puede volver.
    assert "en meses secos la diferencia regional es ~0" not in texto, "el informe vuelve a atribuir la perdida a la estacion humeda"


# ─────────────────────────────────────────────────────────────────────────────
#  7. Clustering exploratorio
# ─────────────────────────────────────────────────────────────────────────────
def test_clustering_exploratorio(datos: dict[str, Any]) -> None:
    """§2.4: KMeans k=5 sobre las features del notebook 0-2 (silhouette y tamaños)."""
    from sklearn.cluster import KMeans
    from sklearn.metrics import silhouette_score
    from sklearn.preprocessing import StandardScaler

    celdas = datos["celdas"]
    features = [
        "elev_mean_m",
        "gsw_occurrence_max",
        "precip_anual_mm",
        "precip_mean_mm_dia",
        "cv_seasonal",
        "month_max_precip_num",
        "humid_season_length_months",
        "precip_max_month_mm",
        "is_sink",
    ]
    matriz = celdas[features].replace([np.inf, -np.inf], np.nan).fillna(celdas[features].median(numeric_only=True))
    escalada = StandardScaler().fit_transform(matriz)
    etiquetas = KMeans(n_clusters=5, n_init=20, random_state=42).fit_predict(escalada)
    texto = texto_informe()
    assert len(etiquetas) == 12491
    assert sorted(np.bincount(etiquetas, minlength=5).tolist()) == [305, 1188, 2610, 4021, 4367]
    for literal in ("1.188", "4.367", "4.021", "2.610"):
        assert literal in texto
    afirma(texto, "silhouette del clustering", "0,304", float(silhouette_score(escalada, etiquetas)), 3, contexto="0,304")


# ─────────────────────────────────────────────────────────────────────────────
#  8. Trazabilidad: hashes
# ─────────────────────────────────────────────────────────────────────────────
def test_sha256_del_netcdf_mensual(datos: dict[str, Any]) -> None:
    """§1.1: el sha256 que registra el manifiesto es el del fichero en disco."""
    texto = texto_informe()
    sha = hashlib.sha256(MENSUAL_NC.read_bytes()).hexdigest()
    assert datos["manifest"]["chirps"]["files"][0]["sha256"] == sha
    assert f"{sha[:8]}…{sha[-6:]}" in texto


def test_sha256_del_array_de_precipitacion(datos: dict[str, Any]) -> None:
    """La nota de trazabilidad: el hash del array (los valores no cambiaron)."""
    precip = np.asarray(datos["ds_m"]["precip"].values)
    sha = hashlib.sha256(precip.tobytes()).hexdigest()
    texto = texto_informe()
    assert f"{sha[:8]}…{sha[-6:]}" in texto


# ─────────────────────────────────────────────────────────────────────────────
#  9. Barrido: ninguna cifra del informe puede quedarse sin origen
# ─────────────────────────────────────────────────────────────────────────────
#: Cifras que NO son mediciones del dato, con el motivo de cada una.
SIN_ORIGEN_ESPERADO: dict[str, str] = {
    "365": "dias por ano (definicion de precip_mean_mm_dia = precip_anual_mm / 365)",
    "42": "semilla del KMeans del notebook 0-2 (random_state=42)",
    "56": "FAO-56: nombre de un metodo, no una medicion",
    "250": "SoilGrids 250 m: nombre del producto, no una medicion",
    "30": "GLO-30 / MERIT: nombre del producto, no una medicion",
    "15": "resolucion nativa del GSW en arcsec (leida del raster)",
    "24": "24 meses de la serie diaria 2023-2024 (cobertura)",
    "44": "anos de la serie mensual 1981-2024 (cobertura)",
    "8": "vecindad de 8 del indicador sink (definicion)",
    "12": "12 meses del ano (definicion)",
    "7": "7 dias: umbral del criterio de SCOPE-001 (definicion)",
    "14": "14 dias: umbral del criterio de SCOPE-001 (definicion)",
    "20": "n_init=20 del KMeans (parametro del algoritmo)",
    "5": "umbral de 5 mm/dia del analisis de rachas (parametro)",
    "2": "segundo mes de la serie / k-3 clusters: parametro del analisis",
    "3": "3 meses de la media movil del ONI (definicion)",
    "1": "primer mes / 1 vecino: definicion",
    "0": "cero de una magnitud",
}

#: Numero en formato espanol (1.178,3 / 12.491 / 3,217 / 1,15e-07).
_RE_NUMERO = re.compile(r"(?<![\w.])([+-]?\d{1,3}(?:\.\d{3})+(?:,\d+)?(?:e[-+]?\d+)?|[+-]?\d+(?:,\d+)?(?:e[-+]?\d+)?)(?![\w])")

#: Numero en formato Python (salidas de los notebooks).
_RE_NUMERO_PY = re.compile(r"-?\d+(?:\.\d+)?(?:[eE][+-]?\d+)?")


def _valores_nodata() -> list[int]:
    """Valor nodata nativo de cada raster (leido del fichero, no escrito a mano)."""
    import rasterio

    valores: list[int] = []
    for ruta in (DEM_TIF, GSW_TIF):
        with rasterio.open(ruta) as raster:
            if raster.nodata is not None:
                valores.append(int(raster.nodata))
    return valores


def _salidas_notebooks() -> list[str]:
    """Texto de las salidas de los 3 notebooks (fuente de las cifras de ejecucion)."""
    textos: list[str] = []
    for path in sorted(NOTEBOOKS.glob("*.ipynb")):
        cuaderno = json.loads(path.read_text(encoding="utf-8"))
        for celda in cuaderno.get("cells", []):
            for salida in celda.get("outputs", []):
                if "text" in salida:
                    textos.append("".join(salida["text"]))
                elif "data" in salida and "text/plain" in salida.get("data", {}):
                    textos.append("".join(salida["data"]["text/plain"]))
    return textos


def _valores_notebooks() -> set[float]:
    """Todas las cifras que imprimen los notebooks al ejecutarse."""
    valores: set[float] = set()
    for texto in _salidas_notebooks():
        for token in _RE_NUMERO_PY.findall(texto):
            try:
                valores.add(float(token))
            except ValueError:
                continue
    return valores


def _parse_es(token: str) -> tuple[float, int]:
    """(valor, decimales) de un numero escrito en formato espanol.

    En notacion cientifica el numero de decimales no vale: se devuelve -1 y la
    comparacion pasa a tolerancia relativa.
    """
    exponente = 0
    if "e" in token:
        token, _, texto_exp = token.partition("e")
        exponente = int(texto_exp)
    signo = ""
    if token[0] in "+-":
        signo, token = token[0], token[1:]
    entero, _, decimal = token.partition(",")
    valor = float(entero.replace(".", "") + (f".{decimal}" if decimal else "")) * (-1 if signo == "-" else 1)
    decimales = len(decimal) if decimal else 0
    if exponente:
        return valor * (10**exponente), -1
    return valor, decimales


def _cifras_informe(texto: str) -> Iterator[tuple[int, str, float, int]]:
    """(linea, token, valor, decimales) de cada cifra del informe."""
    limpio = texto.replace("−", "-")  # menos unicode
    limpio = re.sub(r"§\s*\d+(?:\.\d+)?", " §", limpio)  # referencias de seccion
    limpio = re.sub(r"\((\d+),(\d+)\)", r"(\1 × \2)", limpio)  # pares de dimensiones
    limpio = re.sub(r"```.*?```", " ", limpio, flags=re.S)  # bloques de codigo
    limpio = re.sub(r"[0-9a-f]{6,}…[0-9a-f]{6,}", " sha ", limpio)  # fragmentos de sha256
    for numero, linea in enumerate(limpio.splitlines(), start=1):
        for token in _RE_NUMERO.findall(linea):
            valor, decimales = _parse_es(token)
            yield numero, token, valor, decimales


def _coincide(valor: float, decimales: int, candidatos: Iterable[float]) -> bool:
    """El numero del informe es el redondeo de alguna cifra calculada."""
    if decimales < 0:
        return any(abs(candidato - valor) <= 0.01 * abs(valor) + 1e-15 for candidato in candidatos)
    return any(round(candidato, decimales) == round(valor, decimales) for candidato in candidatos)


def test_cifras_del_informe_tienen_origen(datos: dict[str, Any], cifras: dict[str, float]) -> None:
    """Ninguna cifra del informe puede quedarse sin origen (criterio R-7).

    Una cifra esta respaldada si:
      - la recalcula este test (el diccionario `cifras`),
      - la imprime alguna salida de los notebooks,
      - o es una constante definicional documentada en `SIN_ORIGEN_ESPERADO`.
    """
    texto = texto_informe()
    candidatos = set(cifras.values())
    candidatos |= _valores_notebooks()
    # Constantes leidas del propio codigo y de los rasters: años de climatologia
    # y valores nodata nativos (DEM y GSW).
    candidatos |= {float(CLIMATOLOGY_YEARS[0]), float(CLIMATOLOGY_YEARS[1])}
    for nodo in _valores_nodata():
        candidatos |= {float(nodo), -float(nodo)}
    sin_origen: list[str] = []
    for linea, token, valor, decimales in _cifras_informe(texto):
        if token in SIN_ORIGEN_ESPERADO:
            continue
        if _coincide(valor, decimales, candidatos):
            continue
        sin_origen.append(f"linea {linea}: {token} ({valor})")
    assert not sin_origen, "cifras del informe sin origen:\n  " + "\n  ".join(sin_origen)
