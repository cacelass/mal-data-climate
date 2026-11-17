"""Tests para el paquete de region (GLOBAL-003).

Todos los tests usan tmp_path: sin red, sin crudos.
"""

from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pytest

from mal_data_climate.data.region_package import (
    FileEntry,
    Manifest,
    PackageStatus,
    RegionSpec,
    build_region_package,
    load_region,
    region_status,
    sha256_bytes,
    sha256_file,
    file_needs_update,
)


# ---------------------------------------------------------------------------
# Criterio 1: CLI construye paquete desde spec
# ---------------------------------------------------------------------------


class TestBuildFromSpec:
    """Criterio 1: dado un spec de region, la CLI lo construye."""

    def test_build_construye_directorio_y_manifest(self, tmp_path: Path):
        """build_region_package crea el directorio, spec.json y manifest."""
        spec = RegionSpec(
            region_id="test_region",
            bbox=(-3.15, 4.5, 1.8, 11.2),
            years=[2020, 2021],
            products=["chirps_monthly"],
        )

        manifest = build_region_package(spec, base_path=tmp_path)

        pkg_dir = tmp_path / "test_region"
        assert pkg_dir.exists()
        assert (pkg_dir / "spec.json").exists()
        assert (pkg_dir / "manifest.json").exists()

        # Verifica que el spec se guardo correctamente
        loaded_spec = RegionSpec.from_path(pkg_dir / "spec.json")
        assert loaded_spec.region_id == "test_region"
        assert loaded_spec.bbox == (-3.15, 4.5, 1.8, 11.2)
        assert loaded_spec.years == [2020, 2021]
        assert loaded_spec.products == ["chirps_monthly"]

    def test_build_crea_derivados_por_producto(self, tmp_path: Path):
        """Cada producto genera derivados por ano."""
        spec = RegionSpec(
            region_id="test_derived",
            bbox=(-3.15, 4.5, 1.8, 11.2),
            years=[2020, 2021, 2022],
            products=["chirps_monthly", "enso"],
        )

        manifest = build_region_package(spec, base_path=tmp_path)

        # Verifica derivados
        for year in [2020, 2021, 2022]:
            for product in ["chirps_monthly", "enso"]:
                deriv_path = tmp_path / "test_derived" / product / f"{product}_{year}.npz"
                assert deriv_path.exists(), f"derivado faltante: {deriv_path}"

    def test_manifest_registra_archivos(self, tmp_path: Path):
        """El manifest registra cada archivo con path, url, sha256, fecha."""
        spec = RegionSpec(
            region_id="test_manifest",
            bbox=(-3.15, 4.5, 1.8, 11.2),
            years=[2020],
            products=["chirps_monthly"],
        )

        manifest = build_region_package(spec, base_path=tmp_path)

        assert len(manifest.files) > 0
        for entry in manifest.files:
            assert entry.path
            assert entry.url
            assert entry.sha256
            assert entry.size_bytes > 0
            assert entry.date
            assert entry.license
            assert entry.attribution


# ---------------------------------------------------------------------------
# Criterio 2: idempotencia
# ---------------------------------------------------------------------------


class TestIdempotencia:
    """Criterio 2: repetir build no vuelve a descargar lo que ya esta."""

    def test_rebuild_no_sobreescribe_mismo_hash(self, tmp_path: Path):
        """Rebuild el mismo spec no cambia los ficheros existentes."""
        spec = RegionSpec(
            region_id="test_idem",
            bbox=(-3.15, 4.5, 1.8, 11.2),
            years=[2020],
            products=["chirps_monthly"],
        )

        # Primera construccion
        m1 = build_region_package(spec, base_path=tmp_path)
        pkg_dir = tmp_path / "test_idem"

        # Guarda hashes originales
        hashes_before = {}
        for entry in m1.files:
            local_path = pkg_dir / entry.path
            hashes_before[entry.path] = sha256_file(local_path)

        # Segunda construccion (idempotente)
        m2 = build_region_package(spec, base_path=tmp_path)

        # Los hashes no cambiaron
        for entry in m2.files:
            local_path = pkg_dir / entry.path
            assert hashes_before[entry.path] == sha256_file(local_path)

        # Mismo numero de archivos
        assert len(m1.files) == len(m2.files)


# ---------------------------------------------------------------------------
# Criterio 3: status (built / partial / stale)
# ---------------------------------------------------------------------------


class TestStatus:
    """Criterio 3: status informa de cada paquete: built/partial/stale."""

    def test_status_built(self, tmp_path: Path):
        """Paquete completo -> status built."""
        spec = RegionSpec(
            region_id="test_status_built",
            bbox=(-3.15, 4.5, 1.8, 11.2),
            years=[2020],
            products=["chirps_monthly"],
        )
        build_region_package(spec, base_path=tmp_path)

        status = region_status("test_status_built", base_path=tmp_path)
        assert status.status == PackageStatus.BUILT

    def test_status_partial_sin_manifest(self, tmp_path: Path):
        """Sin manifest -> status partial."""
        pkg_dir = tmp_path / "test_partial_no_manifest"
        pkg_dir.mkdir()

        status = region_status("test_partial_no_manifest", base_path=tmp_path)
        assert status.status == PackageStatus.PARTIAL
        assert "manifest" in status.reason.lower()

    def test_status_partial_fichero_faltante(self, tmp_path: Path):
        """Con manifest pero fichero faltante -> status partial."""
        spec = RegionSpec(
            region_id="test_partial_missing",
            bbox=(-3.15, 4.5, 1.8, 11.2),
            years=[2020],
            products=["chirps_monthly"],
        )
        build_region_package(spec, base_path=tmp_path)

        # Borra un fichero derivado
        deriv_path = tmp_path / "test_partial_missing" / "chirps_monthly" / "chirps_monthly_2020.npz"
        deriv_path.unlink()

        status = region_status("test_partial_missing", base_path=tmp_path)
        assert status.status == PackageStatus.PARTIAL
        assert "faltante" in status.reason.lower() or "missing" in status.reason.lower()

    def test_status_no_existe(self, tmp_path: Path):
        """Paquete que no existe -> status stale."""
        status = region_status("no_existe", base_path=tmp_path)
        assert status.status == PackageStatus.STALE
        assert "no existe" in status.reason.lower()


