"""Mapa del contrato de integracion mal-data-climate <-> mal-commonlib.

mal-data-climate es el banco de EDA (este repo, submodulo del monorepo);
la produccion es mal-core + mal-commonlib, que ya tienen los loaders con
firma load_<dataset>(aoi, *, cache_dir=None) y dict DOWNLOADER.

Este modulo fija el mapa dataset -> loader, unidades, nodata y claves de
manifest, y un check que falla si el contrato deriva.

    from mal_data_climate.integration.contract_map import (
        CONTRACT,
        verify_contract,
        make_integration_check,
    )

    # Verificar contrato actual
    result = verify_contract()
    if not result["valid"]:
        print(f"Contract invalid: {result['errors']}")

    # Comprobar cambios
    make_integration_check()
"""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


# ---------------------------------------------------------------------------
# Contrato de integracion
# ---------------------------------------------------------------------------


@dataclass
class DatasetContract:
    """Contrato de un dataset: loader, unidades, nodata, rejilla, cache_dir."""

    dataset: str  # e.g. "chirps_monthly"
    module: str  # e.g. "mal_commonlib.data.loaders.chirps"
    loader_func: str  # e.g. "load_chirps_rainfall_daily"
    units: str  # e.g. "mm/month"
    nodata: float | None  # e.g. -9999.0
    grid_resolution: str  # e.g. "0.05 degrees"
    cache_dir: str | None = None  # e.g. None (uses default)
    manifest_keys: list[str] = field(default_factory=list)
    decision: str = "accepted"  # accepted, adapt_here, adapt_there, discarded
    decision_reason: str = ""


@dataclass
class ContractMap:
    """Mapa completo del contrato de integracion."""

    contracts: list[DatasetContract] = field(default_factory=list)
    gaps: list[dict[str, Any]] = field(default_factory=list)
    contract_hash: str = ""
    verified_at: str = ""

    def add_contract(self, contract: DatasetContract) -> "ContractMap":
        self.contracts.append(contract)
        return self

    def add_gap(
        self,
        producer: str,
        consumer: str,
        missing: str,
        decision: str,
        reason: str,
    ) -> "ContractMap":
        self.gaps.append(
            {
                "producer": producer,
                "consumer": consumer,
                "missing": missing,
                "decision": decision,
                "reason": reason,
            }
        )
        return self

    def compute_hash(self) -> str:
        """Computa un hash del contrato (para detectar cambios)."""
        content = json.dumps(
            [c.__dict__ for c in self.contracts],
            sort_keys=True,
            default=str,
        )
        self.contract_hash = hashlib.sha256(content.encode()).hexdigest()
        self.verified_at = datetime.now(timezone.utc).isoformat()
        return self.contract_hash

    def verify(self) -> dict[str, Any]:
        """Verifica el contrato.

        Returns:
            Dict con valid, errors, warnings.
        """
        result: dict[str, Any] = {
            "valid": True,
            "errors": [],
            "warnings": [],
            "contracts_count": len(self.contracts),
            "gaps_count": len(self.gaps),
            "contract_hash": self.compute_hash(),
            "verified_at": self.verified_at,
        }

        # Verificar que cada contract tiene campos requeridos
        for c in self.contracts:
            if not c.dataset:
                result["errors"].append(f"Contract sin dataset: {c.module}")
                result["valid"] = False
            if not c.module:
                result["errors"].append(f"Contract sin modulo: {c.dataset}")
                result["valid"] = False
            if not c.loader_func:
                result["errors"].append(f"Contract sin loader_func: {c.dataset}")
                result["valid"] = False

        # Verificar que no hay contratos con decision "discarded" sin razon
        for c in self.contracts:
            if c.decision == "discarded" and not c.decision_reason:
                result["warnings"].append(f"Contract descartado sin razon: {c.dataset}")

        # Verificar que los gaps tienen decision valida
        for gap in self.gaps:
            if gap["decision"] not in ["adapt_here", "adapt_there", "discarded"]:
                result["warnings"].append(f"Gap con decision invalida: {gap['missing']}")

        return result

    def save_reference(self, path: str | Path) -> None:
        """Guarda el contrato como referencia markdown."""
        path = Path(path)
        path.parent.mkdir(parents=True, exist_ok=True)

        lines = [
            "# Mapa de integracion mal-data-climate <-> mal-commonlib",
            f"**Generado:** {datetime.now(timezone.utc).isoformat()}",
            f"**Hash del contrato:** `{self.contract_hash}`",
            "",
            "## Tabla de contratos",
            "| Dataset | Modulo | Loader | Unidades | Nodata | Rejilla | Decision |",
            "|---------|--------|--------|----------|--------|---------|----------|",
        ]

        for c in self.contracts:
            lines.append(f"| {c.dataset} | {c.module} | {c.loader_func} | {c.units} | {c.nodata} | {c.grid_resolution} | {c.decision} |")

        lines.extend(
            [
                "",
                "## Huecos entre mal-data-climate y mal-core",
            ]
        )

        if self.gaps:
            for gap in self.gaps:
                lines.append(f"- **{gap['missing']}**: {gap['decision']} ({gap['reason']})")
        else:
            lines.append("- No hay huecos pendientes.")

        lines.extend(
            [
                "",
                "## Flujo de cambios entre submodulo y monorepo",
                "1. Commit en mal-data-climate con cambios de contrato",
                "2. Bump del puntero del submodulo en el monorepo",
                "3. PR en el monorepo para integrar los cambios",
                "",
                "### Verificacion",
                "```bash",
                "make integration-check",
                "```",
                "",
            ]
        )

        path.write_text("\n".join(lines))


