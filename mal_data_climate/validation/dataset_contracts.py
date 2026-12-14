"""Catalogo y contratos de datasets (CAT-001).

Fuente unica: ``config/datasets.yaml`` en la raiz del repo. Este modulo
carga el catalogo, comprueba que cada dataset trae los campos
obligatorios con el tipo correcto (y una URL http(s) valida), y genera
la documentacion markdown desde el mismo fichero.

Diseno deliberado, minimo: ``validate_catalog`` devuelve la lista de
problemas sin lanzar nada (para ensenar todos los fallos a la vez);
``assert_valid`` / ``load_catalog`` lanzan un unico ``ValueError`` con
todos los problemas, para que el pipeline falle temprano, antes de
entrenar, en vez de descubrir a mitad de camino que un contrato estaba
roto.

PyYAML no es dependencia directa declarada en ``pyproject.toml``: llega
como dependencia transitiva (jupyter, etc.) y esta en ``uv.lock``. Si en
un entorno limpio no estuviera, ``validate_catalog`` lo dice como un
problema mas en lugar de explotar con un ImportError opaco.
"""

from __future__ import annotations

import argparse
import re
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Sequence
from urllib.parse import urlparse

#: Catalogo por defecto, relativo a la raiz del repo (este modulo vive en
#: ``mal_data_climate/validation/``).
DEFAULT_CATALOG_PATH = Path(__file__).resolve().parents[2] / "config" / "datasets.yaml"

#: Campos obligatorios de tipo str no vacio en cada dataset.
STRING_FIELDS = (
    "nombre",
    "proveedor",
    "producto",
    "version",
    "resolucion_espacial",
    "resolucion_temporal",
    "cobertura_geografica",
    "cobertura_temporal",
    "unidades",
    "licencia",
    "url_oficial",
    "metodo_adquisicion",
    "estado_descarga",
    "estado_validacion",
)

#: Campos obligatorios que pueden ser null (``crs`` de una serie temporal
#: sin espacio; ``nodata`` de un producto nunca descargado).
NULLABLE_FIELDS = ("crs", "nodata")

#: Estados admitidos. Son conjuntos cerrados a proposito: un valor
#: inventado ("casi", "ok") es justo el tipo de discrepancia que este
#: catalogo existe para evitar.
ESTADOS_DESCARGA = ("implementado", "parcial", "pendiente")
ESTADOS_VALIDACION = ("validado", "parcial", "pendiente")

_HASH_RE = re.compile(r"^[0-9a-fA-F]{64}$")


@dataclass(frozen=True)
class DatasetContract:
    """Contrato de un dataset tal y como esta declarado en el catalogo."""

    nombre: str
    proveedor: str
    producto: str
    version: str
    resolucion_espacial: str
    resolucion_temporal: str
    cobertura_geografica: str
    cobertura_temporal: str
    unidades: str
    crs: str | None
    nodata: str | int | float | None
    licencia: str
    url_oficial: str
    metodo_adquisicion: str
    estado_descarga: str
    estado_validacion: str
    consumidores_internos: tuple[str, ...]
    hash_sha256: str | None = None
    notas: str | None = None


def _resolve(path: Path | str | None) -> Path:
    return DEFAULT_CATALOG_PATH if path is None else Path(path)


def _read_raw(path: Path) -> tuple[Any | None, list[str]]:
    """Lee el YAML crudo. Devuelve ``(datos, [])`` o ``(None, [problemas])``."""
    if not path.exists():
        return None, [f"catalogo no encontrado: {path}"]
    try:
        import yaml
    except ImportError as error:  # pragma: no cover - dependencia transitiva
        return None, [f"PyYAML no disponible para leer {path} ({error}); instalalo o anade pyyaml a las dependencias directas"]
    try:
        data = yaml.safe_load(path.read_text(encoding="utf-8"))
    except yaml.YAMLError as error:
        return None, [f"YAML invalido en {path}: {error}"]
    except OSError as error:
        return None, [f"no se puede leer {path}: {error}"]
    return data, []


def _label(index: int, entry: dict[str, Any]) -> str:
    nombre = entry.get("nombre")
    if isinstance(nombre, str) and nombre.strip():
        return f"datasets[{index}] ({nombre})"
    return f"datasets[{index}]"


def _is_valid_url(value: str) -> bool:
    parsed = urlparse(value)
    return parsed.scheme in ("http", "https") and bool(parsed.netloc)


