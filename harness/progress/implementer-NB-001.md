# implementer · NB-001

- **Fecha:** 2026-12-04
- **Veredicto:** ok

NB-001: Notebooks del sistema completo.

3 notebooks:
- notebooks/00_datos.py: Exploracion de datos desde manifest.json
- notebooks/01_charcos.py: Consulta HabitatQuery (P charco, profundidad, area, trazabilidad)
- notebooks/02_abm_loop.py: Bucle ABM 10 nodos x 30 dias consultando habitat

3 referencias en docs/references/:
- 00-notebook-datos.md
- 01-notebook-charcos.md
- 02-notebook-abm.md

tests/test_notebooks.py: 5 tests (existencia, reporte datos, monotonia charcos, bucle abm, refs).

Suite: 440 passed, 30 skipped. Lint OK.
