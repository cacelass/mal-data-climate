"""Indices ENSO de NOAA PSL: ONI y Nino 3.4.

Dos ficheros de texto plano, sin autenticacion:

- ``oni.data``    → ONI (Oceanic Nino Index), ya es una anomalia: media
  movil de 3 meses de las anomalias de SST en Nino 3.4.
- ``nina34.data`` → SST **absoluta** de Nino 3.4 en grados Celsius. La
  anomalia se calcula aqui contra la climatologia 1991-2020, que es lo que
  hace falta para correlacionar con la precipitacion.

El formato es identico en los dos: primera linea con el rango de anos
("1950  2026"), despues una linea por ano con los 12 valores, y al final
lineas de pie (y valores -99.9 donde no hay dato).
"""

from __future__ import annotations

import re
from pathlib import Path

import numpy as np
import pandas as pd

from mal_data_climate.data.download.base import download_file, write_manifest_entry

ONI_URL = "https://psl.noaa.gov/data/correlation/oni.data"
NINA34_URL = "https://psl.noaa.gov/data/correlation/nina34.data"

ONI_SOURCE = "https://psl.noaa.gov/data/correlation/oni.data"
NINA34_SOURCE = "https://psl.noaa.gov/data/correlation/nina34.data"
NOAA_LICENSE = "Public domain (NOAA PSL)"
NOAA_ATTRIBUTION = "NOAA Physical Sciences Laboratory — https://psl.noaa.gov/data/correlation/"

#: Valor centinela del fichero original para "sin dato".
MISSING_VALUE = -99.9

#: Climatologia de referencia para la anomalia de Nino 3.4 (normal WMO).
CLIMATOLOGY_YEARS = (1991, 2020)

_YEAR_RANGE = re.compile(r"^\s*\d{4}\s+\d{4}\s*$")
_NUMBER = re.compile(r"^[-+]?\d*\.?\d+$")


def parse_series_text(text: str) -> pd.DataFrame:
    """Parsea el formato de NOAA PSL: columnas year, month, value.

    Se para en la primera linea no numerica (el pie del fichero) y salta la
    cabecera con el rango de anos.
    """
    rows: list[tuple[int, int, float]] = []
    current_year: int | None = None
    current_month = 0
    for raw_line in text.splitlines():
        line = raw_line.strip()
        if not line or _YEAR_RANGE.match(line):
            continue
        parts = line.split()
        if len(parts) >= 2 and parts[0].isdigit() and len(parts[0]) == 4:
            current_year = int(parts[0])
            current_month = 0
            values = parts[1:]
        else:
            values = parts
        if not all(_NUMBER.match(value) for value in values):
            break  # pie de fichero
        if current_year is None:
            continue
        for value in values:
            current_month += 1
            if current_month > 12:
                break  # el fichero tiene 12 valores por año
            rows.append((current_year, current_month, float(value)))

    frame = pd.DataFrame(rows, columns=["year", "month", "value"])
    frame["value"] = frame["value"].mask(frame["value"] <= MISSING_VALUE)
    return frame


def nina34_anomaly(frame: pd.DataFrame, years: tuple[int, int] = CLIMATOLOGY_YEARS) -> pd.Series:
    """Anomalia de SST contra la climatologia mensual del periodo dado."""
    start, end = years
    reference = frame[(frame["year"] >= start) & (frame["year"] <= end)]
    climatology = reference.groupby("month")["value"].mean()
    return frame["value"] - frame["month"].map(climatology)


def download_oni(out_path: Path | str, *, force: bool = False) -> Path:
    """Descarga el ONI y lo deja como CSV (year, month, oni)."""
    destination = Path(out_path)
    raw = destination.with_suffix(".data")
    download_file(ONI_URL, raw, force=force)
    frame = parse_series_text(raw.read_text(encoding="utf-8", errors="replace"))
    destination.parent.mkdir(parents=True, exist_ok=True)
    frame.rename(columns={"value": "oni"}).to_csv(destination, index=False)
    return destination


def download_nina34(out_path: Path | str, *, force: bool = False) -> Path:
    """Descarga Nino 3.4 y lo deja como CSV (year, month, sst_c, sst_anom_c).

    El fichero de origen trae la SST absoluta; la anomalia se calcula contra
    la climatologia 1991-2020.
    """
    destination = Path(out_path)
    raw = destination.with_suffix(".data")
    download_file(NINA34_URL, raw, force=force)
    frame = parse_series_text(raw.read_text(encoding="utf-8", errors="replace"))
    frame["sst_anom_c"] = nina34_anomaly(frame)
    frame = frame.rename(columns={"value": "sst_c"})
    destination.parent.mkdir(parents=True, exist_ok=True)
    frame[["year", "month", "sst_c", "sst_anom_c"]].to_csv(destination, index=False)
    return destination


def download_enso(directory: Path | str, *, force: bool = False) -> list[Path]:
    """Descarga ONI y Nino 3.4 a un directorio y registra el manifest.

    Devuelve los dos CSV en el orden [oni.csv, nina34.csv].
    """
    target = Path(directory)
    target.mkdir(parents=True, exist_ok=True)
    oni = download_oni(target / "oni.csv", force=force)
    nina = download_nina34(target / "nina34.csv", force=force)
    write_manifest_entry(
        "enso",
        source_url=ONI_SOURCE,
        bbox=None,
        crs=None,
        license_=NOAA_LICENSE,
        attribution=NOAA_ATTRIBUTION,
        files=[oni, nina],
    )
    return [oni, nina]


def read_oni(path: Path | str) -> pd.DataFrame:
    """Lee el CSV del ONI (year, month, oni)."""
    return pd.read_csv(path)


def read_nina34(path: Path | str) -> pd.DataFrame:
    """Lee el CSV de Nino 3.4 (year, month, sst_c, sst_anom_c)."""
    return pd.read_csv(path)