def _validate_data(data: Any) -> list[str]:
    """Problemas de estructura sobre los datos ya parseados de YAML."""
    if data is None:
        return ["catalogo vacio: falta la clave 'datasets'"]
    if not isinstance(data, dict):
        return [f"la raiz del catalogo debe ser un mapping con la clave 'datasets', no {type(data).__name__}"]
    entries = data.get("datasets")
    if entries is None:
        return ["falta la clave obligatoria 'datasets' en la raiz del catalogo"]
    if not isinstance(entries, list):
        return [f"'datasets' debe ser una lista, no {type(entries).__name__}"]
    if not entries:
        return ["'datasets' esta vacia: el catalogo no declara ningun dataset"]

    problems: list[str] = []
    seen_names: set[str] = set()
    for index, entry in enumerate(entries):
        if not isinstance(entry, dict):
            problems.append(f"datasets[{index}]: debe ser un mapping, no {type(entry).__name__}")
            continue
        label = _label(index, entry)

        for field in STRING_FIELDS:
            if field not in entry:
                problems.append(f"{label}: falta campo obligatorio '{field}'")
            elif not isinstance(entry[field], str):
                problems.append(f"{label}: '{field}' debe ser str, no {type(entry[field]).__name__} ({entry[field]!r})")
            elif not entry[field].strip():
                problems.append(f"{label}: '{field}' esta vacio")

        for field in NULLABLE_FIELDS:
            if field not in entry:
                problems.append(f"{label}: falta campo obligatorio '{field}'")
            elif entry[field] is not None and (isinstance(entry[field], bool) or not isinstance(entry[field], (str, int, float))):
                problems.append(f"{label}: '{field}' debe ser str, int, float o null, no {type(entry[field]).__name__}")

        if "consumidores_internos" not in entry:
            problems.append(f"{label}: falta campo obligatorio 'consumidores_internos'")
        elif not isinstance(entry["consumidores_internos"], list):
            problems.append(f"{label}: 'consumidores_internos' debe ser una lista de rutas, no {type(entry['consumidores_internos']).__name__}")
        else:
            for position, route in enumerate(entry["consumidores_internos"]):
                if not isinstance(route, str) or not route.strip():
                    problems.append(f"{label}: 'consumidores_internos[{position}]' debe ser una ruta str no vacia ({route!r})")

        url = entry.get("url_oficial")
        if isinstance(url, str) and url.strip() and not _is_valid_url(url):
            problems.append(f"{label}: 'url_oficial' no es una URL http(s) valida: {url!r}")

        estado = entry.get("estado_descarga")
        if isinstance(estado, str) and estado.strip() and estado not in ESTADOS_DESCARGA:
            problems.append(f"{label}: 'estado_descarga' no valido: {estado!r} (permitidos: {', '.join(ESTADOS_DESCARGA)})")
        validacion = entry.get("estado_validacion")
        if isinstance(validacion, str) and validacion.strip() and validacion not in ESTADOS_VALIDACION:
            problems.append(f"{label}: 'estado_validacion' no valido: {validacion!r} (permitidos: {', '.join(ESTADOS_VALIDACION)})")

        digest = entry.get("hash_sha256")
        if digest is not None and not (isinstance(digest, str) and _HASH_RE.match(digest)):
            problems.append(f"{label}: 'hash_sha256' debe ser null o un sha256 hex de 64 caracteres ({digest!r})")

        notas = entry.get("notas")
        if notas is not None and not isinstance(notas, str):
            problems.append(f"{label}: 'notas' debe ser str o null, no {type(notas).__name__}")

        nombre = entry.get("nombre")
        if isinstance(nombre, str) and nombre.strip():
            if nombre in seen_names:
                problems.append(f"{label}: nombre duplicado en el catalogo: {nombre!r}")
            seen_names.add(nombre)

    return problems


def validate_catalog(path: Path | str | None = None) -> list[str]:
    """Devuelve la lista de problemas del catalogo (vacia si es valido).

    No lanza excepciones por un catalogo corrupto: acumula todos los
    problemas para poder ensenarlos a la vez.
    """
    resolved = _resolve(path)
    data, problems = _read_raw(resolved)
    if problems:
        return problems
    return _validate_data(data)


