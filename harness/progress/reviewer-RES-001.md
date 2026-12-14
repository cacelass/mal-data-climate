# reviewer · RES-001

- **Fecha:** 2026-12-14
- **Veredicto:** aprobado
- **Certeza:** 0.85

## Criterios (rúbrica R-1..R-6)
R-1: cumplido — pytest acotado 40 passed en 8.41s. Script independiente: cubeta parabolica profile=-1.989e-03 plan=-3.333e-02 (ambos <0), cresta profile=+1.989e-03 (>0), valle plan=-1.049e-02, plano curv=0. Nodata: slope/curvatura/TWI/flujo NaN en el hueco y slope NaN en vecino [9,10], nivel NONE. Guarda: cellsize 90.0->HABITAT_POTENTIAL(4), 90.001/240/300->ACCUMULATION(3). Degradacion x8: shape 8x8@240m, conteos {0:17, 3:47}, HABITAT_POTENTIAL=0, slope/TWI finitos; nativo 30m HABITAT_POTENTIAL=334. Demo completa con todas las lineas [SYNTHETIC]. Criterios 1-5 del backlog cubiertos por derive_terrain/classify_dem y docs/references/08 (CHIRPS ~5km vs DEM 30m; (5000/30)^2~28000 verificado).
R-2: cumplido — tests/test_terrain_derived.py fija valores exactos (slope 0.5/0.2, acumulacion 1..9), signos, niveles hechos a mano, guarda a 300m y degradacion x8; revertir signo/guarda/agregacion rompe TestCurvatures, TestClassifierRules y TestSyntheticDemAndDegradation.
R-3: cumplido — git status acotado a los 4 ficheros: solo M en mal_data_climate/features/__init__.py (+53) y 3 nuevos (terrain_derived.py, test, doc 08). Codigo en features/ con exports en __init__; un solo modulo dueno de derivadas+clasificador.
R-4: cumplido — sin cambios fuera del alcance en las rutas revisadas; resto de features ignorado por instruccion.
R-5: cumplido — sin interfaces/ABC anticipadas; una implementacion real. DepressionThresholds es configuracion, no abstraccion. Alias connectivity_fraction es menor (no bloqueante).
R-6: cumplido — grep acotado en los 4 ficheros (secret/password/api_key/rutas absolutas /home): sin coincidencias.

## Bloqueantes
(ninguno)

## No bloqueante
- RuntimeWarning al ejecutar python -m mal_data_climate.features.terrain_derived --demo por el import eager en features/__init__.py (doble carga del modulo); la salida demo es correcta y etiquetada [SYNTHETIC].
- En x8 los conteos exclusivos son {NONE:17, ACCUMULATION:47}: POTENTIAL=0 como nivel exclusivo, pero la regla anidada garantiza los niveles inferiores; HABITAT_POTENTIAL=0 y derivadas finitas.
- La guarda de 90m es el default de DepressionThresholds.habitat_max_cellsize_m (configurable); con defaults el borde exacto esta verificado.
- Revision acotada por instruccion expresa: no se ejecuto harness gate ni suite completa ni el agente secrets; queda para el cierre del lider. Por eso mu.cert=0.85 y no pleno.
