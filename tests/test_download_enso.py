"""Tests de los indices ENSO de NOAA PSL (offline salvo los marcados)."""

from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from mal_data_climate.data.download import enso as enso_module
from mal_data_climate.data.download.enso import (
    download_enso,
    download_nina34,
    download_oni,
    nina34_anomaly,
    parse_series_text,
    read_nina34,
    read_oni,
)

# Formato real de NOAA PSL: cabecera con el rango, filas por año y pie.
ONI_FIXTURE = """ 1950         2024
1950  -1.32 -1.20 -1.12 -1.08 -1.10 -0.90 -0.62   -0.57  -0.56  -0.62  -0.66 -0.79
1951  -0.66 -0.36 -0.04  0.16  0.27  0.50  0.71    0.90   1.02   1.03   0.96  0.71
2023  -0.55 -0.33 -0.11  0.19  0.46  0.73  1.00    1.25   1.50   1.74   1.90  1.99
2024   1.84  1.53  1.18  0.77  0.43  0.18  0.06   -0.04  -0.12  -0.19  -0.29 -0.43
  -99.9
 ONI from CPC
  Provided by NOAA/PSL
"""

NINA34_FIXTURE = """  1950        2024
 1950    25.76   25.78   26.54   26.76   26.83   27.00   26.93   26.57   26.15   26.47   26.03   26.19
 1991    26.60   26.50   26.60   26.70   26.80   26.90   26.70   26.60   26.50   26.60   26.50   26.60
 1992    27.60   27.50   27.60   27.70   27.80   27.90   27.70   27.60   27.50   27.60   27.50   27.60
 2024    28.81   28.65   28.65   28.99   28.68   28.40   28.12   27.68   27.33   27.38   27.29   26.72
  -99.99
  NINA34
"""


# ─────────────────────────────────────────────────────────────────────────────
#  Parseo
# ─────────────────────────────────────────────────────────────────────────────
def test_parse_series_text_shape() -> None:
    frame = parse_series_text(ONI_FIXTURE)
    assert list(frame.columns) == ["year", "month", "value"]
    # 4 años completos (1950, 1951, 2023, 2024)
    assert len(frame) == 48


def test_parse_series_text_values() -> None:
    frame = parse_series_text(ONI_FIXTURE)
    first = frame[(frame["year"] == 1950) & (frame["month"] == 1)]
    assert first.iloc[0]["value"] == pytest.approx(-1.32)
    last = frame[(frame["year"] == 2024) & (frame["month"] == 12)]
    assert last.iloc[0]["value"] == pytest.approx(-0.43)


def test_parse_series_text_skips_header_and_footer() -> None:
    frame = parse_series_text(ONI_FIXTURE)
    assert frame["year"].min() == 1950
    assert frame["year"].max() == 2024
    assert not frame["year"].eq(2026).any()


def test_parse_series_text_missing_values_are_nan() -> None:
    frame = parse_series_text(" 1950  1951\n1950  0.10 -99.90\n")
    values = frame["value"].tolist()
    assert values[0] == pytest.approx(0.10)
    assert np.isnan(values[1])


def test_parse_series_text_continuation_line() -> None:
    """La linea suelta con el ultimo valor continua el año anterior."""
    frame = parse_series_text(ONI_FIXTURE)
    assert frame[(frame["year"] == 2024) & (frame["month"] == 12)].iloc[0]["value"] == pytest.approx(-0.43)


# ─────────────────────────────────────────────────────────────────────────────
#  Anomalia de Nino 3.4
# ─────────────────────────────────────────────────────────────────────────────
def test_nina34_anomaly_is_zero_over_the_baseline() -> None:
    frame = parse_series_text(NINA34_FIXTURE)
    anomaly = nina34_anomaly(frame, years=(1991, 1992))
    baseline = frame[frame["year"].isin([1991, 1992])]
    # la climatologia es la referencia: su anomalia media es 0 mes a mes
    grouped = anomaly[baseline.index].groupby(baseline["month"]).mean()
    assert grouped.abs().max() < 1e-9