def load_catalog(path: Path | str | None = None) -> list[DatasetContract]:
    """Carga el catalogo validado como lista de ``DatasetContract``.

    Lanza ``ValueError`` con todos los problemas si el catalogo no
    cumple el contrato (falla temprano).
    """
    resolved = _resolve(path)
    problems = validate_catalog(resolved)
    if problems:
        raise ValueError("catalogo de datasets invalido:\n" + "\n".join(f"- {problem}" for problem in problems))
    data, _ = _read_raw(resolved)
    entries: list[Any] = data["datasets"] if isinstance(data, dict) else []
    contracts: list[DatasetContract] = []
    for entry in entries:
        contracts.append(
            DatasetContract(
                nombre=str(entry["nombre"]),
                proveedor=str(entry["proveedor"]),
                producto=str(entry["producto"]),
                version=str(entry["version"]),
                resolucion_espacial=str(entry["resolucion_espacial"]),
                resolucion_temporal=str(entry["resolucion_temporal"]),
                cobertura_geografica=str(entry["cobertura_geografica"]),
                cobertura_temporal=str(entry["cobertura_temporal"]),
                unidades=str(entry["unidades"]),
                crs=entry["crs"] if isinstance(entry["crs"], str) else None,
                nodata=entry["nodata"] if isinstance(entry["nodata"], (str, int, float)) and not isinstance(entry["nodata"], bool) else None,
                licencia=str(entry["licencia"]),
                url_oficial=str(entry["url_oficial"]),
                metodo_adquisicion=str(entry["metodo_adquisicion"]),
                estado_descarga=str(entry["estado_descarga"]),
                estado_validacion=str(entry["estado_validacion"]),
                consumidores_internos=tuple(str(route) for route in entry["consumidores_internos"]),
                hash_sha256=str(entry["hash_sha256"]) if isinstance(entry.get("hash_sha256"), str) else None,
                notas=str(entry["notas"]) if isinstance(entry.get("notas"), str) else None,
            )
        )
    return contracts


def assert_valid(path: Path | str | None = None) -> list[DatasetContract]:
    """Falla temprano si el catalogo no cumple el contrato.

    Devuelve los contratos cargados cuando el catalogo es valido, para
    que el llamante no tenga que cargarlo dos veces.
    """
    return load_catalog(path)


def generate_docs(path: Path | str | None = None) -> str:
    """Genera la documentacion markdown del catalogo (falla si no valida)."""
    contracts = load_catalog(path)
    lines: list[str] = [
        "# Catalogo de datasets",
        "",
        "Documentacion generada desde `config/datasets.yaml` por",
        "`mal_data_climate.validation.dataset_contracts.generate_docs()`.",
        "No editar a mano: cambiar el YAML y regenerar.",
        "",
        f"{len(contracts)} datasets declarados.",
        "",
        "| Dataset | Proveedor | Producto | Version | Descarga | Validacion |",
        "|---|---|---|---|---|---|",
    ]
    for contract in contracts:
        lines.append(
            f"| {contract.nombre} | {contract.proveedor} | {contract.producto} | {contract.version} | {contract.estado_descarga} | {contract.estado_validacion} |"
        )
    lines.append("")

    for contract in contracts:
        lines.append(f"## {contract.nombre}")
        lines.append("")
        fields: tuple[tuple[str, Any], ...] = (
            ("Proveedor", contract.proveedor),
            ("Producto", contract.producto),
            ("Version", contract.version),
            ("Resolucion espacial", contract.resolucion_espacial),
            ("Resolucion temporal", contract.resolucion_temporal),
            ("Cobertura geografica", contract.cobertura_geografica),
            ("Cobertura temporal", contract.cobertura_temporal),
            ("Unidades", contract.unidades),
            ("CRS", contract.crs),
            ("Nodata", contract.nodata),
            ("Licencia", contract.licencia),
            ("URL oficial", contract.url_oficial),
            ("Metodo de adquisicion", contract.metodo_adquisicion),
            ("Estado de descarga", contract.estado_descarga),
            ("Estado de validacion", contract.estado_validacion),
            ("Hash sha256 (descarga, si existe)", contract.hash_sha256),
        )
        for label, value in fields:
            lines.append(f"- **{label}:** {'null' if value is None else value}")
        if contract.consumidores_internos:
            lines.append("- **Consumidores internos:**")
            for route in contract.consumidores_internos:
                lines.append(f"  - `{route}`")
        else:
            lines.append("- **Consumidores internos:** ninguno")
        if contract.notas:
            lines.append(f"- **Notas:** {contract.notas}")
        lines.append("")
    return "\n".join(lines)


def main(argv: Sequence[str] | None = None) -> int:
    """CLI minima: ``--demo`` imprime la documentacion generada."""
    parser = argparse.ArgumentParser(
        prog="python -m mal_data_climate.validation.dataset_contracts", description="Valida config/datasets.yaml y genera su documentacion."
    )
    parser.add_argument("--demo", action="store_true", help="imprimir el markdown generado desde el catalogo")
    parser.add_argument("--catalog", default=None, help="ruta al catalogo (por defecto: config/datasets.yaml del repo)")
    args = parser.parse_args(argv)
    try:
        print(generate_docs(args.catalog))
    except ValueError as error:
        print(str(error), file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":  # pragma: no cover
    sys.exit(main())
