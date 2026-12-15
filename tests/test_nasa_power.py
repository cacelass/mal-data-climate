"""Tests HYDRO-004: cliente NASA POWER + ET0 — offline, sin red.

Fixture JSON pequeña registrada en este propio test (3 días, un fill -999).
La descarga se mockea contando llamadas a ``requests.get``. El test de
integración lee ``data/processed/nasa_power_kumasi_2020.json`` y se salta
si no existe: nunca descarga nada.
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any

import numpy as np
import pytest
import requests

from mal_data_climate.ml import nasa_power as nwp
from mal_data_climate.ml.hydrology import (
    penman_monteith_et0_from_nasa_power_series,
    penman_monteith_et_mm,
)

REPO_ROOT = Path(__file__).resolve().parents[1]
DOWNLOADED = REPO_ROOT / "data/processed/nasa_power_kumasi_2020.json"

# Fixture mínima con la forma real del endpoint point (verificado 2026-12-15):
# geometry.coordinates = [lon, lat, elevación]; values por fecha YYYYMMDD;
# fill_value -999 en header. El día 2020-01-02 lleva PRECTOTCORR=-999 (fill).
FIXTURE_PAYLOAD: dict[str, Any] = {
    "type": "Feature",
    "geometry": {"type": "Point", "coordinates": [-1.6, 6.75, 221.77]},
    "properties": {
        "parameter": {
            "T2M": {"20200101": 26.0, "20200102": 25.0, "20200103": 27.0},
            "T2M_MAX": {"20200101": 32.0, "20200102": 31.0, "20200103": 33.0},
            "T2M_MIN": {"20200101": 20.0, "20200102": 19.0, "20200103": 21.0},
            "T2MDEW": {"20200101": 18.0, "20200102": 18.0, "20200103": 19.0},
            "RH2M": {"20200101": 60.0, "20200102": -999.0, "20200103": 70.0},
            "WS2M": {"20200101": 2.0, "20200102": 2.0, "20200103": 3.0},
            "PRECTOTCORR": {"20200101": 0.0, "20200102": -999.0, "20200103": 5.0},
            "ALLSKY_SFC_SW_DWN": {"20200101": 20.0, "20200102": 18.0, "20200103": 22.0},
            "ALLSKY_SFC_LW_DWN": {"20200101": 30.0, "20200102": 29.0, "20200103": 31.0},
            "PS": {"20200101": 98.6, "20200102": 98.7, "20200103": 98.5},
            "GWETTOP": {"20200101": 0.70, "20200102": 0.71, "20200103": 0.72},
        }
    },
    "header": {
        "title": "NASA/POWER Source Native Resolution Daily Data",
        "api": {"version": "v2.10.5", "name": "POWER Daily API"},
        "sources": ["MERRA2", "SYN1DEG", "POWER"],
        "fill_value": -999.0,
        "time_standard": "LST",
        "start": "20200101",
        "end": "20200103",
    },
    "messages": [],
    "parameters": {
        "T2M": {"units": "C", "longname": "Temperature at 2 Meters"},
        "PRECTOTCORR": {"units": "mm/day", "longname": "Precipitation Corrected"},
        "ALLSKY_SFC_SW_DWN": {"units": "MJ/m^2/day", "longname": "All Sky Surface Shortwave Downward Irradiance"},
    },
    "times": {"data": 0.1, "process": 0.01},
}

FIXTURE_DATES = ["2020-01-01", "2020-01-02", "2020-01-03"]


class _FakeResponse:
    def __init__(self, payload: dict[str, Any]) -> None:
        self._payload = payload
        self.content = json.dumps(payload).encode()

    def raise_for_status(self) -> None:
        return None

    def json(self) -> dict[str, Any]:
        return self._payload


# --- URLs / rejilla ------------------------------------------------------------


def test_point_and_regional_url_builders() -> None:
    url = nwp.build_point_url(6.75, -1.6, "2020-01-01", "2020-12-31", parameters=("T2M", "RH2M"))
    assert url.startswith("https://power.larc.nasa.gov/api/temporal/daily/point?")
    assert "parameters=T2M,RH2M" in url
    assert "latitude=6.75" in url and "longitude=-1.6" in url
    assert "start=20200101" in url and "end=20201231" in url and "format=JSON" in url
    regional = nwp.build_regional_url(5.0, 7.0, -3.0, -1.0, "20200101", "20200102", parameters=("T2M",))
    assert "/daily/regional?" in regional
    assert "latitude-min=5" in regional and "longitude-max=-1" in regional
    with pytest.raises(ValueError):
        nwp.build_point_url(91.0, -1.6, "2020-01-01", "2020-01-02")
    with pytest.raises(ValueError):
        nwp.build_point_url(6.75, -1.6, "2020-01-01", "2020-01-02", parameters=())


def test_kumasi_grid_points_single_merra_cell() -> None:
    # Bbox 0,45°×0,35° < paso 0,5°: un solo centro de celda (documentado).
    points = nwp.kumasi_grid_points()
    assert len(points) == 1
    lat, lon = points[0]
    assert lat == pytest.approx(6.75) and lon == pytest.approx(-1.6)
    # Rejilla genérica mayor: centros cada 0,5° dentro del bbox.
    grid = nwp.grid_points((-3.0, 5.0, -1.0, 7.0), step_deg=0.5)
    assert ((5.25, -2.75) in grid) and ((6.75, -1.25) in grid)
    assert len(grid) == 16  # 4 latitudes × 4 longitudes
    with pytest.raises(ValueError):
        nwp.grid_points(nwp.KUMASI_BBOX, step_deg=0.0)


# --- Parseo --------------------------------------------------------------------


def test_parse_point_series_fill_to_nan_and_iso_dates() -> None:
    series = nwp.parse_point_series(FIXTURE_PAYLOAD)
    assert series.latitude == pytest.approx(6.75)
    assert series.longitude == pytest.approx(-1.6)
    assert series.elevation_m == pytest.approx(221.77)
    assert list(series.dates) == FIXTURE_DATES  # YYYYMMDD -> ISO ordenado
    assert series.variables["T2M"] == pytest.approx([26.0, 25.0, 27.0])
    precip = series.variables["PRECTOTCORR"]
    assert precip[0] == 0.0 and np.isnan(precip[1]) and precip[2] == 5.0  # -999 -> NaN
    assert np.isnan(series.variables["RH2M"][1])
    assert series.units["T2M"] == "C"
    assert "MERRA2" in series.sources


def test_parse_regional_series_features() -> None:
    payload = {
        "type": "FeatureCollection",
        "features": [
            {"type": "Feature", "geometry": {"coordinates": [-2.5, 5.0, 40.0]}, "properties": {"parameter": {"T2M": {"20200101": 26.5}}}},
            {"type": "Feature", "geometry": {"coordinates": [-1.875, 5.0, 49.0]}, "properties": {"parameter": {"T2M": {"20200101": 25.9}}}},
        ],
        "header": {"fill_value": -999.0, "sources": ["MERRA2"]},
        "parameters": {"T2M": {"units": "C", "longname": "Temperature at 2 Meters"}},
        "messages": [],
    }
    series = nwp.parse_regional_series(payload)
    assert len(series) == 2
    assert series[1].longitude == pytest.approx(-1.875)
    assert series[0].variables["T2M"][0] == pytest.approx(26.5)


def test_parse_rejects_mismatched_variable_dates() -> None:
    bad = json.loads(json.dumps(FIXTURE_PAYLOAD))
    del bad["properties"]["parameter"]["T2M"]["20200103"]
    with pytest.raises(ValueError):
        nwp.parse_point_series(bad)


# --- Descarga mockeada (contar llamadas, sin red) -------------------------------


def test_download_point_series_mocked_counts_one_call(monkeypatch: pytest.MonkeyPatch) -> None:
    calls: list[str] = []

    def fake_get(url: str, timeout: float) -> _FakeResponse:
        calls.append(url)
        assert timeout > 0
        return _FakeResponse(FIXTURE_PAYLOAD)

    monkeypatch.setattr(nwp.requests, "get", fake_get)
    series = nwp.download_point_series(6.75, -1.6, "2020-01-01", "2020-01-03", parameters=("T2M", "RH2M"), retry_backoff_s=0.0)
    assert len(calls) == 1
    assert calls[0].startswith(nwp.POINT_URL)
    assert series.payload_sha256  # sha256 del contenido recibido
    assert len(series.payload_sha256) == 64
    assert series.url == calls[0]


def test_download_retries_bounded_then_succeeds_and_exhausts(monkeypatch: pytest.MonkeyPatch) -> None:
    attempts = {"n": 0}

    def flaky_get(url: str, timeout: float) -> _FakeResponse:
        attempts["n"] += 1
        if attempts["n"] == 1:
            raise requests.ConnectionError("fallo simulado")
        return _FakeResponse(FIXTURE_PAYLOAD)

    monkeypatch.setattr(nwp.requests, "get", flaky_get)
    series = nwp.download_point_series(6.75, -1.6, "2020-01-01", "2020-01-03", parameters=("T2M",), max_retries=2, retry_backoff_s=0.0)
    assert attempts["n"] == 2
    assert series.dates[0] == "2020-01-01"

    attempts["n"] = 0

    def always_fail(url: str, timeout: float) -> _FakeResponse:
        attempts["n"] += 1
        raise requests.ConnectionError("siempre")

    monkeypatch.setattr(nwp.requests, "get", always_fail)
    with pytest.raises(requests.ConnectionError):
        nwp.download_point_series(6.75, -1.6, "2020-01-01", "2020-01-03", parameters=("T2M",), max_retries=2, retry_backoff_s=0.0)
    assert attempts["n"] == 3  # 1 intento + 2 reintentos, acotado


# --- ET0 desde series NASA POWER (hydrology, aditivo al final) -----------------


def test_et0_from_nasa_series_matches_existing_scalar_pm() -> None:
    series = nwp.parse_point_series(FIXTURE_PAYLOAD)
    dates, et0 = penman_monteith_et0_from_nasa_power_series(series.variables, list(series.dates))
    assert list(dates) == FIXTURE_DATES
    # Día 1 y 3: idéntico a la física existente (sin duplicarla).
    expected1 = penman_monteith_et_mm(26.0, 20.0, 0.60, 2.0)
    expected3 = penman_monteith_et_mm(27.0, 22.0, 0.70, 3.0)
    assert et0[0] == pytest.approx(expected1)
    assert et0[2] == pytest.approx(expected3)
    assert np.isnan(et0[1])  # RH2M = fill -999 ese día -> NaN, no un número inventado


def test_et0_from_nasa_series_fallbacks_and_date_parsing() -> None:
    # Sin T2M (media de max/min) y sin RH2M (HR desde T2MDEW, Magnus).
    variables = {
        "T2M_MAX": [32.0, 31.0],
        "T2M_MIN": [20.0, 19.0],
        "T2MDEW": [18.0, 18.0],
        "ALLSKY_SFC_SW_DWN": [20.0, 18.0],
        "WS2M": [2.0, 2.0],
    }
    dates, et0 = penman_monteith_et0_from_nasa_power_series(variables, ["20200101", "2020-01-02"])  # YYYYMMDD e ISO
    assert list(dates) == ["2020-01-01", "2020-01-02"]

    def es(t: float) -> float:
        return 0.6108 * float(np.exp(17.27 * t / (t + 237.3)))

    rh1 = es(18.0) / es(26.0)
    assert et0[0] == pytest.approx(penman_monteith_et_mm(26.0, 20.0, rh1, 2.0))


def test_et0_from_nasa_series_rejects_bad_inputs() -> None:
    good = {"T2M": [26.0], "RH2M": [60.0], "ALLSKY_SFC_SW_DWN": [20.0], "WS2M": [2.0]}
    with pytest.raises(ValueError):  # fecha ISO inválida
        penman_monteith_et0_from_nasa_power_series(good, ["2020-13-01"])
    with pytest.raises(ValueError):  # longitudes distintas
        penman_monteith_et0_from_nasa_power_series(good, ["2020-01-01", "2020-01-02"])
    with pytest.raises(ValueError):  # fechas no crecientes
        penman_monteith_et0_from_nasa_power_series({"T2M": [26.0, 26.0], "RH2M": [60.0, 60.0], "ALLSKY_SFC_SW_DWN": [20.0, 20.0]}, ["2020-01-02", "2020-01-01"])
    with pytest.raises(ValueError):  # falta la radiación solar
        penman_monteith_et0_from_nasa_power_series({"T2M": [26.0], "RH2M": [60.0]}, ["2020-01-01"])


# --- Guardado con procedencia / carga -------------------------------------------


def test_save_and_load_roundtrip_provenance(tmp_path: Path) -> None:
    series = nwp.parse_point_series(FIXTURE_PAYLOAD, url="https://example.test/point", payload_sha256="a" * 64)
    out = tmp_path / "nasa_power_kumasi_2020.json"
    provenance = nwp.save_series_file(
        (series,),
        out,
        bbox=nwp.KUMASI_BBOX,
        start="2020-01-01",
        end="2020-01-03",
        variables=("T2M", "PRECTOTCORR"),
        model_variables=("GWETTOP",),
    )
    raw = json.loads(out.read_text(encoding="utf-8"))
    assert raw["provenance"]["bbox_wgs84"] == list(nwp.KUMASI_BBOX)
    assert raw["provenance"]["points"][0]["payload_sha256"] == "a" * 64
    assert "GWETTOP" in raw["provenance"]["model_variables"]
    assert "no" in raw["provenance"]["model_variables_note"]  # etiquetado modelo, no observación
    assert raw["points"][0]["variables"]["PRECTOTCORR"][1] is None  # NaN -> null JSON válido
    assert provenance["sha256"] == hashlib.sha256(out.read_bytes()).hexdigest()
    loaded = nwp.load_series_file(out)
    assert np.isnan(loaded[0].variables["PRECTOTCORR"][1])
    assert loaded[0].variables["T2M"] == pytest.approx([26.0, 25.0, 27.0])
    assert loaded[0].url == "https://example.test/point"


def test_demo_internal_consistency_without_openmeteo(tmp_path: Path) -> None:
    # Caché = fixture guardada: el demo la reutiliza y NO toca la red.
    out = tmp_path / "nasa.json"
    fixture_series = nwp.parse_point_series(FIXTURE_PAYLOAD)
    nwp.save_series_file(
        (fixture_series,),
        out,
        bbox=nwp.KUMASI_BBOX,
        start="2020-01-01",
        end="2020-01-03",
        variables=tuple(fixture_series.variables),
        model_variables=("GWETTOP", "GWETROOT"),
    )
    text = nwp.run_demo(out_path=out, openmeteo_path=tmp_path / "no_existe.json")
    assert "NASA POWER" in text
    assert "GWET" in text  # etiquetado modelo en la salida del demo
    assert out.exists()


# --- Integración con la descarga real (skip si falta) ----------------------------


@pytest.mark.skipif(not DOWNLOADED.exists(), reason=f"sin descarga real: {DOWNLOADED} (ejecuta el --demo con red)")
def test_downloaded_kumasi_2020_file() -> None:
    loaded = nwp.load_series_file(DOWNLOADED)
    assert len(loaded) >= 1
    series = loaded[0]
    assert series.dates[0] == "2020-01-01" and series.dates[-1] == "2020-12-31"
    assert len(series.dates) == 366  # 2020 bisiesto
    for var in ("PRECTOTCORR", "T2M", "T2M_MAX", "T2M_MIN", "RH2M", "WS2M", "ALLSKY_SFC_SW_DWN"):
        assert var in series.variables, var
    _dates, et0 = penman_monteith_et0_from_nasa_power_series(series.variables, list(series.dates))
    finite = et0[np.isfinite(et0)]
    assert finite.size >= 360
    assert 1.0 < float(np.mean(finite)) < 7.0  # orden de magnitud ET0 tropical, sin fijar el valor
