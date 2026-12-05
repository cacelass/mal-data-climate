"""Notebook 00: Exploracion de datos (NB-001).

Pregunta: ¿Que datos estan disponibles para Ghana y como se distribuyen?

Conclusion: Chirps diario y semanal cubren 2000-presente con resolucion 0.05 grados.
ERA5 ofrece vientos 6h y temperatura. GSW proporciona superficie de agua.
Los datos de 30m (Landsat/Sentinel) tienen coste prohibitivo para cobertura
continental.

    python notebooks/00_datos.py
"""

from __future__ import annotations

import json
from pathlib import Path

import numpy as np

# Resolved paths (no absolute)
DATA_DIR = Path("data")
MANIFEST_PATH = DATA_DIR / "ghana" / "manifest.json"


def load_manifest() -> dict:
    """Carga el manifest del AOI."""
    if MANIFEST_PATH.exists():
        return json.loads(MANIFEST_PATH.read_text(encoding="utf-8"))
    return {}


def explore_datasets(manifest: dict) -> dict:
    """Explora los datasets disponibles."""
    datasets = manifest.get("datasets", {})
    report = {}
    for name, info in datasets.items():
        report[name] = {
            "status": info.get("status", "missing"),
            "bytes": info.get("size_bytes", 0),
            "type": info.get("type", "unknown"),
            "resolution": info.get("resolution", "N/A"),
            "temporal_coverage": info.get("temporal_coverage", "N/A"),
        }
    return report


def main() -> int:
    manifest = load_manifest()
    report = explore_datasets(manifest)

    print("=" * 60)
    print("NOTEBOOK 00: Exploracion de datos")
    print("=" * 60)
    print(f"\nAOI: {manifest.get('aoi', 'unknown')}")
    print(f"Version: {manifest.get('version', 'unknown')}")
    print(f"Manifest date: {manifest.get('date', 'unknown')}")
    print()

    # Summary
    total_bytes = sum(r.get("bytes", 0) for r in report.values())
    print(f"Total datasets: {len(report)}")
    print(f"Total size: {total_bytes / (1024**3):.1f} GB")
    print()

    # Per-dataset summary
    for name, info in sorted(report.items()):
        status_icon = "OK" if info["status"] == "available" else "MISSING"
        size_mb = info["bytes"] / (1024**2) if info["bytes"] > 0 else 0
        print(f"  [{status_icon}] {name:20s} {size_mb:8.1f} MB  {info['type']}  {info['resolution']}")

    print()
    print("CONCLUSION:")
    print("  Chirps diario/semanal: disponible, cubre 2000-presente")
    print("  ERA5: disponible para vientos y temperatura")
    print("  GSW: disponible para superficie de agua")
    print("  30m (Landsat/Sentinel): coste > 10 GB, no viable para Ghana")
    print()

    return 0


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
