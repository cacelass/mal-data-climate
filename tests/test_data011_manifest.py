"""Tests DATA-011: el manifest de data/raw contra lo que hay en disco.

Verificacion offline (sin red): si un fichero declarado en
``data/raw/manifest.json`` no esta materializado, el test de ese dataset se
salta con el motivo; si esta, su sha256 y su tamano tienen que coincidir
con lo declarado. Un fichero presente con hash distinto es un fallo, no un
skip: eso es justo la divergencia manifest/disco que DATA-011 caza.
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
MANIFEST_PATH = ROOT / "data" / "raw" / "manifest.json"

EXPECTED_DATASETS = ("enso", "chirps", "chirps_daily", "dem", "jrc_gsw_occurrence")

#: Presupuesto de datos del proyecto (data/budget.py: 10 GB decimal).
BUDGET_BYTES = 10_000_000_000


def _load_manifest() -> dict:
    if not MANIFEST_PATH.exists():
        pytest.skip(f"no existe el manifest: {MANIFEST_PATH}")
    return json.loads(MANIFEST_PATH.read_text(encoding="utf-8"))


def _resolve(declared_path: str) -> Path:
    path = Path(declared_path)
    return path if path.is_absolute() else ROOT / path


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with open(path, "rb") as handle:
        for chunk in iter(lambda: handle.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


@pytest.fixture(scope="module")
def manifest() -> dict:
    return _load_manifest()


def test_manifest_declares_the_five_datasets(manifest: dict) -> None:
    for dataset in EXPECTED_DATASETS:
        assert dataset in manifest, f"el manifest no declara {dataset}: {sorted(manifest)}"
        assert manifest[dataset].get("files"), f"el manifest no lista ficheros para {dataset}"


@pytest.mark.parametrize("dataset", EXPECTED_DATASETS)
def test_declared_files_match_manifest(manifest: dict, dataset: str) -> None:
    entry = manifest.get(dataset)
    if entry is None:
        pytest.skip(f"dataset no declarado en el manifest: {dataset}")
    missing = []
    for record in entry["files"]:
        path = _resolve(record["path"])
        if not path.exists():
            missing.append(record["path"])
            continue
        if record.get("bytes") is not None:
            assert path.stat().st_size == record["bytes"], f"{dataset}: {record['path']} mide {path.stat().st_size} B, el manifest declara {record['bytes']} B"
        if record.get("sha256") is not None:
            assert _sha256(path) == record["sha256"], f"{dataset}: el sha256 de {record['path']} no coincide con el manifest"
    if missing:
        pytest.skip(f"{dataset}: ficheros no materializados en disco: {missing}")


def test_present_files_within_budget(manifest: dict) -> None:
    total = 0
    present = 0
    for dataset in EXPECTED_DATASETS:
        entry = manifest.get(dataset) or {}
        for record in entry.get("files", []):
            path = _resolve(record["path"])
            if path.exists():
                total += path.stat().st_size
                present += 1
    if not present:
        pytest.skip("ningun fichero del manifest esta materializado")
    assert total <= BUDGET_BYTES, f"los ficheros presentes suman {total} B (> 10 GB)"


def test_chirps_urls_use_current_cog_tree() -> None:
    pytest.importorskip("rasterio")
    from mal_data_climate.data.download.chirps import chirps_daily_url, chirps_monthly_url

    monthly = chirps_monthly_url(2024, 1)
    daily = chirps_daily_url(2024, 1, 1)
    assert monthly == "https://data.chc.ucsb.edu/products/CHIRPS/v2.0/global_monthly/cogs/chirps-v2.0.2024.01.cog"
    assert daily == "https://data.chc.ucsb.edu/products/CHIRPS/v2.0/global_daily/cogs/p05/2024/chirps-v2.0.2024.01.01.cog"
    assert "CHIRPS-2.0" not in monthly
    assert "CHIRPS-2.0" not in daily
