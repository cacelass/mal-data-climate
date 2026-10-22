# reviewer · EDA-001

- **Fecha:** 2026-10-22
- **Veredicto:** aprobado
- **Certeza:** 0.93

# EDA-001 — Revisión ronda 4/4 (reapertura tras rechazo)

- **Alcance:** verificación desde cero, sin leer la narrativa del implementer: recálculo propio sobre los NetCDF crudos (`/tmp/opencode/verify_eda_r4.py`, `/tmp/opencode/verify_eda_r4_c.py`), 10 mutaciones del artefacto (`/tmp/opencode/mutar_r4.py`), copia del repo sin `data/`, HEAD vs working tree para la deuda de lint/typecheck, y lectura de las salidas de los 3 notebooks.
- **Puerta:** `uv run python -m agents --json run harness gate` → `success: true` (`ready: true`, 0 errores, 1 aviso de entorno) — ejecutada al inicio y al final de la ronda. `./init.sh` → `ENTORNO LISTO` (exit 0).

## Criterios (rúbrica R-1..R-7)

**R-1: cumplido** — los 6 criterios de aceptación se cierran con salida real:
- *Notebook 0-0 de principio a fin sin errores y con el dataset en `data/raw/`*: 10 celdas de código, las 10 con `execution_count`, **0 salidas de tipo `error`**; `data/raw/` con `chirps/{ghana_chirps_monthly_1981_2024.nc, ghana_chirps_daily_2023_2024.nc}`, `dem/ghana_dem_glo30.tif`, `jrc_gsw/ghana_gsw_occurrence.tif`, `enso/{oni.csv,nina34.csv}` y `manifest.json` (5 entradas: `chirps`, `chirps_daily`, `dem`, `enso`, `jrc_gsw_occurrence`).
- *`data list_datasets`*: `uv run python -m agents run data list_datasets` → `success: true`, "4 archivo(s) de datos encontrado(s)": `data/raw/manifest.json`, `data/interim/ghana_chirps_cell_climatology.csv`, `data/processed/ghana_cells.csv`, `data/processed/ghana_regional_monthly.csv`.
- *`notebook extract_outputs`*: → `success: true`, `n_cells_with_output: 11`, `n_images: 3` en el 0-1; 9 en el 0-0 y 7 en el 0-2; `errored: false` en todas las celdas de los tres.
- *Hallazgos en `references/02-eda.md`*: §1.1 (tamaño en bytes y MB, dtypes, % de nulos, cardinalidad, cobertura), §1.2 (tablas interim/processed con forma y columnas), §1.3 (rarezas: diario≠mensual, nulos ENSO, bug de cruce por float, bordes de sink), §2.1–2.5 (climatología, sinks, ENSO, clustering, rachas). Cada figura recalculada por mí coincide (ver R-7).
- *Respuesta escrita a SCOPE-001*: §3 "La pregunta de SCOPE-001, respondida por escrito" — ¿Qué SÍ / ¿Qué NO / ¿Qué falta (tabla con 7 filas) / resumen en dos frases. Coherente con el cuerpo: afirma que el mensual no puede sostener 7–14 días y que las rachas diarias no discriminan sinks (77,4 % vs 78,6 %; Spearman −0,082), que es exactamente lo que miden §2.5 y §1.3.
- *`./init.sh`*: `ENTORNO LISTO`, exit 0 (1 aviso: "python3 es 3.13, el proyecto declara 3.12" — entorno, no del cambio).

