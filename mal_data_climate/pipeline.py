"""Pipeline unico de ``mal_data_climate`` (PIPE-001).

Orquesta solo piezas reales y estables que ya existen en el repo:

- ``status`` — salud del arbol del proyecto (sin red ni descargas).
- ``download`` — delega tal cual en ``mal_data_climate.data.download.cli.main``
  (la CLI que ya usa ``make data-download``).
- ``features`` — delega en ``mal_data_climate.features.cell_features.main``
  (la tabla por celda determinista que ya usa ``make features``).

El resto de etapas (``train``, ``predict``, ``evaluate``, ``export``) no
tienen aun una pieza de produccion cableable: existen modulos
experimentales/deprecados (ver ``docs/inventory_modules.md``), asi que sus
subcomandos lo dicen claramente y devuelven ``2`` sin ejecutar nada.
El pipeline generico de clasificacion PCA/UMAP/KNN/RF/XGB que vivia en el
``main.py`` raiz esta archivado en ``examples/main_legacy.py`` (DEPRECADO)
y el subcomando ``legacy`` solo lo senala; nunca lo ejecuta.

Sin subcomando, ``main([])`` imprime la ayuda y devuelve ``0``:
es determinista y no abre ningun prompt interactivo.
"""

from __future__ import annotations

import argparse
import platform
import sys
from collections.abc import Sequence
from pathlib import Path

_PROJECT_ROOT = Path(__file__).resolve().parents[1]

# Etapas aun no cableadas en produccion: nombre -> motivo (una frase).
_UNAVAILABLE: dict[str, str] = {
    "train": "no hay entrenador de produccion; mal_data_climate.models.train_model es el clasificador generico deprecado del legacy (RF/XGB/LGBM/SVM)",
    "predict": "no hay predictor de produccion; mal_data_climate.models.predict_model es evaluacion/interaccion del legacy deprecado",
    "evaluate": "no existe aun un paquete evaluation cableado en el pipeline unico",
    "export": "no existe aun una etapa export cableada en el pipeline unico",
}


def build_parser() -> argparse.ArgumentParser:
    """Construye el parser del pipeline unico."""
    parser = argparse.ArgumentParser(
        prog="mal_data_climate.pipeline",
        description=(
            "Pipeline unico de mal-data-climate. Orquesta solo piezas reales "
            "y estables (download, features); el resto de etapas dice "
            "claramente que aun no esta disponible. Ver docs/inventory_modules.md."
        ),
    )
    subparsers = parser.add_subparsers(dest="command", metavar="COMANDO")

    subparsers.add_parser("status", help="salud del arbol del proyecto (sin red)")
    subparsers.add_parser("health", help="alias de status")

    subparsers.add_parser(
        "download",
        help="delega en mal_data_climate.data.download.cli.main (p. ej. --list, --dataset chirps)",
        description="Delega tal cual en la CLI de descarga existente; sus argumentos son los suyos (ver main).",
    )

    subparsers.add_parser(
        "features",
        help="delega en mal_data_climate.features.cell_features.main (tabla por celda determinista)",
        description="Delega tal cual en cell_features.main; sus argumentos son los suyos (ver main).",
    )

    for stage, reason in _UNAVAILABLE.items():
        subparsers.add_parser(stage, help=f"no disponible: {reason}")

    subparsers.add_parser(
        "legacy",
        help="explica el pipeline generico archivado en examples/main_legacy.py (no lo ejecuta)",
    )
    return parser


def _status() -> int:
    """Comprueba (sin importar nada pesado ni tocar la red) que las piezas estables existen."""
    checks: list[tuple[str, Path, bool]] = [
        ("cli de descarga", _PROJECT_ROOT / "mal_data_climate" / "data" / "download" / "cli.py", True),
        ("features por celda", _PROJECT_ROOT / "mal_data_climate" / "features" / "cell_features.py", True),
        ("rutas del proyecto", _PROJECT_ROOT / "mal_data_climate" / "utils" / "paths.py", True),
        ("inventario PIPE-001", _PROJECT_ROOT / "docs" / "inventory_modules.md", False),
        ("shim deprecado en raiz", _PROJECT_ROOT / "main.py", False),
        ("legacy archivado", _PROJECT_ROOT / "examples" / "main_legacy.py", False),
    ]
    print(f"python: {platform.python_version()}")
    all_required = True
    for label, path, required in checks:
        exists = path.exists()
        relative = path.relative_to(_PROJECT_ROOT)
        print(f"{label}: {'ok' if exists else 'missing'} ({relative})")
        if required and not exists:
            all_required = False
    print(f"estado: {'ok' if all_required else 'incompleto'}")
    return 0 if all_required else 1


