"""Presupuesto de disco para los datos: 10 GB por defecto.

Ningun experimento puede dejar mas de 10 GB de datos en ``data/`` ni en la
cache de ventanas. El tope se comprueba **antes** de escribir: si el fichero
que se va a materializar no cabe en el presupuesto, se lanza
``BudgetExceededError`` y no se deja destino. ``--force`` (o ``force=True``)
salta el tope de forma explicita.

Uso:

    python -m mal_data_climate.data.budget
    python -m mal_data_climate.data.budget --limit-gb 10 data/
    python -m mal_data_climate.data.budget --purge
"""

from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path
from typing import Any, Sequence

#: Tope por defecto de datos y cache, en GB.
DATA_BUDGET_GB = 10.0

#: Bytes por GB (decimal, el mismo que usa el resto del proyecto).
BYTES_PER_GB = 1_000_000_000


class BudgetExceededError(RuntimeError):
    """El dato que se va a escribir no cabe en el presupuesto."""


def _gb_to_bytes(limit_gb: float) -> int:
    """Convierte GB a bytes (nunca negativo)."""
    return max(0, int(limit_gb * BYTES_PER_GB))


def _as_paths(paths: Sequence[Path | str] | Path | str) -> list[Path]:
    """Normaliza una ruta o una secuencia de rutas a ``list[Path]``."""
    if isinstance(paths, (str, Path)):
        return [Path(paths)]
    return [Path(path) for path in paths]


def _human_bytes(size: int) -> str:
    """Bytes legibles (B, KB, MB, GB, TB)."""
    value = float(size)
    for unit in ("B", "KB", "MB", "GB", "TB"):
        if value < 1000 or unit == "TB":
            return f"{value:.0f} {unit}" if unit == "B" else f"{value:.2f} {unit}"
        value /= 1000.0
    return f"{value:.2f} TB"


def _is_within(path: Path, root: Path) -> bool:
    """Si ``path`` cuelga de ``root`` (sin exigir que exista)."""
    try:
        path.resolve().relative_to(root.resolve())
    except ValueError:
        return False
    return True


def dir_size(path: Path | str) -> int:
    """Bytes que ocupa ``path``: un fichero, un arbol o 0 si no existe."""
    target = Path(path)
    if target.is_file():
        return target.stat().st_size
    if not target.exists():
        return 0
    return sum(item.stat().st_size for item in target.rglob("*") if item.is_file())


def budget_status(paths: Sequence[Path | str] | Path | str, limit_gb: float = DATA_BUDGET_GB) -> dict[str, Any]:
    """Tamano actual, limite y si ``paths`` cabe en el presupuesto."""
    path_list = _as_paths(paths)
    limit_bytes = _gb_to_bytes(limit_gb)
    used = sum(dir_size(path) for path in path_list)
    return {
        "bytes": used,
        "limit_bytes": limit_bytes,
        "ok": used <= limit_bytes,
        "paths": [{"path": str(path), "bytes": dir_size(path)} for path in path_list],
    }


def _raise_exceeded(current_bytes: int, incoming_bytes: int, limit_bytes: int, paths: Sequence[Path]) -> None:
    """Lanza el error con los tres numeros y la forma de liberar espacio."""
    where = ", ".join(str(path) for path in paths)
    raise BudgetExceededError(
        "presupuesto de datos superado: actual "
        f"{_human_bytes(current_bytes)}, entrante {_human_bytes(incoming_bytes)}, "
        f"limite {_human_bytes(limit_bytes)} en {where}. "
        "Libera espacio con `make data-purge` o repite con `--force`."
    )


def require_capacity(
    incoming_bytes: int,
    paths: Sequence[Path | str] | Path | str,
    limit_gb: float = DATA_BUDGET_GB,
    force: bool = False,
) -> dict[str, Any]:
    """Comprueba que ``incoming_bytes`` cabe en el presupuesto de ``paths``.

    Lanza ``BudgetExceededError`` si lo supera, salvo que ``force`` sea True.
    Devuelve el estado con lo que se va a escribir y si cabe.
    """
    status = budget_status(paths, limit_gb)
    incoming = max(0, int(incoming_bytes))
    if not force and status["bytes"] + incoming > status["limit_bytes"]:
        _raise_exceeded(status["bytes"], incoming, status["limit_bytes"], _as_paths(paths))
    return {
        "bytes": status["bytes"],
        "incoming_bytes": incoming,
        "limit_bytes": status["limit_bytes"],
        "ok": status["bytes"] + incoming <= status["limit_bytes"],
    }


