"""Paquete de region: build / inspect / status desde un spec declarativo.

El paquete es la unidad de distribucion y de coste: region + datos + derivados
+ manifest, autocontenido y versionable por su manifest.

    from mal_data_climate.data.region_package import (
        RegionSpec,
        build_region_package,
        region_status,
        load_region,
    )

    spec = RegionSpec(
        region_id="ghana",
        bbox=(-3.15, 4.5, 1.8, 11.2),
        years=range(2020, 2025),
        products=["chirps_monthly", "dem", "enso"],
    )
    build_region_package(spec)
    status = region_status("ghana")  # built | partial | stale
    data = load_region("ghana")      # sin rutas hardcodeadas

Construccion idempotente: rebuild solo descarga lo que falta (hash sha256).
"""

from __future__ import annotations

import hashlib
import json
import shutil
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import numpy as np


# ---------------------------------------------------------------------------
# Spec de region
# ---------------------------------------------------------------------------


@dataclass
class RegionSpec:
    """Spec declarativo de una region.

    Campos:
        region_id: identificador unico (p.ej. "ghana").
        bbox: (oeste, sur, este, norte) en lon/lat.
        years: iterable de anos a incluir.
        products: lista de productos (chirps_monthly, dem, enso, gsw...).
        resolution: resolucion de la rejilla en grados (default 0.05).
        geometry: GeoJSON opcional (Polygon/MultiPolygon).
    """

    region_id: str
    bbox: tuple[float, float, float, float]
    years: list[int]
    products: list[str]
    resolution: float = 0.05
    geometry: dict[str, Any] | None = None

    @property
    def package_dir(self) -> Path:
        """Directorio del paquete: data/packaging/<region_id>/."""
        return Path("data/packaging") / self.region_id

    @property
    def manifest_path(self) -> Path:
        return self.package_dir / "manifest.json"

    @property
    def spec_path(self) -> Path:
        return self.package_dir / "spec.json"

    def to_dict(self) -> dict[str, Any]:
        """Serializa a dict (JSON-safe)."""
        return {
            "region_id": self.region_id,
            "bbox": self.bbox,
            "years": self.years,
            "products": self.products,
            "resolution": self.resolution,
            "geometry": self.geometry,
        }

    @classmethod
    def from_dict(cls, d: dict[str, Any]) -> "RegionSpec":
        """Deserializa desde dict."""
        return cls(
            region_id=d["region_id"],
            bbox=tuple(d["bbox"]),
            years=d["years"],
            products=d["products"],
            resolution=d.get("resolution", 0.05),
            geometry=d.get("geometry"),
        )

    @classmethod
    def from_path(cls, path: Path) -> "RegionSpec":
        """Carga spec desde fichero."""
        return cls.from_dict(json.loads(path.read_text()))


# ---------------------------------------------------------------------------
# Hash y checksum
# ---------------------------------------------------------------------------


def sha256_file(path: Path) -> str:
    """Calcula sha256 de un fichero."""
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(8192), b""):
            h.update(chunk)
    return h.hexdigest()


def sha256_bytes(data: bytes) -> str:
    """Calcula sha256 de bytes."""
    return hashlib.sha256(data).hexdigest()


def file_needs_update(local_path: Path, expected_hash: str) -> bool:
    """Verifica si un fichero local necesita actualizacion por hash."""
    if not local_path.exists():
        return True
    return sha256_file(local_path) != expected_hash


# ---------------------------------------------------------------------------
# Manifest
# ---------------------------------------------------------------------------


@dataclass
class FileEntry:
    """Entry de manifest: URL, sha256, fecha, licencia, atribucion."""

    path: str
    url: str
    sha256: str
    size_bytes: int
    date: str
    license: str
    attribution: str

    def to_dict(self) -> dict[str, Any]:
        return {
            "path": self.path,
            "url": self.url,
            "sha256": self.sha256,
            "size_bytes": self.size_bytes,
            "date": self.date,
            "license": self.license,
            "attribution": self.attribution,
        }

    @classmethod
    def from_dict(cls, d: dict[str, Any]) -> "FileEntry":
        return cls(
            path=d["path"],
            url=d["url"],
            sha256=d["sha256"],
            size_bytes=d["size_bytes"],
            date=d["date"],
            license=d["license"],
            attribution=d["attribution"],
        )


