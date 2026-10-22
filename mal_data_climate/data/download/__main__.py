"""Punto de entrada: ``python -m mal_data_climate.data.download``."""

from __future__ import annotations

import sys

from mal_data_climate.data.download.cli import main

if __name__ == "__main__":
    sys.exit(main())
