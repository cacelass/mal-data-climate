# explorer · KNOW-001

- **Fecha:** 2026-12-15
- **Veredicto:** ok

## Respuesta
El backlog cerrado ya implemento, con fixtures sinteticas etiquetadas, casi toda la literatura 2021-2023: matriz MarkovxENSO+pooling por bioma, teleconexiones, SEAS5 hibrido, filtro de particulas, GEV, hindcast walk-forward (VAL-002), balance hidrico (HYDRO-002), escenarios ENSO-24m (ENS-001), derivadas DEM honestas (RES-001), En-Peu-charcas (HAB-002), frontera BM+streaming (BM-001/002) y spike OLMoEarth (DATA-010). Lo nuevo pendiente no es mas teoria: es materializar datos reales (hoy data/raw solo declara 5 datasets en manifest pero en disco solo hay manifest.json y chirps/ vacio), loaders SoilGrids/ERA5/SMAP, GSW temporal, alineacion en vivo con mal-core, y refrescar los 9 topics de dominio del corpus, que tienen 0 fuentes fijas.

## 1. Literatura 2021-2023 YA implementada (no repetir como nuevo)
- SEAS5 hibrido anio1+Markov anio2 (Copernicus 2021): CLIMATE-007, mal_data_climate/ml/hybrid_seas5.py; demo con normales simuladas, sin descarga CDS real.
- Decaimiento de skill NHMC AlMutairi 2023 (anio1 jugoso/anio2 climatologia): diseno ENS-001 + gate S de references/05, docs/references/09-enso-24m.md:55.
- DEM dosel Hawker 2022 + GLO-30 Okolie 2024: estrategia documentada en references/01 y RES-001 (guarda cellsize<=90m); fallback NASADEM NO implementado en codigo.
- Hughes 1994 / Robertson 2004 (NHMM logit, ATL3/IOD): CLIMATE-004 HMM, CLIMATE-006 teleconexiones, CLIMATE-002 pooling jerarquico, CLIMATE-013 XGBoost+matriz 3x3.
- Funk 2014 CHIRPS v2.0 + INT-002 lectura COG por ventana; JRC GSW loaders (6 productos en codigo, solo occurrence en manifest).
- FAO-56 Allen 1998: HYDRO-002 PM simplificado/Hargreaves/Green-Ampt/SCS-CN, docs/references/07-hidrologia.md:54.
- En-Peu 2025: HAB-002 adaptado a charcas, veredicto fixture ML no bate regla fisica.

## 2. Corpus desfasado / sin fuentes (sources.json updated 2026-12-14, 53 topics, 19 fuentes)
- 38/53 topics sin fuente fija; los 9 de dominio KNOW-001 (enso-predictibilidad, cadenas-markov-lluvia, chirps-era5, depresiones-habitat, malaria-habitat-anopheles, pooling-jerarquico, crps-skill, hindcast-walk-forward, filtro-particulas) tienen sources=[] y 0 candidatos (history KNOW-001). Refresh prioritario por tema, no por anio: chirps-era5 (CHIRPS/ERA5-Land/ET GLEAM-MOD16 actuales), depresiones-habitat+malaria-habitat (GSW temporal, Sentinel-1 bajo dosel, pool_hydrology del padre), enso-predictibilidad (ciclo SEAS5 vigente, barrera primaveral), modelos-fundacionales (2 fuentes estado=superada/no_encontrado) y EO foundation models (criterios OLMoEarth).
- Fuentes fijas <=2021 (2007 spectral, 2009 Halko, 2014 PCA/Adam, 2015 ResNet, 2016 XGBoost, 2017 Attention/CatBoost) estan verificadas vigente 2026-12-14 y son canonicas: shadow, no merecen refresh prioritario.
- references/ de dominio mas viejas: 1994 Hughes, 1998 FAO56, 2004 Robertson, 2010 Gelati, 2012 Kelly, 2014 CHIRPS, 2017 MERIT, 2021 SEAS5 (docs/knowledge/references/): base valida, pero son las que necesitan nota de vigencia (version producto actual) en vez de sustitucion.

