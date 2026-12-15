# reviewer · EMB-001

- **Fecha:** 2026-12-15
- **Veredicto:** aprobado
- **Certeza:** 0.85

## Criterios (rúbrica R-1..R-6)
R-1: cumplido — (1) fetch_real_window hace slice zarr emb[t,0:bands,r0:r1,c0:c1] sobre s3://olmoearth/olmoearth-v1-3-embeddings/embeddings.zarr (data.source.coop, skip_signature=True) y devuelve nbytes del slice; evidencia manual del implementer en doc 22: probe 3.196.928 B nodata 0,0 y ventana AOI completa 1.245.686.400 B en 36,6 s shape (3885,5010,64), 70 celdas valid_fraction 1,000 (aritmética exacta verificada; no re-ejecutada por instrucción acotada). (2) stats_pool aplica min/max/mean/std por celda (test con valores conocidos + celda todo-nodata NaN). (3) spatial_folds por bloques 2x2 enteros (test: ningún bloque partido, partición 100/100); demo offline reproducido por el reviewer: ΔAUC espacial=-0,028, aleatorio=+0,031, gap=+0,060. (4) decide_verdict_real: GO solo si Δespacial>=0,03 Y fuente real; salida reproducida NO-GO doble motivo (sintético + Δ<umbral). El Δ negativo CUMPLE el criterio 4: la regla es de descarte si no bate, y el código descarta.
R-2: cumplido — 21 tests en tests/test_olmoearth_real.py; fallarían si se revierte: pooling solo-media, split que parte bloques, umbral exacto 0,03/0,029, sintético con GO, contador de bytes del fetch. Ejecutado: OMP_NUM_THREADS=1 pytest tests/test_olmoearth_real.py -q -> 21 passed in 4.72s.
R-3: cumplido — código en mal_data_climate/ml/ (junto al spike), importa la maquinaria DATA-010 (dequantize/validate_tile/baseline/ridge) sin duplicar ni modificar el spike; dependencia solo vía extra opcional olmoearth.
R-4: cumplido — diff acotado a 5 ficheros: olmoearth_real.py, test, doc 22 (nuevos), pyproject.toml +9 líneas (solo extra olmoearth=[zarr>=3, obstore]), uv.lock solo zarr/obstore + transitivas (donfig, google-crc32c, msgspec, numcodecs). Sin tocar el spike.
R-5: cumplido — sin jerarquías especulativas; el seam FetchFn inyectable es el mínimo para tests sin red exigidos por el brief.
R-6: cumplido — grep acotado en los 4 ficheros: sin secretos ni rutas absolutas; acceso público anónimo sin API key.

## R-7 (extra)
Cifras del doc 22 reproducidas por demo offline: Δespacial -0,028, Δaleatorio +0,031, gap +0,060, BrierSkill 0,498->0,440. GSW: data/processed/gsw_pc_occurrence_window.npy existe (2.520.128 B) y su nombre no tiene referencias fuera del docstring del propio módulo; sin metadatos de alineación para esa ventana (existen loaders GSW a GeoTIFF en grid CHIRPS, no a celdas UTM30 10m): tarea sintética justificada y declarada.

## Bloqueantes
(vacío — veredicto APROBADO. El NO-GO del piloto es el resultado correcto del criterio 4, no un fallo de la feature: descarta adoptar embeddings con Δespacial -0,028 < 0,03 y demuestra que el split aleatorio (+0,031) habría aprobado por fuga espacial.)

## No bloqueante
- Split por bloques espaciales, no estratificado por bioma: el store sintético no tiene biomas; la contigüidad de bloque es la garantía anti-fuga. Al repetir con etiqueta real, estratificar por región/bioma.
- test_run_evaluation no fija el Δ=-0,028 literal (solo determinismo); el valor queda fijado por el demo/doc y la puerta por test_decide_verdict_real.
- La lectura real de 1,25 GB no se re-ejecutó (instrucción acotada): se acepta la evidencia del implementer, aritméticamente consistente (3885x5010x64=1.245.686.400) y con el slice acotado cubierto por tests inyectables.
- Revisión acotada sin gate ni suite completa (feature pending, otros agentes en paralelo): el líder ejecuta harness gate al cerrar.

μ.cert=0.85: todo lo ejecutable en acotado reproducido (21 passed, ruff All checks passed, mypy --strict Success, demo offline idéntico al doc); la única evidencia no re-ejecutada es la lectura real completa de 1,25 GB.
