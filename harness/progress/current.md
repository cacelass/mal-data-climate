# Tarea actual

**Feature:** GLOBAL-008
**Estado:** in_progress
**Iniciada:** 2026-10-23
**Responsable:** implementer

## Objetivo

Los rasters que se materializan son 25000x mas grandes que lo que el pipeline lee. La optimizacion real no es comprimir, es no guardar: derivados en Parquet+ZSTD, cache de teselas con LRU y tope configurable fuera del repo, y la serie diaria conservada como secuencia de estados empaquetada en bits (32x, sin perdida para Markov/HMM).

## Criterios de aceptación

- [ ] Los derivados se escriben en Parquet con ZSTD (no CSV) y las columnas anchas pasan a formato largo
- [ ] El CLI no materializa rasters salvo --materialize explicito, y el tamano en disco de un paquete completo queda instrumentado y comparado contra el AOI entero
- [ ] La cache vive en cache_dir externo, con LRU y tope configurable (--max-gb), y make data-purge la vacia sin tocar los derivados
- [ ] La serie diaria se conserva como estado seco/humedo empaquetado en bits (1 bit por celda-dia) y el roundtrip bit->float reproduce la secuencia original
- [ ] La perdida de informacion de cada recorte queda documentada (que se pierde, como se re-deriva por red y con que coste)

## Bitácora

_(pendiente)_

## Bloqueos

_(ninguno)_
