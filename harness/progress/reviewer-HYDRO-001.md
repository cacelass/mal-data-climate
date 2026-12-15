# reviewer · HYDRO-001

- **Fecha:** 2026-12-15
- **Veredicto:** rechazado
- **Certeza:** 0.90

# reviewer · HYDRO-001 — RONDA 2

Veredicto: RECHAZADO para cerrar HYDRO-001 tal como esta escrita. El trabajo
real ejecutado es honesto y reutilizable, pero no satisface los criterios 2
y 4 literales; cerrarla marcaria como cumplido un RMSE<3d que es 65,7d
(rejilla primaria) / 23,5d (extendida) contra proxy mensual. Patron
VAL-001->VAL-003 y CLIMATE-014->018: la enmienda se aprueba, la original
queda blocked. Prescripcion accionable: el lider crea HYDRO-003 (calibracion
contra proxy mensual ejecutada + ET0 calculada etiquetada + MC + doc/datos,
con el criterio diario RMSE<3d pendiente de observacion diaria de campo,
que permanece en HYDRO-001 blocked); con esa enmienda, esta misma evidencia
sostiene un aprobado sin rehacer el trabajo.

Gate ejecutado por mi: harness gate -> success=false por errores pytest en
tests/test_build_features.py, test_habitat_enpeu.py, test_predict_model.py
(fuera de alcance HYDRO, arbol compartido con agentes en paralelo; no
atribuible a esta feature ni tocado). Verificacion acotada ordenada por el
lider: sin suite completa ni gate verde exigible en esta ronda; el gate
completo lo exige harness finish al cerrar la enmienda.

## Criterios (rubrica R-1..R-6, + R-7)
R-1: NO cumplido — criterio a criterio contra featureslist HYDRO-001:
(1) SoilGrids descargado/procesado/alineado: SI (63 celdas 0,05deg rejilla
CHIRPS, 62/63 con dato, celda (95,37) sin pixeles documentada; reproducido
por mi desde parquet: medias AOI clay 0,2238/silt 0,2372/sand 0,5389).
(2) ET integrado (MOD16/ERA5-Land/GLEAM) validado FLUXNET: NO — TerraClimate
404 literal, sin credenciales CDS (~/.cdsapirc inexistente, solo existencia
comprobada), GLEAM/SSEBop no descargados; usado ET0 FAO-56 CALCULADA desde
ERA5/Open-Meteo 2020 real (media 3,53 mm/d), etiquetada como calculada en
doc y datos.json; sin validacion FLUXNET. Parcial honesto, no literal.
(3) Balance calibrado con observaciones reales: PARCIAL — calibracion
1-parametro (rejilla infiltracion geomspace(0.05,3,25), borde x0,05) contra
proxy MENSUAL GSW MonthlyHistory 2020 real (celda estacional (93,35), rachas
[3,1,1,1] meses -> [91,30] d, n=2 eventos), geometria SUPUESTA sin DEM.
Reproducidas por mi las fracciones mensuales de la celda (coinciden con
datos.json) y suelo de la celda (clay 0,22952/silt 0,28967/sand 0,48081,
Ks 566,9 mm/d, CN 74). No es persistencia diaria observada.
(4) Persistencia RMSE<3d y bias<1d: NO — RMSE 65,74d bias -59d (primaria),
23,51d extendida (x0,012); el propio doc/datos.json declara que el criterio
diario no es demostrable con GSW mensual (Jul 100% y Sep 99,5% sin dato).
El doc NO vende el proxy como validacion diaria (encabezado y seccion
Datos reales lo dicen expresamente).
(5) Monte Carlo: SI como propagacion (200 muestras, semilla 7,
p10/p50/p90 = 0/1,5/10 d en datos.json; codigo testeado).
(6) Doc assumptions + procedencia: SI (07-hidrologia.md + 07-hidrologia-
datos.json con URLs, hashes, fallos literales REST 45-51s/null, FTP 404
ruta /GSW/v1_4/ vs real GSWE VER4-0, timeouts).