## 3. Huecos tecnicos concretos
- Datos en disco ausentes: data/raw/manifest.json declara chirps+chirps_daily+dem+gsw+enso (~1.57GB) pero data/raw/ solo tiene manifest.json y chirps/ vacio; data/processed/ solo synthetic.parquet. Es la causa literal de VAL-001/HYDRO-001 blocked; CAT-001 cataloga GSW/DEM implementado, no materializado.
- ERA5/CDS: mal_data_climate/data/download/era5.py:44 falla sin ~/.cdsapirc y cdsapi no esta en pyproject (verificado find_spec=None); pide en reanalysis-era5-single-levels solo 00:00 + total_precipitation/temperature_2m, insuficiente para FAO-56 PM (falta Rs/RH/viento). config/datasets.yaml: ERA5 parcial/pendiente, 0 consumidores.
- SoilGrids: sin loader (grep solo docs/tests); SMAP solo como gap en integration/contract_map.py:284 (confundido con salinidad oceanica segun references/00); NASADEM/MERIT solo en contract_map del loader mal-commonlib, no aqui.
- GSW real: loader jrc_gsw.py soporta occurrence/change/extent/recurrence/seasonality/transitions pero manifest solo materializo occurrence; sin seasonality/transitions no hay episodios de persistencia observados para HYDRO-001 (docs/references/07:185).
- OLMoEarth: lectura real imposible sin zarr/obstore (find_spec=None, pyproject geo solo xarray/netcdf4) ni URL Source Cooperative; veredicto NO-GO en codigo, olmoearth_spike.py:149.
- BM C++: en este repo no hay *.cpp ni external/bm (docs/references/10:50), make bm-build no-op, smoke skipped. En el padre SI hay C++ real pero es otro simulador: mal-core/src/mal_core/abm/{CMakeLists.txt,src/main.cpp+24 cpp,include/mal_abm_fast/pool_hydrology.hpp} = ABM de transmision mal_abm_fast, SIN binario compilado (no bin/ ni build/). BM-004 solo verifico su contrato por analisis estatico, sin ejecutar. Ojo duplicacion: pool_hydrology.hpp del padre ya modela balance por parche W[t+1]=max(0,W+rain-evap) frente a HYDRO-002 Python.
- Integracion: INT-003 fijo forcing_interannual.parquet v1.0 unilateral; en el padre no existe mal_core/schemas ni *forcing* (find vacio) -> alineacion en vivo pendiente.
- Etiqueta bioma: docs/knowledge/bm-formalization.md declara que no hay funcion de etiquetado Koppen; los modelos reciben array biomas del llamador (climate_model.py:183).

## 4. Propuesta de features nuevas (ordenadas, sin solapar cerradas)
1. DATA-011 Materializar datos reales del manifest en disco: criterios: 5 ficheros existen y sha256==manifest, validador CAT-001 en verde, du<=10GB, data/ fuera de git intacto. Deps: GLOBAL-013. Desbloquea VAL-001/HYDRO-001.
2. DATA-012 Loader SoilGrids250m por ventana: criterios: descarga STAC/HTTP sin credenciales, alineado a rejilla CHIRPS, entrada en datasets.yaml hash real, test sin red. Deps: DATA-011.
3. DATA-013 ERA5-Land/ET real (CDS si hay credenciales; si no GLEAM/MOD16 o ERA5 via Planetary Computer): criterios: variables PM completas (T,Rs,RH,viento) o et_mm producto, FAO-56 extremo a extremo en HYDRO-002, manifest+catalogo actualizados. Deps: DATA-011. Riesgo credencial humana.
4. DATA-014 GSW temporal -> episodios: criterios: seasonality+transitions materializados, dataset episodios persistencia >=7-14d con provenance, equivalencia de eventos documentada. Deps: DATA-011. Alimenta HYDRO-001.
5. INT-004 Alineacion en vivo forcing v1.0 con mal-core: criterios: diff de schema=0 contra mal-core, roundtrip parquet leido por codigo del padre, contract_version/generador registrados. Deps: INT-003.
6. DATA-015 OLMoEarth lectura real: criterios: dep opcional zarr/obstore instalada, tile real UTM30N/31N Kumasi 2024 leido (bytes/latencia medidas), veredicto GO/NO-GO con source=real contra etiqueta GSW, licencia Ai2 registrada. Deps: DATA-011, DATA-014.
7. CLIMATE-014 Matriz ENSO estacional + teleconexiones en ENS-001: criterios: transicion por mes calendario con barrera primaveral, ATL3/IOD como covariables (no solo fase ONI), skill por horizonte en fixture, >12m sigue siendo escenario condicional. Deps: ENS-001, CLIMATE-006.
8. KNOW-002 Refresh corpus de dominio: criterios: >=1 fuente vigente o busqueda 0-candidatos documentada en los 9 topics de dominio + fundacionales, dry-run revisado antes de descargar, sources.md sincronizado. Deps: ninguna (paralela a DATA-011).