**R-2: cumplido** — los tests mordieron las relaciones escritas. Reproduje **10 mutaciones** del informe (todas en rojo, y el fichero restaurado byte a byte después de cada una: sha256 `9ef752fdbce4acbb7c25e8b7bcdf8a5c17c643f93aa2d760d12a03abb0288419`):
  1. reintroducir la flecha falsa "3,217 mm/día ⇒ 1.178,3 mm/año" → FAILED `test_relacion_escrita_entre_el_total_anual_y_la_tasa_diaria`;
  2. invertir la estación (seca→húmeda) → FAILED `test_atribucion_estacional_de_la_diferencia_regional`;
  3. reponer la frase antigua "en meses secos la diferencia regional es ~0" → FAILED `test_atribucion_estacional_de_la_diferencia_regional`;
  4. cambiar el signo "−29,9 %" → "+29,9 %" → FAILED `test_atribucion_estacional_de_la_diferencia_regional`;
  5. "≤ 0,0004 %" → "~0 %" → FAILED `test_atribucion_estacional_de_la_diferencia_regional`;
  6. "≤ 0,0004 %" → "≤ 0,0400 %" → FAILED `test_cifras_del_informe_tienen_origen`;
  7. "36 celdas-mes" → "35 celdas-mes" → FAILED `test_atribucion_estacional_de_la_diferencia_regional`;
  8. "dic-2024" → "nov-2024" en la flecha seca → FAILED `test_atribucion_estacional_de_la_diferencia_regional`;
  9. "dic-2023" → "ene-2023" → FAILED `test_atribucion_estacional_de_la_diferencia_regional`;
  10. "la pérdida **no** es de la estación seca" → FAILED `test_atribucion_estacional_de_la_diferencia_regional`.
  Los dos bloqueantes de la ronda anterior quedan cerrados con tests que atacan la frase, no solo la cifra: la flecha falsa está prohibida por literal **y** por un regex de implication (`⇒|→|=>|->|×|*365|x365|=`) aplicado a todo el documento; y la atribución estacional está atada a un **cálculo hecho desde los NetCDF** (`_meses_diario_vs_mensual(ds_m, ds_d)` recalcula los 24 meses), no a una comparación de cadenas: el test afirma `(seca.dif<0).all()`, `(humeda.|dif| ≤ 0.001).all()`, `(humeda.diario_cero==0).all()`, `con_perdida ⊆ {11,12,1,2}` y que los tres meses citados están entre los más secos por climatología (`climatologia_mes_XX ≤ 0.5`).
  Verificado además: `pytest tests/test_eda_report_numbers.py` → **28 passed**; `pytest` completo → **163 passed, 6 deselected**; copia del repo sin `data/` → **28 skipped**, 0 errores (suite completa: 135 passed, 28 skipped).

**R-3: cumplido** — un dueño por recurso: el paquete de descarga vive en `mal_data_climate/data/download/` (el manifiesto lo escribe solo `base.write_manifest_entry`; chirps/dem/enso/jrc_gsw/era5/cli son clientes que le piden los datasets); los notebooks 0-0/0-1/0-2 solo leen `data/` y no escriben nada en el repo; `harness/featureslist.json` y `harness/progress/` los escribe el agente `harness` (`touched_files` es campo del harness: `agents/agents/harness_agent.py:608`); `init.sh` es la puerta; `agents/rubric.py` es del arnés; el informe, en `references/02-eda.md`; los tests, en `tests/`. Ningún fichero de `data/` ni de `references/` lo escribe código de producción.

**R-4: cumplido** — el diff está en alcance y todo lo tocado está declarado en `touched_files` de EDA-001 (paquete de descarga, 3 notebooks, informe, tests, `init.sh` §4b, `Makefile`, `README.md`, `pyproject.toml`/`uv.lock`, `docs/source/conf.py`, `.gitignore`, `agents/rubric.py` con R-7, `harness/featureslist.json`). Deuda de lint/typecheck **idéntica a HEAD**: `ruff format --check` → los mismos **14 ficheros** (ninguno tocado por la feature: `make_dataset.py`, `build_features.py`, `predict_model.py`, `train_model.py`, `paths.py`, `visualize.py` + 8 de `tests/`); `mypy --strict` → los mismos **23 errores en 3 ficheros** (`build_features.py`, `train_model.py`, `visualize.py`, todos de la plantilla); `ruff check` → All checks passed. Cero deuda nueva. El cambio de autoría (README, `pyproject.toml`, `docs/source/conf.py` y ahora las cabeceras markdown de los 3 notebooks → "Alejandro Cancelas Chapela") es declarado y veraz; los nombres de fichero de los notebooks se mantienen porque los criterios los referencian.

