# Historial del arnés

Registro append-only de features completadas. Es el changelog del trabajo hecho
por agentes: qué se cerró, con qué evidencia y qué quedó pendiente.

Formato de cada entrada:

```
## <FEATURE-ID> — <título>

- **Cerrada:** YYYY-MM-DD
- **Verificación:** ./init.sh en verde · N tests pasando
- **Cambios:** rutas de los ficheros tocados
- **Decisiones:** lo que se eligió y por qué (solo si no es obvio desde el código)
- **Pendiente:** lo que se dejó fuera a propósito
```

---

_(sin features completadas todavía — este proyecto acaba de generarse)_

## SCOPE-001 — Definir qué se quiere resolver

- **Cerrada:** 2026-10-18
- **Verificación:** ./init.sh en verde · 49 passed, 13 warnings in 80.18s (0:01:20)
- **Revisión:** sin informe de reviewer
- **Cambios:** _(no indicados)_
- **Decisiones:** _(ninguna reseñable)_
- **Pendiente:** _(nada)_

<details><summary>Evidencia</summary>

```
references/00-objetivo.md creado. Init.sh --quick en verde.
```

</details>

## RESEARCH-001 — Qué se sabe ya sobre este problema

- **Cerrada:** 2026-10-18
- **Verificación:** ./init.sh en verde · 49 passed, 13 warnings in 71.92s (0:01:11)
- **Revisión:** sin informe de reviewer
- **Cambios:** _(no indicados)_
- **Decisiones:** _(ninguna reseñable)_
- **Pendiente:** _(nada)_

<details><summary>Evidencia</summary>

```
references/01-estado-del-arte.md creado con síntesis de 12 papers: tabla toma/descarta, rangos numéricos con fuentes, huecos identificados, referencias agrupadas por tema.
```

</details>

## EDA-001 — Exploración inicial en los notebooks

- **Cerrada:** 2026-10-22
- **Verificación:** ./init.sh en verde · 163 passed, 6 deselected, 13 warnings in 100.33s (0:01:40)
- **Revisión:** aprobado · μ.cert 0.93
- **Cambios:** mal_data_climate/data/download/,mal_data_climate/data/__init__.py,tests/test_download_base.py,tests/test_download_chirps.py,tests/test_download_dem.py,tests/test_download_enso.py,tests/test_download_jrc_gsw.py,tests/test_eda_report_numbers.py,notebooks/0-0-David Fierrez Mazuera-DescargaDatos.ipynb,notebooks/0-1-David Fierrez Mazuera-ProcesamientoDatos.ipynb,notebooks/0-2-David Fierrez Mazuera-Ejecucion.ipynb,references/02-eda.md,pyproject.toml,uv.lock,Makefile,init.sh,.gitignore,README.md,docs/source/conf.py,agents/rubric.py
- **Decisiones:** 1) CHIRPS mensual = acumulacion en mm (NO mm/dia): verificado celda a celda contra el diario; attrs units=mm y manifest regenerado (sha 0919eb31). El diario es mm/dia y PIERDE precipitacion en la estacion seca (nov-feb, hasta -29,9% en dic-2024): el producto diario no es la suma de los diarios del mensual. 2) Estacion invertida detectada y corregida: la perdida es de la SECA, no de la humeda (abr-oct |dif|<=0,0004% y 0 celdas diario=0). 3) Cifras del informe atadas a calculo ejecutable: tests/test_eda_report_numbers.py recalcula desde los NetCDF y falla si el informe se queda viejo o si se invierte una atribucion (10/10 mutaciones detectadas por el reviewer); R-7 endurecido en agents/rubric.py. 4)(init.sh) check 4b que falla si las salidas de los notebooks llevan rutas absolutas. 5) Red: workers 8->4 (el servidor CHC se cuelga) con cache reanudable por mes; Planetary Computer se firma en serie con backoff por 429. 6) Mosaicos DEM/GSW: se valida cobertura STAC y se falla si un chunk falla (un fallo silencioso dejo un DEM con 92,8% nodata). 7) Sin credenciales no hay ERA5/SoilGrids/SMAP: se documenta como hueco para SCOPE-001; el diario de CHIRPS solo cubre 2023-2024. 8) Autoria real (Alejandro Cancelas Chapela) en README/pyproject/docs/source/conf.py y cabeceras de los notebooks; los nombres de fichero de los notebooks conservan el de la plantilla porque los criterios de aceptacion los referencian. 9) Deuda de lint/typecheck preexistente (14 ficheros ruff format, 23 errores mypy) no atribuible a la feature.
- **Pendiente:** _(nada)_

<details><summary>Evidencia</summary>

```
✔ pytest 163 passed, 6 deselected, 13 warnings in 99.70s (0:01:39) | ✔ rutas absolutas 42 salidas sin rutas absolutas | ━━ ENTORNO LISTO ━━ 1 aviso(s) | ./init.sh exit 0 | make test: 163 passed, 6 deselected
```

</details>