## Donde esta
- references/00-objetivo.md:148 (gate S, SoilGrids/SMAP pendientes), references/01-estado-del-arte.md (tabla papers 1994-2025), references/02-eda.md (rachas no discriminan sinks; falta ETo/SoilGrids/diaria larga)
- docs/references/07-hidrologia.md:23,185 / 08-resolucion-espacial.md:56 / 09-enso-24m.md:92 / 10-bm-frontera.md:44,50 / 11-piloto.md:105 (GO solo simulado) / 12-enpeu-charcas.md:166 / 14-olmoearth-spike.md:50
- docs/knowledge/sources.json (53 topics, 38 vacios), docs/knowledge/references/1994..2025, docs/knowledge/bm-formalization.md (sin etiquetado Koppen)
- harness/progress/history.md:794-930 (HYDRO-002, VAL-002, DATA-010, KNOW-001 cierres con fixture sinteticas)
- harness/featureslist.json: bloqueadas HYDRO-001, VAL-001, STAKE-001 con blocked_reason literal
- config/datasets.yaml (ERA5 parcial, SoilGrids pendiente), data/raw/manifest.json vs ls data/raw/
- Padre: /home/cancelas/Proyectos/MalariaSentinel/mal-core/src/mal_core/abm/{CMakeLists.txt,src/,include/mal_abm_fast/pool_hydrology.hpp} sin bin/ ni build/

## Riesgos y sorpresas
- BM (Markov de conteos, stub) != ABM mal_abm_fast (transmision C++): no proponer cablear uno al otro sin decision previa; el smoke BM-001 lleva skipped y puede fingir cobertura si se lee el verde sin el skip.
- HYDRO-002 Python y pool_hydrology.hpp C++ del padre modelan lo mismo con formulaciones distintas: calibrar HYDRO-001 sin alinear criterio con el padre puede duplicar y divergir.
- models/baseline_metrics_real.json y VAL-002 son sinteticos pese al nombre real; data/processed/ghana_cells.synthetic.parquet idem. Todo verde de tests hoy es sobre fixtures etiquetadas.
- anadir cdsapi/zarr/obstore toca pyproject (PACK-001/BM-003 lo evitaban): cada feature DATA-013/015 debe declarar dep opcional explicitly.

## Sin verificar
- No ejecute ./init.sh ni tests (solo lectura, por encargo); los verdes citados son de harness/progress/history.md.
- No comprobe si CHIRPS v3, GSW v1.4+, SEAS5 ciclo nuevo o ERA5-Land via Planetary Computer existen hoy: la recomendacion de refresh es por antiguedad de fuente, no por verificacion web (sin red en esta exploracion).
- No verifique si el binario mal_abm_fast esta compilado en otro worktree del padre fuera de mal-core/src/mal_core/abm/ (sin bin/ ni build/ en esa ruta).
- No revise si CLIMATE-006 teleconexiones alimenta ya a ENS-001 en codigo o solo a climate_model: CLIMATE-014 se propone como integracion, pendiente de confirmacion por el implementer.
