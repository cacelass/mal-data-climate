"""Exportadores a MalariaSentinel (frontera mal-data-climate → mal-core).

Carga perezosa (PEP 562) a propósito: importar el paquete no debe cargar el
submódulo, para que ``python -m mal_data_climate.export.forcing --demo``
no duplique la ejecución del módulo.
"""

from typing import Any

__all__ = [
    "SCHEMA_VERSION",
    "ForcingDataset",
    "ForcingMetadata",
    "ForcingRecord",
    "MemberTrajectory",
    "compute_config_hash",
    "read_forcing",
    "write_forcing",
]


def __getattr__(name: str) -> Any:
    if name in __all__:
        from mal_data_climate.export import forcing

        return getattr(forcing, name)
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")


def __dir__() -> list[str]:
    return list(__all__)
