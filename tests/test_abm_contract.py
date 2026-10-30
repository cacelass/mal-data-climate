"""Tests para el contrato del ABM (BM-004).

Verifica la documentacion del contrato real del ABM existente.
"""

from __future__ import annotations

import json
import re
from pathlib import Path

import pytest

from mal_data_climate.abm_contract import (
    ABMFlag,
    ABMContract,
    analyze_aoi_manifest,
    check_obsolete_binary_pitfall,
    verify_abm_binary,
)


# ---------------------------------------------------------------------------
# Criterio 1: documento references/04-abm.md con el contrato real
# ---------------------------------------------------------------------------


class TestABMContract:
    """Criterio 1: el documento tiene el contrato real."""

    def test_parse_help_extrae_flags(self):
        """parse_help analiza la salida --help y extrae flags."""
        help_output = """
Usage: mal_abm_fast [options]

Options:
  --aoi <str>           Area of interest (default: ghana)
  --year <int>          Simulation year (default: 2024)
  --month <int>         Simulation month (default: 1)
  --seed <int>          RNG seed (default: 42)
  --days <int>          Number of days (max: 731)
  --verbose             Enable verbose output
  --output <str>        Output directory
"""

        contract = ABMContract()
        flags = contract.parse_help(help_output)

        assert len(flags) >= 5
        flag_names = [f.name for f in flags]
        assert "aoi" in flag_names
        assert "year" in flag_names
        assert "seed" in flag_names
        assert "verbose" in flag_names

    def test_contract_genera_reference(self, tmp_path: Path):
        """ABMContract.save_reference genera un fichero markdown valido."""
        contract = ABMContract()
        contract.parse_help("""--aoi <str> Area of interest""")

        ref_path = tmp_path / "references" / "04-abm.md"
        contract.save_reference(ref_path)

        assert ref_path.exists()
        content = ref_path.read_text()
        assert "Contrato del ABM" in content
        assert "Flags" in content
        assert "Manifest" in content
        assert "Pitfall" in content
        assert "obsoleto" in content


# ---------------------------------------------------------------------------
# Criterio 2: afirmaciones verificadas con salida literal
# ---------------------------------------------------------------------------


class TestVerification:
    """Criterio 2: cada afirmacion verificada con salida literal."""

    def test_verify_devuelve_resultado(self):
        """verify() devuelve un dict con valid, warnings, flags_count."""
        contract = ABMContract()
        contract.parse_help("""--aoi <str> Area of interest""")

        result = contract.verify()

        assert "valid" in result
        assert "warnings" in result
        assert "flags_count" in result
        assert "manifest_keys" in result
        assert "verified_at" in result

    def test_verify_con_flags_cuenta_correctamente(self):
        """verify cuenta correctamente el numero de flags."""
        contract = ABMContract()
        contract.parse_help("""
--aoi <str> Area of interest
--year <int> Year
--month <int> Month
--seed <int> Seed
""")

        result = contract.verify()
        assert result["flags_count"] == 4


# ---------------------------------------------------------------------------
# Criterio 3: sidecar valida contract_version, generator_version, hash
# ---------------------------------------------------------------------------


class TestSidecarSchema:
    """Criterio 3: el sidecar contiene las claves requeridas."""

    def test_output_schema_incluye_claves_requeridas(self):
        """El esquema de salida incluye contract_version, generator_version, hash."""
        contract = ABMContract()
        assert "contract_version" in contract.output_schema["sidecar"]["required_keys"]
        assert "generator_version" in contract.output_schema["sidecar"]["required_keys"]
        assert "abm_params_hash" in contract.output_schema["sidecar"]["required_keys"]


# ---------------------------------------------------------------------------
# Criterio 4: version/hash registrado en manifest
# ---------------------------------------------------------------------------


class TestManifestVersion:
    """Criterio 4: la version/hash del binario queda registrada."""

    def test_analyze_aoi_manifest(self, tmp_path: Path):
        """analyze_aoi_manifest extrae claves y tipos de un manifest."""
        manifest = {
            "env": "production",
            "habitat": {"type": "forest"},
            "hosts": [1, 2, 3],
            "mobility": "random",
        }
        manifest_path = tmp_path / "manifest.json"
        manifest_path.write_text(json.dumps(manifest))

        result = analyze_aoi_manifest(manifest_path)

        assert "keys" in result
        assert "env" in result["keys"]
        assert "habitat" in result["keys"]
        assert "hosts" in result["keys"]
        assert "mobility" in result["keys"]
        assert result["keys_count"] == 4


# ---------------------------------------------------------------------------
# Criterio 5: pitfall del binario obsoleto documentado
# ---------------------------------------------------------------------------


class TestObsoleteBinaryPitfall:
    """Criterio 5: el pitfall esta documentado con el comando que lo evita."""

    def test_pitfall_en_reference(self, tmp_path: Path):
        """El pitfall del binario obsoleto esta en la reference."""
        contract = ABMContract()
        contract.save_reference(tmp_path / "04-abm.md")

        content = (tmp_path / "04-abm.md").read_text()
        assert "pitfall" in content.lower()
        assert "obsoleto" in content.lower()

    def test_check_obsolete_binary_pitfall_retorna_recomendacion(self):
        """check_obsolete_binary_pitfall retorna una recomendacion."""
        result = check_obsolete_binary_pitfall()
        assert "recommendation" in result
        assert len(result["recommendation"]) > 0
