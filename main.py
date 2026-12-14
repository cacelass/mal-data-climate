"""DEPRECADO (PIPE-001): shim hacia el pipeline unico.

El contenido original de este ``main.py`` —el pipeline generico de
clasificacion PCA/UMAP/KNN/RF/XGB (``STRATEGY='pca_clf'``), ajeno al
objetivo cientifico del proyecto— se ha movido tal cual a
``examples/main_legacy.py``.

Este fichero ya no ejecuta ese pipeline: avisa y delega en
``mal_data_climate.pipeline.main``. Ejemplos:

    uv run python main.py                  # ayuda del pipeline unico
    uv run python main.py status           # salud del arbol
    uv run python main.py download --list  # CLI de descarga real
    uv run python -m mal_data_climate.pipeline status
"""

from __future__ import annotations

import sys

from mal_data_climate.pipeline import main

if __name__ == "__main__":
    print(
        "main.py esta DEPRECADO: delegando en mal_data_climate.pipeline (el legacy generico vive ahora en examples/main_legacy.py).",
        file=sys.stderr,
    )
    raise SystemExit(main(list(sys.argv[1:])))
