# GLOBAL-012 — Piloto de presupuesto de disco (3 zonas de Ghana)

Piloto que corre el bucle completo de `ExplorationLoop` (GLOBAL-004) de
punta a punta sobre tres zonas de Ghana, con presupuesto de disco
acotado por zona y total, y purga la cache cruda al terminar verificando
en disco real que el derivado queda bajo presupuesto.

Código: `mal_data_climate/ml/pilot.py` · Tests: `tests/test_pilot.py` ·
Resultado de la demo commiteado: `docs/references/11-piloto-resultado.json`.

## Qué valida y qué no (contexto honesto)

En este entorno no hay red ni datos reales masivos: las descargas son las
**simuladas** de GLOBAL-004 (`data_nature: "simulated_no_network"` en el
JSON). Por tanto el piloto valida:

- que el bucle corre de punta a punta por zona con presupuesto acotado;
- la **contabilidad** de presupuesto (bytes del `Budget`, pasos, nodos,
  peticiones, puntos sobre gate);
- la purga de la cache cruda escrita en disco temporal y la medición
  `du` real del derivado que queda.

Los GB de descarga se **estiman** con los bytes contados por el `Budget`
de GLOBAL-004, **no se miden de red**. El `du` sí se mide sobre la cache
real generada en disco temporal por el piloto, pero esa cache es
sintética: su tamaño lo fija la misma contabilidad simulada.

## Zonas del piloto (criterio explícito)

Tres zonas a lo largo del gradiente sur–norte de Ghana, con el mismo
radio (50 km) para que la contabilidad por paso sea comparable. Son datos
tipados (`PilotZone` en `pilot.py`: bioma, régimen de lluvia, transmisión,
semilla lat/lon y radio).

| Zona | Semilla (lat, lon) | Radio | Bioma | Régimen de lluvia | Transmisión |
|---|---|---|---|---|---|
| Húmeda sur (`south_humid`, Kumasi) | 6,69, -1,62 | 50 km | bosque húmedo meridional (rainforest / semideciduo) | bimodal, ~1.200–1.500 mm/año (picos may–jun y sep–oct) | perenne y alta todo el año |
| Transicional centro (`central_transition`, Techiman) | 7,59, -1,93 | 50 km | transición bosque-sabana (mosaico) | transición bimodal→unimodal, ~1.100–1.300 mm/año | estacional mesoendémica, pico tras las lluvias |
| Seca norte (`north_dry`, Tamale) | 9,41, -0,85 | 50 km | sabana seca guineana/sudanesa | unimodal, ~900–1.100 mm/año concentrados jun–sep | fuertemente estacional, epidémica tras la estación húmeda corta |

Justificación: son los dos extremos del gradiente (criaderos permanentes
en el sur vs. lluvia corta e irregular en el norte) más el punto medio
donde el régimen cambia de bimodal a unimodal. Si el piloto cabe en las
tres, cabe en el gradiente completo de Ghana.

## Presupuesto declarado (`PilotConfig`)

| Parámetro | Valor |
|---|---|
| Disco por zona | ≤ 6 GB (6.000.000.000 bytes) |
| Disco total | ≤ 20 GB (3 × 6 GB = 18 GB, margen de 2 GB) |
| Pasos por zona (piloto completo / demo) | 30 / 5 |
| Ventanas por paso (= peticiones por paso) | 1 |
| Tiempo máximo por zona (Budget) | 3.600 s |

1 GB = 1.000.000.000 bytes (decimal). El presupuesto por zona es también
el `max_bytes` del `Budget` de GLOBAL-004 para esa zona: el bucle se
detiene si lo agota.

## Qué se reporta por zona

- **GB estimados**: `Budget.used_bytes` de GLOBAL-004
  (`int(pi · radio_km**2)` por ventana; con radio 50 km, ~7.853 bytes/paso).
- **Horas**: tiempo de pared (`perf_counter`) del bucle simulado, en horas.
- **Nodos visitados**: puntos evaluados por el bucle.
- **Peticiones**: pasos ejecutados × ventanas por paso (1).
- **Puntos sobre gate**: evaluaciones con CRPS < 1,0 (gate de SCOPE-001).

## Purga y verificación `du`

Por zona el piloto escribe en un directorio temporal de trabajo:

```
work/<zona>/cache/raw/step_XXXX.bin   # cache cruda simulada (1 fichero/paso, tamaño = delta del Budget)
work/<zona>/derived/state.json        # derivado que sobrevive (estado persistido del bucle)
```

