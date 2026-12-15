# reviewer · HYDRO-003

- **Fecha:** 2026-12-15
- **Veredicto:** aprobado
- **Certeza:** 0.90

# reviewer · HYDRO-003 — enmienda de HYDRO-001

APROBADO contra el contrato enmendado HYDRO-003 (alta del lider en
featureslist.json, criterios literales verificados por mi), tal como
prescribi en reviewer-HYDRO-001 r2. Este aprobado cierra la calibracion
real contra el proxy mensual ejecutada y reportada tal cual; NO cierra
HYDRO-001, que permanece blocked con el criterio diario RMSE<3d pendiente
de observacion diaria de campo. Verificacion acotada ordenada (sin suite
completa ni gate: gate rojo por DATA-011 en curso, ajeno a HYDRO; el gate
completo lo exige harness finish al cerrar).

## Criterios (rubrica R-1..R-6, + R-7)
R-1: cumplido — HYDRO-003 criterio a criterio, re-verificado por mi hoy
sobre la misma evidencia de r2:
(1) SI — SoilGrids 2.0 VRT files.isric.org sin clave, 63 celdas 0,05deg
AOI Kumasi, 62/63 con dato y celda (95,37) sin suelo documentada; sha256
recomputado f29d3c4f... (19098 B) coincide con datos.json; medias AOI
0-5cm arcilla 0,2238/limo 0,2372/arena 0,5389 reproducidas desde parquet
en r2.
(2) SI — ET0 FAO-56 calculada desde ERA5/Open-Meteo 2020 real (366d,
media 3,53 mm/d), etiquetada como calculada en doc y datos.json; fallos
literales TerraClimate 404 y ausencia de credenciales CDS registrados;
sin claim MOD16/GLEAM/FLUXNET.
(3) SI — GSW MonthlyHistory VER4-0 2020, 12 ventanas con sha256 por mes
en datos.json (recomputados en r2; derivado eaa5dc4b... y openmeteo
866737fc... re-verificados hoy), faltantes declarados (Jul 100%, Sep
99,5% sin dato), celda estacional (93,35) identificada como unica con
criterio (>=1% agua, <1% permanente; lago (99,41) descartado).
(4) SI — calibracion rejilla 1-param contra proxy mensual reportada tal
cual: primaria borde x0,05 RMSE 65,74d bias -59d; extendida RMSE 23,51d;
Monte Carlo 200 muestras semilla 7 percentiles [0/1,5/10]d. Verificado en
datos.json hoy (claves primary/extended/monte_carlo).
(5) SI — 07-hidrologia.md declara en encabezado SIN validacion diaria y
que el criterio <3d no es demostrable con GSW; assumptions/limitaciones y
procedencia completa (URLs, hashes, fallos REST/FTP) en doc + datos.json.

R-2: cumplido — OMP_NUM_THREADS=1 pytest tests/test_hydrology.py
tests/test_hydrology_real.py -q -> 37 passed (ejecutado por mi hoy);
incluye integracion con parquet reales y funciones nuevas de suelo/GSW/PM.

R-3: cumplido — hydrology.py + soilgrids_loader.py en mal_data_climate/ml/,
tests propios, doc/datos en docs/references/, datos en data/processed/
(fuera de git). Backlog/progreso solo via harness.

R-4: cumplido (acotado) — git status acotado: hydrology.py y
07-hidrologia.md modificados; soilgrids_loader.py, test_hydrology_real.py
y 07-hidrologia-datos.json nuevos; featureslist.json modificado por la
enmienda del lider/DATA-011 en paralelo (ajeno, no tocado por mi).

R-5: cumplido — funciones concretas sin interfaz anticipada.

R-6: cumplido (acotado) — grep secretos/rutas absolutas en ficheros
HYDRO: 0 hits; ruff check (4 ficheros) All checks passed; mypy --strict
hydrology+soilgrids_loader Success. Escaneo global y gate no ejecutados
por la verificacion acotada ordenada.

R-7: cumplido — cifras de HYDRO-003 salen de salidas ejecutadas: hashes
recomputados hoy coinciden, contenidos del JSON (RMSE/bias/MC/faltantes)
coinciden con lo reportado en doc; la atribucion honesta (proxy mensual
!= validacion diaria) se sostiene en ambos ficheros.

## Bloqueantes
(vacio) Ninguno. HYDRO-001 sigue blocked; este veredicto no la cierra.

## No bloqueante
- La calibracion no queda como script/test reproducible en el repo
  (metodo y resultados en datos.json); si HYDRO-003 se implementa como
  feature nueva, dejarla ejecutable reforzaria la evidencia.
- Verificacion acotada por instruccion (DATA-011 en paralelo): mu.cert
  0.90 y no mayor; el gate completo se exige en harness finish.