def _download(rest: Sequence[str]) -> int:
    """Delega en la CLI de descarga real; ``--help`` suyo => SystemExit de argparse."""
    try:
        from mal_data_climate.data.download.cli import main as download_main
    except ImportError as exc:  # pragma: no cover - dependencia ausente
        print(f"pipeline: download no disponible: no se puede importar la CLI de descarga ({exc})", file=sys.stderr)
        return 2
    return download_main(list(rest))


def _features(rest: Sequence[str]) -> int:
    """Delega en cell_features.main (determinista); ``--help`` suyo => SystemExit."""
    try:
        from mal_data_climate.features.cell_features import main as cell_features_main
    except ImportError as exc:  # pragma: no cover - dependencia ausente
        print(f"pipeline: features no disponible: no se puede importar cell_features ({exc})", file=sys.stderr)
        return 2
    return cell_features_main(list(rest))


def _unavailable(stage: str) -> int:
    """Informa de que una etapa no esta cableada; no ejecuta ninguna pieza experimental."""
    reason = _UNAVAILABLE.get(stage, "sin pieza de produccion cableable")
    print(f"pipeline: etapa '{stage}' no disponible: {reason}.", file=sys.stderr)
    print("No se ejecuta codigo experimental ni deprecado desde el pipeline unico.", file=sys.stderr)
    return 2


def _legacy() -> int:
    """Senala el legacy archivado sin ejecutarlo."""
    legacy_path = _PROJECT_ROOT / "examples" / "main_legacy.py"
    print("pipeline: el pipeline generico de clasificacion (PCA/UMAP/KNN/RF/XGB, STRATEGY='pca_clf') esta DEPRECADO.")
    print(f"legacy archivado en: examples/main_legacy.py ({'existe' if legacy_path.exists() else 'no existe'})")
    print("Solo con fines historicos: uv run python examples/main_legacy.py --pipeline")
    print("El pipeline unico no lo ejecuta; usa 'status', 'download' o 'features'.")
    return 2


def main(argv: Sequence[str] | None = None) -> int:
    """Punto de entrada del pipeline unico. Devuelve el codigo de salida.

    ``--help`` (raiz o de un subcomando delegado) lo resuelve argparse con
    ``SystemExit(0)``, como es habitual en CLI de Python. Sin subcomando
    imprime la ayuda y devuelve ``0``.
    """
    # download/features delegan tal cual: sus argumentos (p. ej. --list,
    # --help) son opciones de la CLI delegada, no de este parser. Un
    # REMAINDER en un subparser no las capturaria (argparse las rechaza
    # como "unrecognized arguments"), asi que se reparten antes de parsear.
    # argv=None es la ruta __main__ (python -m mal_data_climate.pipeline):
    # hay que leer sys.argv[1:], si no el reparto no corre y argparse
    # rechaza las opciones de la sub-CLI delegada (--list, --help, ...).
    argv_list: list[str] = list(argv) if argv is not None else list(sys.argv[1:])
    if argv_list and argv_list[0] == "download":
        return _download(argv_list[1:])
    if argv_list and argv_list[0] == "features":
        return _features(argv_list[1:])

    parser = build_parser()
    args = parser.parse_args(argv_list)
    command: str | None = args.command

    if command is None:
        parser.print_help()
        return 0
    if command in ("status", "health"):
        return _status()
    if command == "download":  # pragma: no cover - cubierto por el reparto previo
        return _download([])
    if command == "features":  # pragma: no cover - cubierto por el reparto previo
        return _features([])
    if command == "legacy":
        return _legacy()
    return _unavailable(command)


if __name__ == "__main__":
    raise SystemExit(main())
