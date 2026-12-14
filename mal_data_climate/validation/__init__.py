"""Validacion de contratos de datasets (CAT-001).

El punto de entrada es el catalogo ``config/datasets.yaml``: este
paquete lo carga, lo valida (falla temprano) y genera su documentacion.
"""

from mal_data_climate.validation.dataset_contracts import (
    DEFAULT_CATALOG_PATH,
    DatasetContract,
    assert_valid,
    generate_docs,
    load_catalog,
    validate_catalog,
)

__all__ = [
    "DEFAULT_CATALOG_PATH",
    "DatasetContract",
    "assert_valid",
    "generate_docs",
    "load_catalog",
    "validate_catalog",
]
