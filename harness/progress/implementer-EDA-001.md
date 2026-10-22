# implementer · EDA-001

- **Fecha:** 2026-10-22
- **Veredicto:** ok
- **Certeza:** 0.93

<!-- §1: {"§": 1, "E": {"M": ["references/02-eda.md", "tests/test_eda_report_numbers.py", "notebooks/0-0-David Fierrez Mazuera-DescargaDatos.ipynb", "notebooks/0-1-David Fierrez Mazuera-ProcesamientoDatos.ipynb", "notebooks/0-2-David Fierrez Mazuera-Ejecucion.ipynb"], "S": {"fix": "atribucion estacional invertida + tests que muerden relaciones escritas"}}, "R": [], "Δ": ["M.v2e->v3@EDA-001"], "μ": {"rol": "implementer", "cert": 0.93, "evidencia": "init.sh ENTORNO LISTO; 163 passed; 28 passed en test_eda_report_numbers; mutacion detectada"}} -->

## Qué cambié

### B1 — atribución estacional invertida (§1.3) — `references/02-eda.md`
- Reescrita la viñeta "Efecto regional": la pérdida es de la **estación seca** (nov–feb), hasta **−29,9 %** (dic-2024), **−16,9 %** (dic-2023), **−11,8 %** (ene-2024); en la **estación húmeda** (abr–oct) la diferencia es **≤ 0,0004 %** y hay **0** celdas-mes con diario=0; marzo transicional (2024: **−0,017 %**, 36 celdas-mes). Evidencia: celda 8 del notebook 0-0, columna `dif_regional_pct` (el informe decía "celda 7" → corregido a "celda 8").
- Cabecera del informe: nota de **Ronda 3 (atribución estacional corregida)**.
- Coherencia: §1.3 "Consecuencia práctica" y §2.5 "Cautión adicional" aclarados — los ceros del diario se concentran en la estación seca, pero un 0 del diario no significa que ese día no lloviera. §2.5 y §3 revisados: no queda ninguna otra atribución seco/húmedo invertida.

### B2 — tests que muerden las relaciones escritas — `tests/test_eda_report_numbers.py`
- Helper `_meses_diario_vs_mensual(ds_m, ds_d)` extraído del bucle inline de `_calcular`; `_calcular` ahora expone `dif_regional_*`, `celdas_diario_cero_*`, `dif_regional_max_abr_oct`, `celdas_diario_cero_abr_oct`, `dif_regional_2024_03`, `celdas_diario_cero_2024_03`.
- Helper `_linea(texto, prefijo)` para asercionar sobre **la línea concreta** del informe (si no, la nota de cabecera enmascaraba la mutación de estación).
- `test_relacion_escrita_entre_el_total_anual_y_la_tasa_diaria`: exige `1.178,3/365` y `3,23 mm/día` en la fila §1.2 de `ghana_regional_monthly.csv`; prohíbe la flecha/operador que una `3,217 mm/día` con `1.178,3 mm/año`; contrasta con `regional_anual_equiv_diaria == 3.23` y `regional_tasa_diaria_media == 3.217`.
- `test_atribucion_estacional_de_la_diferencia_regional`: recalcula mes a mes desde los NetCDF crudos y exige que los 4 meses secos tengan `dif_regional_pct < 0`, los 7 meses húmedos `|dif| <= 0.001` y `0` celdas con diario=0, que todo mes con `dif <= -0.1` esté en {11,12,1,2} y en los meses más secos; luego comprueba en la viñeta `- **Efecto regional**:` los fragmentos "estación seca (nov–feb)", "**−29,9 %** (dic-2024)", "**−16,9 %** (dic-2023)", "**−11,8 %** (ene-2024)", "En la **estación húmeda** (abr–oct)", "**≤ 0,0004 %**", "no hay **ninguna** celda-mes con diario=0", "marzo es transicional (2024: **−0,017 %**, 36 celdas-mes)" y que no reaparezca la frase invertida.
- Suite del fichero: 26 → **28 tests**.