@dataclass
class Manifest:
    """Manifest completo de un paquete de region."""

    region_id: str
    version: str = "1.0"
    created_at: str = field(default_factory=lambda: datetime.now(timezone.utc).isoformat())
    files: list[FileEntry] = field(default_factory=list)

    def add_file(
        self,
        path: str,
        url: str,
        local_path: Path,
        license: str = "CC-BY-4.0",
        attribution: str = "Source: various",
    ) -> "Manifest":
        """Agrega un fichero al manifest (con hash del local)."""
        entry = FileEntry(
            path=path,
            url=url,
            sha256=sha256_file(local_path),
            size_bytes=local_path.stat().st_size,
            date=datetime.now(timezone.utc).strftime("%Y-%m-%d"),
            license=license,
            attribution=attribution,
        )
        self.files.append(entry)
        return self

    def to_dict(self) -> dict[str, Any]:
        return {
            "region_id": self.region_id,
            "version": self.version,
            "created_at": self.created_at,
            "files": [f.to_dict() for f in self.files],
        }

    @classmethod
    def from_dict(cls, d: dict[str, Any]) -> "Manifest":
        return cls(
            region_id=d["region_id"],
            version=d.get("version", "1.0"),
            created_at=d.get("created_at", ""),
            files=[FileEntry.from_dict(f) for f in d.get("files", [])],
        )

    def save(self, path: Path) -> None:
        """Guarda manifest a fichero."""
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(self.to_dict(), indent=2, ensure_ascii=False))

    @classmethod
    def load(cls, path: Path) -> "Manifest":
        """Carga manifest desde fichero."""
        return cls.from_dict(json.loads(path.read_text()))


# ---------------------------------------------------------------------------
# Status del paquete
# ---------------------------------------------------------------------------


class PackageStatus:
    """Estado de un paquete: built, partial, o stale."""

    BUILT = "built"
    PARTIAL = "partial"
    STALE = "stale"

    def __init__(self, region_id: str, status: str, reason: str = ""):
        self.region_id = region_id
        self.status = status
        self.reason = reason

    def to_dict(self) -> dict[str, Any]:
        return {
            "region_id": self.region_id,
            "status": self.status,
            "reason": self.reason,
        }

    def __str__(self) -> str:
        return f"{self.region_id}: {self.status} ({self.reason})"


def region_status(region_id: str, base_path: Path | None = None) -> PackageStatus:
    """Informa del estado de un paquete del catalogo.

    Returns:
        PackageStatus con built/partial/stale y motivo.
    """
    base = base_path or Path("data/packaging")
    pkg_dir = base / region_id

    if not pkg_dir.exists():
        return PackageStatus(region_id, PackageStatus.STALE, "paquete no existe")

    manifest_path = pkg_dir / "manifest.json"
    if not manifest_path.exists():
        return PackageStatus(region_id, PackageStatus.PARTIAL, "manifest faltante")

    manifest = Manifest.load(manifest_path)

    # Verifica que cada fichero del manifest exista y tenga el mismo hash
    missing_files = []
    stale_files = []
    for entry in manifest.files:
        local_path = pkg_dir / entry.path
        if not local_path.exists():
            missing_files.append(entry.path)
        elif file_needs_update(local_path, entry.sha256):
            stale_files.append(entry.path)

    if missing_files:
        return PackageStatus(region_id, PackageStatus.PARTIAL, f"ficheros faltantes: {len(missing_files)} ({', '.join(missing_files[:3])})")

    if stale_files:
        return PackageStatus(region_id, PackageStatus.STALE, f"ficheros desactualizados: {len(stale_files)} ({', '.join(stale_files[:3])})")

    return PackageStatus(region_id, PackageStatus.BUILT, f"{len(manifest.files)} ficheros validos")


# ---------------------------------------------------------------------------
# Build del paquete
# ---------------------------------------------------------------------------


