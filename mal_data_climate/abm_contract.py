"""Contrato real del ABM (mal_core.abm).

Verifica y documenta el contrato del ABM existente en mal-core:
- Comando CLI: malariasim abm (CLI11, 50+ flags)
- Manifest de AOI: data/<aoi>/manifest.json con claves de env/habitat/hosts/mobility
- Salida: COG + sidecar JSON con contract_version, generator_version, abm_params_hash
- Resolucion del binario: bin/mal_abm_fast_<platform> prefiere sobre build/src/mal_abm_fast

    from mal_data_climate.abm_contract import (
        ABMContract,
        verify_abm_binary,
        parse_abm_help,
        check_obsolete_binary_pitfall,
    )

    contract = ABMContract()
    contract.verify()
    contract.save_reference("references/04-abm.md")
"""

from __future__ import annotations

import json
import re
import subprocess
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


# ---------------------------------------------------------------------------
# Contrato ABM
# ---------------------------------------------------------------------------


@dataclass
class ABMFlag:
    """Un flag del ABM."""

    name: str  # e.g. "aoi"
    type: str  # e.g. "str", "int", "float", "bool"
    default: str | None = None
    help: str = ""


@dataclass
class ABMContract:
    """Contrato completo del ABM."""

    # Comando
    binary_path: Path | None = None
    help_output: str = ""
    flags: list[ABMFlag] = field(default_factory=list)

    # Manifest de AOI
    aoi_manifest_keys: list[str] = field(default_factory=lambda: ["env", "habitat", "hosts", "mobility"])

    # Salida
    output_schema: dict[str, Any] = field(
        default_factory=lambda: {
            "type": "COG + sidecar JSON",
            "cog": {"format": "COG (Cloud Optimized GeoTIFF)", "extension": ".tif"},
            "sidecar": {
                "format": "JSON",
                "extension": ".json",
                "required_keys": ["contract_version", "generator_version", "abm_params_hash"],
            },
        }
    )

    # Resolucion del binario
    binary_resolution_order: list[str] = field(
        default_factory=lambda: [
            "bin/mal_abm_fast_<platform>",
            "build/src/mal_abm_fast",
        ]
    )

    # Pitfall
    obsolete_binary_pitfall: str = (
        "wrapper.py prefiere bin/mal_abm_fast_<platform> sobre build/src/mal_abm_fast. "
        "Tras compilar, hay que copiar el binario al directorio bin/ o se corre el viejo en silencio."
    )

    def parse_help(self, help_output: str) -> list[ABMFlag]:
        """Analiza la salida --help del binario ABM.

        Args:
            help_output: salida de <binary> --help.

        Returns:
            Lista de ABMFlag.
        """
        flags = []
        for match in re.finditer(r"--([\w-]+)\s+(?:<(\w+)>)?\s*(.*)", help_output):
            name = match.group(1).replace("-", "_")
            ftype = match.group(2) or "bool"
            desc = match.group(3).strip()
            tmap = {"int": int, "float": float, "str": str, "string": str, "bool": bool}
            flags.append(
                ABMFlag(
                    name=name,
                    type=tmap.get(ftype, str).__name__,
                    help=desc,
                )
            )
        self.flags = flags
        self.help_output = help_output
        return flags

    def verify(self) -> dict[str, Any]:
        """Verifica el contrato del ABM.

        Returns:
            Dict con el resultado de la verificacion.
        """
        result: dict[str, Any] = {
            "valid": True,
            "warnings": [],
            "flags_count": len(self.flags),
            "manifest_keys": self.aoi_manifest_keys,
            "output_schema": self.output_schema,
            "binary_resolution": self.binary_resolution_order,
            "verified_at": datetime.now(timezone.utc).isoformat(),
        }

        # Verificar que hay flags
        if len(self.flags) == 0:
            result["valid"] = False
            result["warnings"].append("No se encontraron flags en la salida --help")

        # Verificar que el manifest tiene las claves esperadas
        expected_keys = {"env", "habitat", "hosts", "mobility"}
        actual_keys = set(self.aoi_manifest_keys)
        if not expected_keys.issubset(actual_keys):
            result["warnings"].append(f"Claves faltantes en manifest: {expected_keys - actual_keys}")

        return result

    def save_reference(self, path: str | Path) -> None:
        """Guarda el contrato como referencia markdown.

        Args:
            path: ruta al fichero de referencia.
        """
        path = Path(path)
        path.parent.mkdir(parents=True, exist_ok=True)

        lines = [
            "# Contrato del ABM (mal_core.abm)",
            f"**Generado:** {datetime.now(timezone.utc).isoformat()}",
            "",
            "## Comando",
            "```bash",
            "malariasim abm",
            "```",
            "",
            "CLI11 con 50+ flags. Cada flag tiene un tipo (str, int, float, bool)",
            "y una descripcion corta.",
            "",
            "## Flags",
            "| Flag | Tipo | Default | Ayuda |",
            "|------|------|---------|-------|",
        ]

        for flag in self.flags:
            default = str(flag.default) if flag.default is not None else ""
            lines.append(f"| `{flag.name}` | {flag.type} | `{default}` | {flag.help} |")

        lines.extend(
            [
                "",
                "## Manifest de AOI",
                "El manifest de AOI vive en `data/<aoi>/manifest.json` y referencia:",
                "- `env`: variables de entorno",
                "- `habitat`: configuracion de habitat",
                "- `hosts`: lista de hosts (vector humano)",
                "- `mobility`: configuracion de movilidad",
                "",
                "## Salida",
                f"- **COG:** {self.output_schema['cog']['format']} (`.tif`)",
                f"- **Sidecar:** {self.output_schema['sidecar']['format']}",
                f"  - Claves requeridas: {', '.join(self.output_schema['sidecar']['required_keys'])}",
                "",
                "## Resolucion del binario",
                "El wrapper busca el binario en este orden:",
            ]
        )

        for i, resolution in enumerate(self.binary_resolution_order, 1):
            lines.append(f"{i}. `{resolution}`")

        lines.extend(
            [
                "",
                "## Pitfall: binario obsoleto",
                f"> {self.obsolete_binary_pitfall}",
                "",
                "### Comando para evitar el pitfall",
                "```bash",
                "# Verificar que el binario en bin/ es el mas reciente",
                "ls -la bin/mal_abm_fast_* build/src/mal_abm_fast",
                "# Si build/ es mas reciente, copiar:",
                "cp build/src/mal_abm_fast bin/mal_abm_fast_$(uname -s | tr '[:upper:]' '[:lower:]')",
                "```",
                "",
            ]
        )

        path.write_text("\n".join(lines))