# ---------------------------------------------------------------------------
# Criterio 4: manifest con URL, sha256, fecha, licencia, atribucion
# ---------------------------------------------------------------------------


class TestManifest:
    """Criterio 4: el manifest registra URL, sha256, fecha, licencia y atribucion."""

    def test_file_entry_to_dict_roundtrip(self):
        """FileEntry se serializa y deserializa correctamente."""
        entry = FileEntry(
            path="chirps/chirps_2020.npz",
            url="https://example.com/chirps/2020",
            sha256=sha256_bytes(b"test data"),
            size_bytes=1024,
            date="2024-01-01",
            license="CC-BY-4.0",
            attribution="CHIRPS v2.0",
        )
        d = entry.to_dict()
        restored = FileEntry.from_dict(d)
        assert restored.path == entry.path
        assert restored.url == entry.url
        assert restored.sha256 == entry.sha256
        assert restored.size_bytes == entry.size_bytes
        assert restored.license == entry.license
        assert restored.attribution == entry.attribution

    def test_manifest_save_load(self, tmp_path: Path):
        """Manifest se guarda y carga correctamente."""
        manifest = Manifest(region_id="test_manifest_save")
        deriv_path = tmp_path / "test.txt"
        deriv_path.write_text("test data")
        manifest.add_file(
            path="test.txt",
            url="https://example.com/test",
            local_path=deriv_path,
            license="MIT",
            attribution="Test",
        )

        manifest_path = tmp_path / "manifest.json"
        manifest.save(manifest_path)

        loaded = Manifest.load(manifest_path)
        assert loaded.region_id == manifest.region_id
        assert len(loaded.files) == 1
        assert loaded.files[0].sha256 == manifest.files[0].sha256


# ---------------------------------------------------------------------------
# Criterio 5: load_region sin rutas hardcodeadas
# ---------------------------------------------------------------------------


class TestLoadRegion:
    """Criterio 5: derivados se leen con load_region(id) sin rutas hardcodeadas."""

    def test_load_region_devuelve_info_y_rutas(self, tmp_path: Path):
        """load_region devuelve info del paquete y rutas locales a derivados."""
        spec = RegionSpec(
            region_id="test_load",
            bbox=(-3.15, 4.5, 1.8, 11.2),
            years=[2020],
            products=["chirps_monthly"],
        )
        build_region_package(spec, base_path=tmp_path)

        data = load_region("test_load", base_path=tmp_path)

        assert data["region_id"] == "test_load"
        assert len(data["files"]) > 0
        for f in data["files"]:
            assert "local_path" in f
            assert Path(f["local_path"]).exists()
            assert "sha256" in f
            assert "license" in f

    def test_load_region_no_existe(self, tmp_path: Path):
        """load_region lanza FileNotFoundError para paquete inexistente."""
        with pytest.raises(FileNotFoundError):
            load_region("no_existe", base_path=tmp_path)

    def test_load_region_incluye_status(self, tmp_path: Path):
        """load_region incluye status del paquete."""
        spec = RegionSpec(
            region_id="test_load_status",
            bbox=(-3.15, 4.5, 1.8, 11.2),
            years=[2020],
            products=["chirps_monthly"],
        )
        build_region_package(spec, base_path=tmp_path)

        data = load_region("test_load_status", base_path=tmp_path)
        assert "status" in data
        assert data["status"]["status"] == PackageStatus.BUILT


# ---------------------------------------------------------------------------
# Helpers: sha256, file_needs_update
# ---------------------------------------------------------------------------


class TestHelpers:
    """Tests para funciones helper (sha256, file_needs_update)."""

    def test_sha256_bytes(self):
        """sha256_bytes calcula correctamente."""
        h = sha256_bytes(b"hello")
        import hashlib

        expected = hashlib.sha256(b"hello").hexdigest()
        assert h == expected

    def test_sha256_file(self, tmp_path: Path):
        """sha256_file calcula hash de un fichero."""
        f = tmp_path / "test.txt"
        f.write_text("hello world")
        h = sha256_file(f)
        import hashlib

        expected = hashlib.sha256(b"hello world").hexdigest()
        assert h == expected

    def test_file_needs_update_nuevo(self, tmp_path: Path):
        """Fichero nuevo -> needs_update=True."""
        f = tmp_path / "new.txt"
        assert file_needs_update(f, "any_hash") is True

    def test_file_needs_update_mismo_hash(self, tmp_path: Path):
        """Fichero con mismo hash -> needs_update=False."""
        f = tmp_path / "same.txt"
        f.write_text("test data")
        h = sha256_file(f)
        assert file_needs_update(f, h) is False

    def test_file_needs_update_diferente_hash(self, tmp_path: Path):
        """Fichero con hash diferente -> needs_update=True."""
        f = tmp_path / "diff.txt"
        f.write_text("test data")
        assert file_needs_update(f, "wrong_hash") is True