def replace_file(
    temporary: Path | str,
    destination: Path | str,
    *,
    paths: Sequence[Path | str] | Path | str | None = None,
    limit_gb: float = DATA_BUDGET_GB,
    force: bool = False,
) -> Path:
    """Mueve ``temporary`` a ``destination`` solo si cabe en el presupuesto.

    El tamano entrante es el real del temporal (no una estimacion). Si no
    cabe, el temporal se borra y el destino no llega a existir. Sin ``paths``
    se vigilan ``data/`` y la cache de ventanas.
    """
    source = Path(temporary)
    target = Path(destination)
    incoming = dir_size(source)
    monitored = _as_paths(paths) if paths is not None else _default_paths()
    current = sum(dir_size(path) for path in monitored)
    for root in monitored:
        if _is_within(source, root):
            current -= incoming
            break
    limit_bytes = _gb_to_bytes(limit_gb)
    if not force and current + incoming > limit_bytes:
        source.unlink(missing_ok=True)
        _raise_exceeded(current, incoming, limit_bytes, monitored)
    target.parent.mkdir(parents=True, exist_ok=True)
    os.replace(source, target)
    return target


def purge_data_files(data_dir: Path | str = "data", keep: Sequence[Path | str] | None = None) -> dict[str, int]:
    """Vacia raw, interim y processed conservando ``manifest.json``.

    Solo toca ``data/``: el catalogo (``mal_data_climate/data/catalog/``) y
    ``references/`` viven fuera y no se tocan nunca.
    """
    root = Path(data_dir)
    keep_set = {Path(path).resolve() for path in (keep if keep is not None else [root / "raw" / "manifest.json"])}
    removed = 0
    freed = 0
    for name in ("raw", "interim", "processed"):
        current = root / name
        if not current.is_dir():
            continue
        for path in sorted(current.rglob("*"), key=lambda item: len(item.parts), reverse=True):
            if path.is_file():
                if path.resolve() in keep_set:
                    continue
                freed += path.stat().st_size
                path.unlink()
                removed += 1
            elif path.is_dir():
                try:
                    path.rmdir()
                except OSError:
                    pass
    return {"files": removed, "bytes": freed}


def _default_paths() -> list[Path]:
    """``data/`` y la cache de ventanas resuelta.

    Si faltan las dependencias de ``window`` (entorno recien creado), la cache
    se resuelve con la misma precedencia pero sin importar rasterio, para que
    ``init.sh --quick`` siga siendo una comprobacion estructural.
    """
    from mal_data_climate.utils import paths

    try:
        from mal_data_climate.data.window import resolve_cache_dir

        cache = resolve_cache_dir()
    except ImportError:
        from_env = os.environ.get("MCLIMATE_CACHE")
        cache = Path(from_env).expanduser().resolve() if from_env else (Path.home() / ".cache" / "mal-data-climate").resolve()
    return [paths.DATA_DIR, cache]


def main(argv: Sequence[str] | None = None) -> int:
    """Imprime el estado del presupuesto (o purga con ``--purge``)."""
    parser = argparse.ArgumentParser(prog="python -m mal_data_climate.data.budget", description="Tope de datos de 10 GB.")
    parser.add_argument("paths", nargs="*", help="rutas a medir (por defecto: data/ y la cache)")
    parser.add_argument("--limit-gb", type=float, default=DATA_BUDGET_GB, help="tope en GB (por defecto: 10)")
    parser.add_argument("--purge", action="store_true", help="vacia data/raw, interim, processed y la cache; conserva manifest.json")
    args = parser.parse_args(argv)

    if args.purge:
        from mal_data_climate.data.window import cache_bytes, purge_cache

        data_report = purge_data_files()
        before = cache_bytes()
        cache_report = purge_cache()
        print(f"  data: {data_report['bytes']:,} B borrados ({data_report['files']} ficheros) · manifest.json conservado")
        print(f"  cache: {before:,} B -> {cache_bytes():,} B ({cache_report['files']} ficheros borrados)")
        return 0

    path_list = [Path(path) for path in args.paths] if args.paths else _default_paths()
    over = False
    total = 0
    limit_bytes = _gb_to_bytes(args.limit_gb)
    for path in path_list:
        status = budget_status([path], args.limit_gb)
        total += status["bytes"]
        passed = status["bytes"] <= limit_bytes
        over = over or not passed
        label = "OK" if passed else "SUPERADO"
        print(f"{path}: {_human_bytes(status['bytes'])} / {_human_bytes(limit_bytes)} ({label})")
    if over:
        print("presupuesto superado: libera espacio con `make data-purge` o usa --force en la descarga.")
        return 1
    print(f"presupuesto total: {_human_bytes(total)} / {_human_bytes(limit_bytes)} (OK)")
    return 0


if __name__ == "__main__":  # pragma: no cover
    sys.exit(main())