def test_nina34_anomaly_sign() -> None:
    frame = parse_series_text(NINA34_FIXTURE)
    anomaly = nina34_anomaly(frame, years=(1991, 1992))
    warm = frame[(frame["year"] == 2024) & (frame["month"] == 1)].index[0]
    assert anomaly[warm] > 0


# ─────────────────────────────────────────────────────────────────────────────
#  Descarga (con el fichero de origen simulado)
# ─────────────────────────────────────────────────────────────────────────────
def test_download_oni_writes_csv(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    def fake_download(url: str, dest: Path | str, **kwargs: object) -> Path:
        assert url == enso_module.ONI_URL
        Path(dest).write_text(ONI_FIXTURE, encoding="utf-8")
        return Path(dest)

    monkeypatch.setattr(enso_module, "download_file", fake_download)
    out = tmp_path / "oni.csv"
    result = download_oni(out)

    assert result == out
    frame = read_oni(out)
    assert list(frame.columns) == ["year", "month", "oni"]
    assert len(frame) == 48
    assert frame["oni"].iloc[0] == pytest.approx(-1.32)


def test_download_nina34_writes_csv(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    def fake_download(url: str, dest: Path | str, **kwargs: object) -> Path:
        assert url == enso_module.NINA34_URL
        Path(dest).write_text(NINA34_FIXTURE, encoding="utf-8")
        return Path(dest)

    monkeypatch.setattr(enso_module, "download_file", fake_download)
    out = tmp_path / "nina34.csv"
    result = download_nina34(out)

    assert result == out
    frame = read_nina34(out)
    assert list(frame.columns) == ["year", "month", "sst_c", "sst_anom_c"]
    assert frame["sst_c"].iloc[0] == pytest.approx(25.76)
    assert frame["sst_anom_c"].notna().all()


def test_read_oni_returns_dataframe(tmp_path: Path) -> None:
    path = tmp_path / "oni.csv"
    pd.DataFrame({"year": [2020], "month": [1], "oni": [0.5]}).to_csv(path, index=False)
    frame = read_oni(path)
    assert isinstance(frame, pd.DataFrame)
    assert frame["oni"].iloc[0] == 0.5


# ─────────────────────────────────────────────────────────────────────────────
#  Integracion (requiere red) — no corre en `make test`
# ─────────────────────────────────────────────────────────────────────────────
@pytest.mark.integration
def test_download_enso_writes_both_csvs_and_manifest(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    def fake_download(url: str, dest: Path | str, **kwargs: object) -> Path:
        fixture = ONI_FIXTURE if url == enso_module.ONI_URL else NINA34_FIXTURE
        Path(dest).write_text(fixture, encoding="utf-8")
        return Path(dest)

    monkeypatch.setattr(enso_module, "download_file", fake_download)

    out_dir = tmp_path / "enso"
    written = download_enso(out_dir)

    assert [path.name for path in written] == ["oni.csv", "nina34.csv"]
    assert (out_dir / "oni.csv").exists()
    assert (out_dir / "nina34.csv").exists()

    manifest = json.loads((tmp_path / "data" / "raw" / "manifest.json").read_text(encoding="utf-8"))
    entry = manifest["enso"]
    assert entry["source_url"] == enso_module.ONI_SOURCE
    assert [record["path"].split("/")[-1] for record in entry["files"]] == ["oni.csv", "nina34.csv"]
    assert all(record["sha256"] for record in entry["files"])


def test_download_oni_real(tmp_path: Path) -> None:
    out = tmp_path / "oni.csv"
    download_oni(out)
    frame = read_oni(out)
    assert list(frame.columns) == ["year", "month", "oni"]
    assert len(frame) > 500
    assert frame["oni"].abs().max() > 2.0


@pytest.mark.integration
def test_download_nina34_real(tmp_path: Path) -> None:
    out = tmp_path / "nina34.csv"
    download_nina34(out)
    frame = read_nina34(out)
    assert list(frame.columns) == ["year", "month", "sst_c", "sst_anom_c"]
    assert frame["sst_c"].max() > 25.0
    assert frame["sst_anom_c"].abs().max() > 1.0