# ---------------------------------------------------------------------------
# Verificacion del binario
# ---------------------------------------------------------------------------


def verify_abm_binary(binary_path: Path | None = None) -> dict[str, Any]:
    """Verifica que el binario ABM existe y responde a --help.

    Args:
        binary_path: ruta al binario (opcional). Si None, usa la resolucion automatica.

    Returns:
        Dict con el resultado de la verificacion.
    """
    result: dict[str, Any] = {
        "exists": False,
        "help_available": False,
        "flags_count": 0,
        "error": None,
    }

    # Resolucion del binario
    if binary_path is None:
        binary_path = _resolve_abm_binary()

    if binary_path is None:
        result["error"] = "ABM binary not found"
        return result

    result["exists"] = binary_path.exists()

    if not result["exists"]:
        result["error"] = f"Binary not found: {binary_path}"
        return result

    # Ejecutar --help
    try:
        proc = subprocess.run(
            [str(binary_path), "--help"],
            capture_output=True,
            text=True,
            timeout=30,
        )
        output = proc.stdout + proc.stderr
        result["help_available"] = len(output) > 0

        # Contar flags
        flags = re.findall(r"--([\w-]+)", output)
        result["flags_count"] = len(set(flags))

    except subprocess.TimeoutExpired:
        result["error"] = "Timed out waiting for --help"
    except Exception as e:
        result["error"] = str(e)

    return result


def _resolve_abm_binary() -> Path | None:
    """Resuelve la ruta al binario ABM (igual que wrapper.py)."""
    import sys
    from pathlib import Path

    candidate_dirs: list[Path] = []

    # Buscar en worktree si existe
    worktree = Path("../mal-core").resolve()
    if worktree.is_dir():
        wt_abm = worktree / "src" / "mal_core" / "abm"
        if wt_abm.is_dir():
            candidate_dirs.append(wt_abm)
        elif (worktree / "CMakeLists.txt").is_file():
            candidate_dirs.append(worktree)
        else:
            candidate_dirs.append(wt_abm)

    # Buscar en el paquete actual
    pkg_dir = Path(__file__).resolve().parent.parent.parent / "mal_core" / "abm"
    candidate_dirs.append(pkg_dir)

    for base in candidate_dirs:
        bin_path = base / "bin" / f"mal_abm_fast_{sys.platform}"
        if bin_path.exists():
            return bin_path
        build_path = base / "build" / "src" / "mal_abm_fast"
        if build_path.exists():
            return build_path

    return None


def check_obsolete_binary_pitfall() -> dict[str, Any]:
    """Verifica si el pitfall del binario obsoleto esta presente.

    Returns:
        Dict con el resultado de la verificacion.
    """
    result = {
        "pitfall_documented": False,
        "bin_path_exists": False,
        "build_path_exists": False,
        "bin_is_newer": False,
        "recommendation": "",
    }

    # Verificar si el pitfall esta documentado
    ref_path = Path("references/04-abm.md")
    if ref_path.exists():
        content = ref_path.read_text()
        result["pitfall_documented"] = "pitfall" in content.lower() and "obsoleto" in content.lower()

    # Verificar rutas del binario
    abm_dir = Path(__file__).resolve().parent.parent.parent / "mal_core" / "abm"
    bin_path = abm_dir / "bin" / f"mal_abm_fast_{__import__('sys').platform}"
    build_path = abm_dir / "build" / "src" / "mal_abm_fast"

    result["bin_path_exists"] = bin_path.exists()
    result["build_path_exists"] = build_path.exists()

    if bin_path.exists() and build_path.exists():
        result["bin_is_newer"] = bin_path.stat().st_mtime > build_path.stat().st_mtime

    # Recomendacion
    if result["bin_is_newer"]:
        result["recommendation"] = "El binario en bin/ es mas reciente — OK"
    elif build_path.exists():
        result["recommendation"] = "Copiar build/src/mal_abm_fast a bin/ para evitar binario obsoleto"
    else:
        result["recommendation"] = "No hay binario compilado — ejecutar malariasim abm --compile"

    return result


# ---------------------------------------------------------------------------
# Analizador del manifest de AOI
# ---------------------------------------------------------------------------


def analyze_aoi_manifest(manifest_path: str | Path) -> dict[str, Any]:
    """Analiza un manifest de AOI.

    Args:
        manifest_path: ruta al manifest JSON.

    Returns:
        Dict con las claves encontradas y su tipo.
    """
    manifest_path = Path(manifest_path)
    if not manifest_path.exists():
        return {"error": f"Manifest not found: {manifest_path}"}

    try:
        data = json.loads(manifest_path.read_text())
        return {
            "keys": list(data.keys()),
            "key_types": {k: type(v).__name__ for k, v in data.items()},
            "keys_count": len(data),
        }
    except json.JSONDecodeError as e:
        return {"error": f"Invalid JSON: {e}"}