Al terminar el bucle, `purge_raw_cache(cache_dir, derived_dir, budget)`
(función separada y testeable) borra el árbol `cache/` completo y mide
el derivado con `measure_disk_bytes`: suma recursiva por `os.walk` del
tamaño real en disco de los ficheros (`st_blocks·512`, o `st_size` si el
FS no reporta bloques) — sin subprocess `du`. Verifica
`derivado ≤ presupuesto por zona`.

## Resultado de la demo ejecutada

`python -m mal_data_climate.ml.pilot --demo` (5 pasos/zona, en tmp).
Etiquetado como demo en el JSON (`is_demo: true`, `mode: "demo"`); el
único número no reproducible entre corridas es el tiempo de pared.

| Zona | Pasos | Nodos | Peticiones | Est. GB | Sobre gate | Depresiones | Cache cruda antes de purgar | Derivado tras purga |
|---|---|---|---|---|---|---|---|---|
| Húmeda sur | 5 | 5 | 5 | 0,000039265 (39.265 B) | 4/5 | 17 | 40.960 B en disco | 12.288 B ≤ 6 GB ✓ |
| Transicional centro | 5 | 5 | 5 | 0,000039265 (39.265 B) | 4/5 | 15 | 40.960 B en disco | 12.288 B ≤ 6 GB ✓ |
| Seca norte | 5 | 5 | 5 | 0,000039265 (39.265 B) | 4/5 | 13 | 40.960 B en disco | 12.288 B ≤ 6 GB ✓ |
| **Total** | 15 | 15 | 15 | **0,000117795 GB** (117.795 B) | 12/15 | 45 | purgada en las 3 zonas | bajo presupuesto en las 3 |

Tiempo de pared total de esta corrida: del orden de 10⁻⁷ h (bucle
simulado en CPU local; no es tiempo de descarga; el valor exacto varía
entre corridas y queda en el JSON). La cache cruda se purgó en las
tres zonas (`cache_removed: true`, liberados 40.960 B por zona medidos
en disco) y cada derivado (`state.json`) quedó en 12.288 B en disco,
muy por debajo de los 6 GB por zona.

## Veredicto: GO (condicionado a la contabilidad simulada)

**GO**: según la contabilidad del piloto, el estudio cabe en 20 GB —
el estimado total (0,000118 GB en la demo) está órdenes de magnitud
por debajo del total, cada zona está por debajo de sus 6 GB y el
derivado post-purga cumple en las tres zonas. El veredicto va en el
JSON commiteado (`verdict.status: "go"`, `fits_in_total_budget: true`)
con sus razones.

Supuestos del veredicto:

1. Descargas simuladas por GLOBAL-004; sin red ni datos reales masivos.
2. GB estimados = bytes del `Budget` (`int(pi·radio²)` por ventana),
   1 GB = 1.000.000.000 bytes.
3. 1 ventana (1 petición) por paso: peticiones = pasos × ventanas/paso.
4. Horas = tiempo de pared del bucle simulado; no incluye latencia ni
   throughput de red.
5. La cache cruda se escribe en disco temporal (1 fichero/paso, tamaño =
   delta del `Budget`) y el `du` post-purga se mide con
   `os.walk` + `st_blocks`/`st_size`.
6. El derivado superviviente es `derived/state.json` por zona.
7. La demo corre 5 pasos/zona (vs. 30 del piloto completo); sus totales
   son los de la corrida reducida y van etiquetados como demo.

## Limitaciones

- GLOBAL-004 cuenta `int(pi·radio_km²·1)` bytes por ventana (~7.853 B
  con radio 50 km): muy por debajo del volumen real de una ventana
  ERA5/producto equivalente. El GO **no** extrapola volúmenes reales de
  descarga; con la contabilidad heredada el presupuesto nunca está en
  riesgo, lo que dice poco del volumen real y mucho de lo trivial que es
  la estimación simulada por paso.
- El tiempo medido es CPU local del bucle simulado, no descarga real.
- La cache purgada es sintética (tamaño fijado por la contabilidad
  simulada); el `du` es real sobre esos ficheros, pero no valida el
  tamaño de una descarga real.
- La demo usa menos pasos que el piloto completo; para el estudio real
  habría que repetir la contabilidad con volúmenes por producto/ventana
  reales y sustituir el `Budget` simulado por bytes de red medidos.

## Cómo reproducirlo

```bash
OMP_NUM_THREADS=1 MKL_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 \
  uv run python -m mal_data_climate.ml.pilot --demo   # escribe docs/references/11-piloto-resultado.json
OMP_NUM_THREADS=1 MKL_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 \
  uv run pytest tests/test_pilot.py -q
```
