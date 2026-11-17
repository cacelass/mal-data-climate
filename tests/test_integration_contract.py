"""Tests para el mapa de integracion (INT-001).

Verifica el contrato de integracion entre mal-data-climate y mal-commonlib.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from mal_data_climate.integration.contract_map import (
    ContractMap,
    DatasetContract,
    build_contract_map,
    make_integration_check,
    verify_contract,
)


# ---------------------------------------------------------------------------
# Criterio 1: tabla dataset -> modulo con unidades, nodata, rejilla
# ---------------------------------------------------------------------------


class TestContractTable:
    """Criterio 1: tabla dataset -> loader con campos completos."""

    def test_contratos_tienen_campos_completos(self):
        """Cada contrato tiene dataset, modulo, loader_func, unidades, nodata."""
        contract = build_contract_map()

        assert len(contract.contracts) >= 5

        for c in contract.contracts:
            assert c.dataset
            assert c.module
            assert c.loader_func
            assert c.units
            assert c.grid_resolution

    def test_contratos_incluyen_claves_de_manifest(self):
        """Los contratos incluyen manifest_keys."""
        contract = build_contract_map()

        for c in contract.contracts:
            assert isinstance(c.manifest_keys, list)
            assert len(c.manifest_keys) > 0

    def test_verifica_contrato_valido(self):
        """verify() devuelve valid=True con 0 errores."""
        result = verify_contract()

        assert result["valid"] is True
        assert len(result["errors"]) == 0
        assert result["contracts_count"] > 0


# ---------------------------------------------------------------------------
# Criterio 2: huecos listados con decision
# ---------------------------------------------------------------------------


class TestGaps:
    """Criterio 2: huecos entre mal-data-climate y mal-core."""

    def test_huecos_tienen_decision(self):
        """Cada gap tiene decision (adapt_here, adapt_there, discarded)."""
        contract = build_contract_map()

        assert len(contract.gaps) > 0

        for gap in contract.gaps:
            assert gap["decision"] in ["adapt_here", "adapt_there", "discarded"]
            assert gap["reason"]
            assert gap["producer"] == "mal-data-climate"
            assert gap["consumer"] == "mal-core"

    def test_verifica_gaps_en_result(self):
        """verify() cuenta los gaps."""
        result = verify_contract()

        assert result["gaps_count"] == len(build_contract_map().gaps)


# ---------------------------------------------------------------------------
# Criterio 3: make_integration_check falla si cambia el contrato
# ---------------------------------------------------------------------------


class TestIntegrationCheck:
    """Criterio 3: make_integration_check falla si cambia una firma/unidad."""

    def test_check_no_cambia_sin_antes_hash(self):
        """Sin hash previo, el check se pasa (changed=False)."""
        # Limpiar hash anterior si existe
        hash_file = Path("harness/integration_contract.hash")
        if hash_file.exists():
            hash_file.unlink()

        result = make_integration_check()
        assert result["changed"] is False
        assert result["errors"] == []
        assert "warnings" in result

    def test_check_detecta_cambios(self):
        """Si el contrato cambia (hash previo falso), el check falla."""
        # Crear un hash anterior diferente
        hash_file = Path("harness/integration_contract.hash")
        hash_file.write_text("0" * 64)  # hash falso

        result = make_integration_check()
        assert result["changed"] is True
        assert len(result["errors"]) > 0
        # Limpiar para no afectar otros tests
        hash_file.unlink(missing_ok=True)


# ---------------------------------------------------------------------------
# Criterio 4: flujo de cambios documentado
# ---------------------------------------------------------------------------


class TestChangeFlow:
    """Criterio 4: flujo de cambios entre submodulo y monorepo."""

    def test_save_reference_documenta_flujo(self, tmp_path: Path):
        """save_reference guarda el flujo de cambios en el markdown."""
        contract = build_contract_map()
        contract.compute_hash()

        ref_path = tmp_path / "07-integracion.md"
        contract.save_reference(ref_path)

        content = ref_path.read_text()
        assert "flujo de cambios" in content.lower()
        assert "submodulo" in content.lower()
        assert "monorepo" in content.lower()
        assert "make integration-check" in content


# ---------------------------------------------------------------------------
# Helpers: ContractMap
# ---------------------------------------------------------------------------


class TestContractMap:
    """Tests para ContractMap."""

    def test_add_contract(self):
        """add_contract agrega un contrato a la lista."""
        contract = ContractMap()
        contract.add_contract(
            DatasetContract(
                dataset="test",
                module="test.module",
                loader_func="load_test",
                units="test",
                nodata=-9999.0,
                grid_resolution="test",
            )
        )

        assert len(contract.contracts) == 1
        assert contract.contracts[0].dataset == "test"

    def test_add_gap(self):
        """add_gap agrega un gap a la lista."""
        contract = ContractMap()
        contract.add_gap(
            producer="test1",
            consumer="test2",
            missing="test_data",
            decision="adapt_here",
            reason="test_reason",
        )

        assert len(contract.gaps) == 1
        assert contract.gaps[0]["missing"] == "test_data"

    def test_compute_hash(self):
        """compute_hash genera un hash unico del contrato."""
        contract = ContractMap()
        contract.add_contract(
            DatasetContract(
                dataset="test",
                module="test.module",
                loader_func="load_test",
                units="test",
                nodata=-9999.0,
                grid_resolution="test",
            )
        )

        hash1 = contract.compute_hash()
        hash2 = contract.compute_hash()

        # Mismo contrato -> mismo hash
        assert hash1 == hash2
        assert len(hash1) == 64  # SHA256

    def test_verify_con_contract_invalid(self):
        """verify detecta contracts sin dataset."""
        contract = ContractMap()
        contract.add_contract(
            DatasetContract(
                dataset="",
                module="test.module",
                loader_func="load_test",
                units="test",
                nodata=-9999.0,
                grid_resolution="test",
            )
        )

        result = contract.verify()
        assert result["valid"] is False
        assert len(result["errors"]) > 0