### Extra — autoría y reejecución de notebooks
- Cabecera de los 3 notebooks: `> **Autor:** `Alejandro Cancelas Chapela``. Nombres de fichero intactos (los referencian los criterios).
- Los 3 reejecutados con salidas, 0 errores: 0-0 (20 celdas, 9 con salida), 0-1 (23/11), 0-2 (17/7). Sin rutas absolutas en las salidas (init.sh: 42 salidas sin rutas absolutas).

## Criterios de aceptación (con el comando que lo demuestra)
1. Atribución estacional correcta → `uv run pytest tests/test_eda_report_numbers.py -q -p no:cacheprovider` → `28 passed`; el propio test recalcula la verdad desde `data/raw/chirps/*.nc`.
2. Cifras del informe con origen en salida ejecutada → mismo test (28 passed) + `grep -nE "seco|húmed|estación" references/02-eda.md` (todas las coincidencias coherentes; §2.5 y §3 sin atribución invertida).
3. Tests que muerden → batería de 7 mutaciones, **las 7 muerden**: flecha falsa → `FAILED test_relacion_escrita_entre_el_total_anual_y_la_tasa_diaria` (1 failed, 27 passed); estación invertida → `FAILED test_atribucion_estacional_de_la_diferencia_regional` (1 failed, 27 passed); ~0 en seca → FAILED test_atribucion…; signo `+29,9 %` → 2 failed; negación "ninguna" anulada → 1 failed; `0,0400 %` → 2 failed; "35 celdas" → 2 failed. Informe restaurado tras cada una (md5 idéntico al original).
4. Autoría de los notebooks → cabecera de los 3 con el autor; nombres intactos.
5. Notebooks reejecutados sin errores → 0 errores en los 3.
6. Entorno verde → `./init.sh` → `ENTORNO LISTO`, `pytest 163 passed, 6 deselected, 13 warnings in 100.04s`.

## Evidencia

### Autocomprobación (flecha falsa reintroducida)
```
>>> MUTACION: flecha falsa reintroducida
E   AssertionError: el informe debe escribir la relacion correcta (1.178,3/365)
FAILED tests/test_eda_report_numbers.py::test_relacion_escrita_entre_el_total_anual_y_la_tasa_diaria
======================== 1 failed, 27 passed in 25.29s =========================
--- restaurado:
59da813322626764ab9378a248e7bf66  references/02-eda.md
59da813322626764ab9378a248e7bf66  /tmp/opencode/02-eda.final.bak
============================= 28 passed in 24.49s ==============================
```

### Verificación
```
$ uv run pytest tests/test_eda_report_numbers.py -q -p no:cacheprovider
28 passed in 24.74s

$ uv run ruff check mal_data_climate/ tests/
All checks passed!

$ uv run ruff format --check tests/test_eda_report_numbers.py
1 file already formatted

$ uv run mypy --strict tests/test_eda_report_numbers.py
Success: no issues found in 1 source file

$ make test
163 passed, 6 deselected, 13 warnings in 98.09s (0:01:38)

$ ./init.sh
✔ pytest   163 passed, 6 deselected, 13 warnings in 100.04s (0:01:40)
━━ ENTORNO LISTO ━━  1 aviso(s)
```

### Deuda de lint: 0 nueva
`ruff format --check` y `mypy --strict` fallan en 14 ficheros y 3 ficheros respectivamente, **idénticos a HEAD** (verificado con `git archive HEAD` → mismos 14 ficheros / mismos 23 errores). `tests/test_eda_report_numbers.py` no aparece en ninguna de las dos listas → este cambio no añade deuda.

## Qué falta
- Nada de esta ronda. Queda pendiente la re-revisión del reviewer (R-2 y R-7) y el cierre de `EDA-001` por el líder.