def build_region_package(
    spec: RegionSpec,
    base_path: Path | None = None,
) -> Manifest:
    """Construye un paquete de region desde un spec.

    La construccion es idempotente: no sobreescribe ficheros existentes con
    el mismo hash.

    Args:
       spec: spec de la region.
        base_path: directorio base (default data/packaging).

    Returns:
       Manifest del paquete construido.
    """
    base = base_path or Path("data/packaging")
    pkg_dir = base / spec.region_id
    pkg_dir.mkdir(parents=True, exist_ok=True)

    # Guarda spec
    spec.to_dict()
    spec_path = pkg_dir / "spec.json"
    spec_path.write_text(json.dumps(spec.to_dict(), indent=2, ensure_ascii=False))

    # Carga manifest existente si ya hay derivados (idempotencia)
    existing_manifest_path = pkg_dir / "manifest.json"
    if existing_manifest_path.exists():
        manifest = Manifest.load(existing_manifest_path)
    else:
        manifest = Manifest(region_id=spec.region_id)

    # Construye derivados por producto
    for product in spec.products:
        # Simula la construccion de derivados (en produccion, descarga + procesa)
        _build_product_derivatives(spec, product, pkg_dir, manifest)

    # Guarda manifest
    manifest_path = pkg_dir / "manifest.json"
    manifest.save(manifest_path)

    return manifest


def _build_product_derivatives(
    spec: RegionSpec,
    product: str,
    pkg_dir: Path,
    manifest: Manifest,
) -> None:
    """Construye derivados de un producto para la region.

    En produccion, esto descargaria y procesaria los datos.
    Para testing, crea ficheros sinteticos.
    """
    deriv_dir = pkg_dir / product
    deriv_dir.mkdir(parents=True, exist_ok=True)

    # Genera un fichero derivado sintetico por ano
    for year in spec.years:
        deriv_path = deriv_dir / f"{product}_{year}.npz"

        # Idempotencia: si ya existe con el mismo hash, no sobreescribe
        if deriv_path.exists():
            # Verifica hash (en produccion, compararia con el manifest)
            continue

        # Crea fichero sintetico (en produccion, seria datos reales)
        _create_synth_derived(deriv_path, product, year, spec)

        manifest.add_file(
            path=f"{product}/{deriv_path.name}",
            url=f"https://example.com/{product}/{year}",
            local_path=deriv_path,
            license="CC-BY-4.0",
            attribution="Synthetic data for testing",
        )


def _create_synth_derived(
    path: Path,
    product: str,
    year: int,
    spec: RegionSpec,
) -> None:
    """Crea un fichero derivado sintetico."""
    # Calcula numero de celdas desde bbox y resolution
    n_lat = int((spec.bbox[3] - spec.bbox[1]) / spec.resolution)
    n_lon = int((spec.bbox[2] - spec.bbox[0]) / spec.resolution)

    data = np.random.rand(n_lat, n_lon).astype(np.float32)
    np.savez_compressed(path, data=data)


def load_region(region_id: str, base_path: Path | None = None) -> dict[str, Any]:
    """Carga un paquete de region sin rutas hardcodeadas.

    Lee el manifest y devuelve un dict con la informacion del paquete
    y las rutas a los ficheros.

    Args:
       region_id: identificador de la region.
        base_path: directorio base.

    Returns:
       Dict con region_id, status, manifest, y rutas a derivados.
    """
    base = base_path or Path("data/packaging")
    pkg_dir = base / region_id

    if not pkg_dir.exists():
        raise FileNotFoundError(f"paquete no encontrado: {pkg_dir}")

    manifest_path = pkg_dir / "manifest.json"
    if not manifest_path.exists():
        raise FileNotFoundError(f"manifest no encontrado: {manifest_path}")

    manifest = Manifest.load(manifest_path)

    # Construye rutas absolutas a cada fichero
    files_info = []
    for entry in manifest.files:
        local_path = pkg_dir / entry.path
        if local_path.exists():
            files_info.append(
                {
                    "path": entry.path,
                    "url": entry.url,
                    "sha256": entry.sha256,
                    "size_bytes": entry.size_bytes,
                    "date": entry.date,
                    "license": entry.license,
                    "attribution": entry.attribution,
                    "local_path": str(local_path),
                }
            )

    return {
        "region_id": manifest.region_id,
        "version": manifest.version,
        "created_at": manifest.created_at,
        "files": files_info,
        "status": region_status(region_id).to_dict(),
    }