**R-5: cumplido** — no hay abstracción anticipada: en `mal_data_climate/data/download/` no hay ni una ABC, ni un Protocol, ni un registro; `AOI`, `Grid`, `StacItem`, `MonthCache` son value objects con usos reales. `uv run python -m agents --json run review review_package --within mal_data_climate` → `verdict: "correct"`, sin P0/P1 (P2/P3: funciones largas y dos pares con estructura AST idéntica en `cli.py` — deuda de estilo, no bloqueante).

**R-6: cumplido** — `uv run python -m agents --json run secrets scan` → 13 hallazgos, **todos** en `agents/tests/test_redaction.py` (9) y `agents/tests/test_secrets_agent.py` (4): fixtures de prueba del propio arnés, preexistentes en HEAD y **no tocados** por la feature (`git diff HEAD --name-only -- agents/tests/` → 0). Cero hallazgos en el paquete, los tests nuevos, los notebooks o el informe. Rutas absolutas: `init.sh` §4b → "42 salidas sin rutas absolutas"; mi propio barrido de las salidas de los 3 notebooks → 0 coincidencias de `/home/`, `/Users/`, `/root/`; en los ficheros de la feature, las únicas apariciones de `/home/` están en los patrones del propio detector de `init.sh` y en la documentación del README.