# ---------------------------------------------------------------------------
# Contrato predefinido
# ---------------------------------------------------------------------------


def build_contract_map() -> ContractMap:
    """Construye el mapa de contrato con los datasets conocidos.

    Los datos se extraen de mal-commonlib/data/loaders/ y
    mal-data-climate/data/download/cli.py.
    """
    contract = ContractMap()

    # CHIRPS mensual
    contract.add_contract(
        DatasetContract(
            dataset="chirps_monthly",
            module="mal_commonlib.data.loaders.chirps",
            loader_func="load_chirps_rainfall_daily",
            units="mm/month",
            nodata=-9999.0,
            grid_resolution="0.05 degrees",
            cache_dir="~/.cache/mal-data-climate/chirps_monthly",
            manifest_keys=["chirps", "metadata", "checksum"],
        )
    )

    # CHIRPS diario
    contract.add_contract(
        DatasetContract(
            dataset="chirps_daily",
            module="mal_commonlib.data.loaders.chirps",
            loader_func="load_chirps_rainfall_daily",
            units="mm/day",
            nodata=-9999.0,
            grid_resolution="0.05 degrees",
            cache_dir="~/.cache/mal-data-climate/chirps_daily",
            manifest_keys=["chirps_daily", "metadata", "checksum"],
        )
    )

    # DEM (MERIT)
    contract.add_contract(
        DatasetContract(
            dataset="dem",
            module="mal_commonlib.data.loaders.dem",
            loader_func="load_merit_dem",
            units="meters",
            nodata=-9999.0,
            grid_resolution="30 meters",
            cache_dir="~/.cache/mal-data-climate/dem",
            manifest_keys=["dem", "metadata", "checksum"],
        )
    )

    # JRC GSW
    contract.add_contract(
        DatasetContract(
            dataset="gsw",
            module="mal_commonlib.data.loaders.jrc_gsw",
            loader_func="load_jrc_gsw_water_frac",
            units="fraction (0-1)",
            nodata=-1.0,
            grid_resolution="1/3 arc-second",
            cache_dir="~/.cache/mal-data-climate/gsw",
            manifest_keys=["gsw", "metadata", "checksum"],
        )
    )

    # ONI
    contract.add_contract(
        DatasetContract(
            dataset="enso",
            module="mal_commonlib.data.loaders.chirps",  # shared with chirps
            loader_func="load_chirps_rainfall_daily",  # placeholder
            units="Celsius (SST anomaly)",
            nodata=None,
            grid_resolution="global",
            cache_dir="~/.cache/mal-data-climate/enso",
            manifest_keys=["enso", "metadata"],
        )
    )

    # Huecos conocidos
    contract.add_gap(
        producer="mal-data-climate",
        consumer="mal-core",
        missing="ERA5 data (temperatura, viento, humedad)",
        decision="adapt_there",
        reason="mal-core necesita ERA5 para suitability; mal-data-climate solo tiene CHIRPS. Adaptar mal-core para usar CHIRPS como proxy de humedad.",
    )

    contract.add_gap(
        producer="mal-data-climate",
        consumer="mal-core",
        missing="SMAP salinity (humedad del suelo)",
        decision="discarded",
        reason="SMAP requiere credenciales Earthdata. Sin credenciales, descartar. Usar CHIRPS como proxy de humedad del suelo.",
    )

    contract.add_gap(
        producer="mal-data-climate",
        consumer="mal-core",
        missing="WorldPop population",
        decision="adapt_there",
        reason="mal-core necesita population para exposure analysis. mal-data-climate no produce WorldPop. Adaptar mal-core para usar CHIRPS como proxy de riesgo.",
    )

    return contract


# ---------------------------------------------------------------------------
# Verificacion
# ---------------------------------------------------------------------------


def verify_contract() -> dict[str, Any]:
    """Verifica el contrato de integracion actual.

    Returns:
        Dict con valid, errors, warnings, contract_hash.
    """
    contract = build_contract_map()
    return contract.verify()


def make_integration_check() -> dict[str, Any]:
    """Ejecuta la comprobacion de integracion.

    Verifica que el contrato no ha cambiado desde la ultima verificacion.

    Returns:
        Dict con changed (bool), errors, warnings.
    """
    # Cargar hash anterior si existe
    hash_file = Path("harness/integration_contract.hash")
    previous_hash = None
    if hash_file.exists():
        previous_hash = hash_file.read_text().strip()

    # Verificar contrato actual
    current = verify_contract()

    # Comparar hashes
    if previous_hash and current["contract_hash"] != previous_hash:
        return {
            "changed": True,
            "errors": [
                f"Contrato ha cambiado. Anterior: {previous_hash[:16]}... Actual: {current['contract_hash'][:16]}...",
            ],
            "warnings": [],
        }

    # Guardar hash actual
    hash_file.parent.mkdir(parents=True, exist_ok=True)
    hash_file.write_text(current["contract_hash"])

    return {
        "changed": False,
        "errors": current["errors"],
        "warnings": current["warnings"],
    }