R-2: cumplido — OMP_NUM_THREADS=1 pytest tests/test_hydrology.py
tests/test_hydrology_real.py -q -> 37 passed in 5.97s (ejecutado por mi;
incluye integracion con parquet reales, sin skips). Revertir soilgrids_
loader/hidrology nuevas rompe imports y tests (URLs VRT/GSW, unidades,
agregacion a celdas, rachas mensuales, PM serie).

R-3: cumplido — codigo donde le toca: mal_data_climate/ml/hydrology.py
(+penman_monteith_series, gsw_monthly_tile_url, fracciones/racha GSW) y
mal_data_climate/ml/soilgrids_loader.py nuevo; tests propios; doc y
datos.json en docs/references/; datos en data/processed/ (fuera de git).

R-4: cumplido (acotado) — diff acotado a la feature: git status/diffstat =
hydrology.py y 07-hidrologia.md modificados + soilgrids_loader.py,
test_hydrology_real.py, 07-hidrologia-datos.json nuevos. El resto del
arbol sucio es trabajo paralelo (DATA-011/INT-005/etc.), no atribuible a
HYDRO-001 ni tocado por mi.

R-5: cumplido — funciones concretas (URL, conversion, agregacion,
fracciones), ninguna interfaz con una sola implementacion ni abstraccion
anticipada.

R-6: cumplido (acotado) — grep secretos/rutas absolutas en los 6 ficheros:
solo la palabra secretos en prosa y la mención de ~/.cdsapirc como
comprobacion de existencia; 0 credenciales, 0 rutas /home/. ruff check
(4 ficheros) -> All checks passed; mypy --strict hydrology.py +
soilgrids_loader.py -> Success. El escaneo global de secretos no se ejecuto
por la verificacion acotada ordenada.

R-7: cumplido — hashes recomputados por mi coinciden exactamente con
datos.json: soilgrids f29d3c4f... (19098 B), gsw derivados eaa5dc4b...,
openmeteo 866737fc..., y las 12 ventanas gsw_months/*.npy. Cifras de suelo
y fracciones GSW reproducidas desde los parquet (ver R-1). Las cifras de
calibracion del doc/datos.json son internamente consistentes (65,74/-59 en
borde; 23,51 extendida) y se presentan como incompatibilidad de escalas,
no como validacion.

## Bloqueantes
1. Criterio 4 de HYDRO-001 (RMSE<3d, bias<1d diario) NO cumplido ni
   demostrable con GSW mensual; criterio 2 (producto ET + FLUXNET) no
   cumplido literalmente (ET0 calculada). Cerrar HYDRO-001 afirmaria lo
   contrario: R-1 no se cumple.
2. HYDRO-003 no existe aun en featureslist.json (grep 0 hits): no hay
   contrato enmendado que aprobar en esta ronda.

Que haria aprobar: alta por el lider de HYDRO-003 con criterios re-escritos
(1 SoilGrids alineado, 2 ET0 FAO-56 calculada desde ERA5/Open-Meteo
etiquetada NO-producto y sin claim FLUXNET, 3 calibracion contra proxy
mensual GSW ejecutada con RMSE reportado tal cual, 4 Monte Carlo, 5
doc+datos.json con hashes/fallos), dejando el criterio diario pendiente de
observacion diaria de campo en HYDRO-001 (sigue blocked). Entonces mi
veredicto sobre HYDRO-003 puede ser aprobado reutilizando esta evidencia.

## No bloqueante
- La rejilla de calibracion no queda como script/test reproducible en el
  repo (metodo, eventos y resultados en datos.json si); conviene que la
  enmienda HYDRO-003 lo deje ejecutable si el lider la implementa como
  feature nueva en vez de solo de backlog.
- Verificacion acotada por instruccion (paralelo DATA-011/otros; sin suite
  completa y con gate global en rojo por ficheros ajenos): por eso
  mu.cert=0.90 y no mayor.