**R-7: cumplido** — recalculé **desde los datos crudos**, con mi propio script (no con el del test), todas las cifras del informe:
- *Unidades*: mensual `units="mm"` con `cell_methods="time: sum within days time: sum within months"` (acumulación); diario `units="mm/day"`; 528 meses (1981-01..2024-12) y 731 días consecutivos sin saltos.
- *Diario vs mensual*: 299.040 celdas-mes (12.460 × 24); sentido 1 = 34.255 (**11,45499 %**); sentido 2 = **0**; `max(suma_diaria − mensual)` = **0,0002136 mm** (float32) / 0,0001140 (float64) → el informe dice 0,000214 mm ✓; en las celdas con diario=0 el mensual nunca pasa de **4,9996 mm** (informe: 5,00 mm) y todas tienen 28–31 días con dato ✓.
- *Atribución estacional (B1)*: recálculo mes a mes → la pérdida es de la **estación seca**: dic-2024 **−29,8706 %**, dic-2023 −16,8828 %, ene-2024 −11,8300 %, ene-2023 −6,9676 %, nov-2024 −4,5822 %, feb-2024 −3,6605 %, feb-2023 −3,3056 %, nov-2023 −0,2890 %; en la **estación húmeda** (abr–oct) |dif| máximo = **0,000359 %** (informe: ≤ 0,0004 %) con **0** celdas-mes con diario=0; marzo transicional: 2024 −0,01716 % (informe: −0,017 %) con 36 celdas-mes. La clasificación seco/húmedo es coherente con la climatología regional del propio informe (Ene 0,24 · Dic 0,43 · Nov 1,19 mm/día son los tres meses más secos; Abr–Sep 3,35–6,16 los más húmedos). La viñeta (§1.3, línea 53) está **corregida**, cita la **celda 8 del notebook 0-0** (índice 7, 1-based = la que imprime `dif_regional_pct` — verificado) y **no queda ninguna otra atribución invertida** (§1.3 "Efecto regional", nota de cabecera "Ronda 3", §2.5 caution y §2.1 son coherentes entre sí y con los datos).
- *Relación flecha/tasa*: `anual_medio/365 = 3,228222` → **3,23 mm/día**, frente a la media de tasas mensuales **3,216955** → **3,217 mm/día**: no son el mismo número (la flecha que los unía era falsa y ahora el informe lo dice explícitamente).
- *Resto de cifras*: 1.178,3 mm/año (regional y por celda; mediana 1.134,5, mín 681,4, máx 2.249,8, std 211,8), rango anual 853,2–1.385,4, 12.491 celdas con dato / 1.509 océano / 14.000 en rejilla, 149.892 valores mensuales (1,15e-07–547,30; media 98,19; mediana 100,88; skew 0,38; kurtosis −0,63), mes más lluvioso 225,6 (143,2–547,3), **305 sinks (2,4418 %) y 281 con 8 vecinos estrictos**, el bug de cruce (844 sin cruzar → 284 sinks falsos → 305 reales), rachas (747.075/638.244/643.487/568.078; máx 22/19/17/18 días; ≥7 días 48,33/74,33/22,96/34,33 %; ≥14 días 1,77/1,69/0,10/0,17 % con 13 y 21 celdas; sink 77,4 %/3,9 % vs no-sink 78,6 %/3,3 %; media de racha máxima 8,8 en ambos; Spearman −0,082/−0,069 y −0,116/−0,091), ENSO (−0,027/−0,028/−0,032/−0,035; fases 2,87/2,78/3,65 con n=141/137/250; nulos 4 en ONI y 6 en Niño 3.4, ambos en los meses no publicados), clustering (silhouette 0,304; 1.188/4.367/4.021/2.610/**305**; el cluster de 305 es `is_sink` con media 1,0), nulos 10,78/11,00/4,21/8,47 %, tamaños (29.589.642 / 40.959.017 / 921.361.717 / 576.734.790 / 11.691 / 31.121 B), sha256 (mensual `0919eb31…94b8c0` = el del manifiesto; diario `f1e187b3…13f827`; array de precipitación `119a404f…919362`), manifest 3.534 B con 5 entradas y licencia CC-BY-4.0 en `chirps_daily`, interim 12.491 × 17 sin nulos ni duplicados, `ghana_cells.csv` 12.491 × 27, `ghana_regional_monthly.csv` 528 × 4.

## Bloqueantes

(ninguno — los dos bloqueantes de la ronda 3, B1 (R-7) y B2 (R-2), están resueltos y verificados desde cero)

## No bloqueante

- **Población de dos estadísticas de §1.1**: "Elevación media por celda CHIRPS: mediana 191,82 m, media 206,66 m" y "GSW: media 14,35" son las de las **12.491 celdas con dato** (salida del notebook 0-1, celda 6: `count 12491, mean 206.663268, 50% 191.819847`), no las de la rejilla completa con DEM válido (13.410 celdas → 181,10 / 192,50 m; GSW 16,51). El informe es coherente consigo mismo y los números vienen de una salida ejecutada, pero convendría que §1.1 dijera "sobre las 12.491 celdas con dato" para que nadie los recalcule sobre la rejilla y vea otra cosa.
- `data list_datasets` solo indexa `.csv/.parquet/.json` (comportamiento de la plantilla): los `.nc`/`.tif` crudos no aparecen en su lista; lo que registra las 5 descargas es `data/raw/manifest.json`, que sí aparece.
- `review review_package --within mal_data_climate`: P2/P3 de estilo en el paquete de descarga (`download_chirps_daily` 78 líneas, `cli.main` 81, `write_mosaic` 20 ramas, `parse_years`/`parse_months` y `chirps_output`/`chirps_daily_output` con estructura idéntica). Deuda de las rondas anteriores de esta misma feature; no bloquea.
- `init.sh` mantiene 1 aviso de entorno (python3 3.13 vs 3.12 declarado) y `harness/progress/current.md` tiene la bitácora en "(pendiente)" (fichero del `harness`; el informe del implementer está en `harness/progress/implementer-EDA-001.md`).
- La autocorrección de la ronda 3 (R-7 operativo en `agents/rubric.py`) queda anotada en la rúbrica; no hace falta una regla nueva: los 10 fallos que mordían ya están cubiertos por pruebas, y la ambigüedad de población de arriba es la primera vez que aparece — si se repite, pasa a criterio de revisión.

## Historial de esta feature (el fichero se reescribe en cada ronda)

- Ronda 1: rechazada (cifras sin origen en el informe; nulos ENSO y denominador de celdas-mal calculados) → nació R-7 en `agents/rubric.py`.
- Ronda 2: rechazada (flecha falsa "3,217 mm/día ⇒ 1.178,3 mm/año" sin test que la mordiera; falta de trazabilidad del diario) → nació la cláusula de relaciones de R-7.
- Ronda 3: rechazada (B1: atribución seco/húmedo invertida en §1.3; B2: las relaciones escritas en prosa no las mordía ningún test).
- Ronda 4 (esta): **aprobada**. Los 2 bloqueantes de la ronda 3 están resueltos y protegidos por tests que muerden; sin bloqueantes nuevos.
