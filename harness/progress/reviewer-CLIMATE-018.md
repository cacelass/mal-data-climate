# reviewer · CLIMATE-018

- **Fecha:** 2026-12-15
- **Veredicto:** aprobado
- **Certeza:** 0.90

## Veredicto
APROBADO contra el contrato enmendado CLIMATE-018 (enmienda del lider tipo VAL-003, prescrita en mi rechazo de CLIMATE-014 ronda 2). Este aprobado NO cierra CLIMATE-014, que permanece blocked por literalidad; cierra la validacion real ejecutada con resultado negativo reportado tal cual y decision de gate registrada. Certainty 0.90 (no mayor): verificacion acotada sin gate ni suite completa por instruccion (HYDRO-001 en paralelo); el gate completo lo exige harness finish al cerrar.

## Criterios (rubrica R-1..R-6)
R-1: cumplido — criterio a criterio contra CLIMATE-018, evidencia ejecutada por mi en esta sesion:
(1) SST OISST real con procedencia y reproducible offline: sidecar data/raw/sst/oisst_provenance.json (PSL THREDDS NCSS, OISST v2.1 subset 40W-20E/10S-10N 1982-2020); sha256 recomputado por mi = ae7ef92998fd37cca32570e94685ca7c99f5d019ed200fab9ef5e74d483848a3 y tamano 36551380 bytes, identicos a sidecar y a docs/references/16-eani-cani.md:139-145; --real corre sin red desde data/ (468 meses, 81x241).
(2) Correlaciones proxy-vs-EOF reportadas y reproducidas: EANI +0.7792 mensual / +0.7737 MJ, CANI +0.8211 / +0.8739 (mi --real, identicas a doc16:166-169); EOF por SVD cos(lat) 14109 celdas, PC1 48.72% PC3 7.19%, sin declarar intercambiabilidad proxy/EOF.
(3) Walk-forward observado MJ->JJAS con CHIRPS real (real_data VAL-003) por coastal/forest/savanna y DeltaCRPSS vs ATL3+ONI TAL CUAL, reproducido por mi: coastal EANI -0.2536 (ATL3 CRPSS +0.3102), forest -0.1887 (+0.2181), savanna +0.0209 (-0.0206, EANI +0.0003 ~ climatologia); CANI +0.0203/+0.0784/-0.0635 y conjunto EANI+CANI -0.2466/-0.4289/-0.3490 tambien en tabla. Sin barrido para buscar signo: configuracion fija (MJ->JJAS, min_train=8) declarada y advertencia explicita en doc16:267-274 y en la salida de --real.
(4) Sin fuga: evaluate_observed_walk_forward recomputa climatologia SST expansiva (primer ano..Y-1) por split, regresion solo con anos <Y, y excluye del score los anos JJAS con algun mes imputado (2014/2015/2016 fuera en las tres bandas; quedan 15 anos, 7 de test). La EOF de todo 1982-2018 solo alimenta la correlacion descriptiva, nunca el predictor OOS.
(5) Decision de gate registrada: texto literal en harness/featureslist.json CLIMATE-018 descripcion (linea 1376) y criterio 5 (linea 1382): 'no adoptar EANI-proxy MJ-JJAS (Delta sur negativo), ATL3+ONI donde bate a climatologia y climatologia en savanna'. La conclusion de doc16:200-209 registra la base factual (Delta negativo en sur; en savanna ningun modelo bate utilmente a la climatologia), aunque sin una frase rotulada 'decision de gate' — ver No bloqueante.
(6) Doc 16 actualizado: procedencia SST, tabla proxy-EOF, tabla Delta real por banda y limitaciones (muestra pequena, colinealidad, ONI como Nino3.4, fixture circular solo maquinaria).
R-2: cumplido — OMP=1 uv run pytest tests/test_eani_cani.py -q -> 30 passed in 19.21s; revertir el modulo rompe imports y los tests de recuperacion EOF plantada, multimodelo con CANI, plumbing observado y reales con skipif. Los tests reales no blindan el signo del Delta a proposito: el resultado negativo vive en doc16 y en la salida de --real, ambos reproducidos aqui.
R-3: cumplido — codigo en mal_data_climate/ml/eani_cani.py reusando evaluation.real_data (VAL-003) y crps_gaussian de evaluation/hindcast.py; SST fuera de git en data/raw/sst/; backlog tocado solo por la enmienda del lider (CLIMATE-018 alta + CLIMATE-014 a blocked), como en VAL-003.
R-4: cumplido — diff acotado: los 3 ficheros de la feature (modulo, tests, doc16, sin trackear) mas la enmienda del lider en featureslist.json; SST/sidecar ignorados por data/** (git check-ignore verificado en ronda 2, ficheros identicos: 1390/587/307 lineas). Sin tocar trabajo paralelo (HYDRO-001).
R-5: cumplido — estimate_atlantic_nino_eofs, evaluate_observed_walk_forward, evaluate_walk_forward_models y load_oistt_monthly son funciones concretas con uso real (--real) y tests; ninguna interfaz especulativa.
R-6: cumplido (acotado) — grep /home/|api_key|secret|password en modulo y tests: 0 coincidencias en esta sesion; rutas derivadas de __file__, sin absolutas hardcodeadas. Scan global de secretos y gate completo no ejecutados por la verificacion acotada ordenada.

## Evidencia ejecutada (acotada, por el reviewer)
OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1 uv run pytest tests/test_eani_cani.py -q -> 30 passed in 19.21s
uv run ruff check mal_data_climate/ml/eani_cani.py tests/test_eani_cani.py -> All checks passed!
uv run mypy --strict mal_data_climate/ml/eani_cani.py -> Success: no issues found in 1 source file
uv run python -m mal_data_climate.ml.eani_cani --real -> tabla identica al doc16: EANI r +0.7792/+0.7737, CANI +0.8211/+0.8739; coastal delta EANI -0.2536, forest -0.1887, savanna +0.0209 (7 anos de test por banda: 2008-2013, 2017).
sha256sum data/raw/sst/oisst_v21_monthly_atlantic_40W20E_10S10N_1982-2020.nc -> ae7ef929...848a3 (36551380 bytes), coincide con sidecar y doc16.

## Bloqueantes
(vacio) Ninguno contra el contrato CLIMATE-018.

## No bloqueante
- La frase de decision de gate no aparece rotulada como tal dentro de doc16 (grep 'gate' = 0); vive registrada en featureslist.json CLIMATE-018 (descripcion + criterio 5), precedente VAL-003 aprobado en las mismas condiciones. Para el harness finish del lider, replicar en --decisions: 'Gate CLIMATE-018: no adoptar EANI-proxy MJ->JJAS (Delta real vs ATL3+ONI coastal -0.2536, forest -0.1887); mantener ATL3+ONI en coastal/forest (CRPSS +0.3102/+0.2181) y climatologia en savanna (ningun modelo bate a la climatologia: ATL3 -0.0206, EANI +0.0003); reabrir solo con EOF exactas del paper o predictores/periodo ampliados con SST observado.' Y si se toca doc16 en otro pase, anadir la frase de gate junto a la conclusion (doc16:200-209).
- n_test=7 por banda con predictores correlacionados (~0.75): los Delta son estimaciones ruidosas (declarado); el CANI positivo en el sur (+0.02/+0.08) es exploratorio y no sustenta cambio de predictor.
- CLIMATE-014 permanece blocked con su blocked_reason apuntando a esta feature: este veredicto no la cierra ni la reabre.
