# Almacenamiento: qué se guarda, qué se recorta y qué cuesta re-derivarlo

La regla del proyecto es una: **no materializar un raster si el pipeline solo
lee una ventana**. Guardar cuesta disco, copias y tiempo; volver a pedir una
ventana a un COG cuesta una petición `Range` y unos segundos. Este documento
fija qué se conserva de cada recorte, qué se pierde y cómo se recupera.

## 1. Derivados: Parquet con ZSTD, no CSV

`mal_data_climate/data/parquet.py` es el único sitio que escribe derivados.
Escribe Parquet con `pyarrow`, compresión `zstd` (nivel 9) y de forma atómica
(`.part` + `os.replace`).

| Fichero | CSV | Parquet + ZSTD | Ahorro |
|---------|-----|----------------|--------|
| `data/processed/ghana_cells` (12.491 × 27) | 5.175.446 B | **1.736.417 B** | 3,0× |
| `data/interim/ghana_chirps_cell_climatology` (12.491 × 17) | 3.701.636 B | **1.282.236 B** | 2,9× |

El tipo se conserva: el test del EDA lee el Parquet y vuelve a comprobar
exactamente las mismas cifras que leía del CSV.

Las doce columnas anchas `month_01..month_12` se pasan a formato largo con
`to_long()`: una fila por celda-mes (`cell_id, month, value`, con `lat`/`lon`
como identidad). El pivote inverso reconstruye la tabla original sin perder
ni un valor (NaN incluidos). La migración desde un CSV es un comando:

```bash
python -m mal_data_climate.data.parquet data/processed/ghana_cells.csv \
    data/processed/ghana_cells.parquet \
    --long data/processed/ghana_cells_long.parquet
```

## 2. Paquetes de ventana frente al AOI entero

El CLI lee por ventana por defecto; materializar el raster completo exige
`--materialize` explícito (`make data-download` lo pasa porque su trabajo sí
es bajar los crudos). Cada entrada del manifiesto en modo ventana lleva
`package_bytes`, `aoi_bytes` y el modo `window`, y la salida por pantalla
compara ambos.

Medido sobre el AOI de Ghana con los crudos locales (misma rejilla 0,05° que
produce el modo ventana):

| Paquete derivado | Bytes del paquete | Bytes del AOI entero | Ahorro |
|------------------|------------------:|---------------------:|-------:|
| `ghana_dem_window.npz` (elevación media 140×100) | 88.626 B | 921.361.717 B | 10.396× |
| `ghana_gsw_window.npz` (ocurrencia máxima 140×100) | 9.027 B | 576.734.790 B | 63.890× |
| `ghana_chirps_window.npz` (528 meses × 140×100) | 23.226.287 B | 29.589.642 B | 1,27× |

CHIRPS casi no baja porque el paquete conserva todos los meses del AOI, no
solo la climatología. Si el consumidor solo necesita las 12 climatologías, el
derivado por celda (Parquet) es el que recorta de verdad: 1,7 MB para todas
las celdas × 12 meses.

## 3. La tabla de recortes

| Recorte | Qué se conserva | Qué se pierde | Cómo se re-deriva por red | Coste medido |
|---------|-----------------|---------------|---------------------------|--------------|
| `ghana_dem_window.npz` | Elevación media por celda 0,05° del AOI | El raster nativo de 30 m y el mosaico completo; los píxeles dentro de cada celda | `python -m mal_data_climate.data.download --dataset dem` (STAC + lectura de ventanas COG) | 88,6 KB de paquete frente a 921,4 MB del AOI crudo (10.396×) |
| `ghana_gsw_window.npz` | Ocurrencia máxima por celda del producto `occurrence` | Resolución de 30 m y los otros cinco productos (`change`, `extent`, `recurrence`, `seasonality`, `transitions`) | `python -m mal_data_climate.data.download --dataset gsw` (STAC + firma SAS + ventanas) | 9,0 KB de paquete frente a 576,7 MB del AOI crudo (63.890×) |
| `ghana_chirps_window.npz` | Todos los meses pedidos del AOI, en mm/mes | Cobertura global y meses no pedidos; la firma SAS no se guarda | `python -m mal_data_climate.data.download --dataset chirps --years 1981-2024` (un COG por mes, solo la ventana) | 23,2 MB de paquete frente a 29,6 MB del NetCDF del AOI (1,27×); el ahorro real es el Parquet por celda (1,7 MB) |
| Serie diaria en bits | Estado seco/húmedo por celda-día: `precip >= 15 mm/día` | La magnitud de la lluvia y la diferencia entre «seco» y «sin dato» (ambos son bit 0) | `python -m mal_data_climate.data.download --dataset chirps_daily --materialize --years 2023-2024`, o los ~16.000 COG diarios | 1.279.250 B de bits frente a 40.936.000 B en float32 (32,0×) y 40.959.017 B del NetCDF; a 44 años serían 25,6 MB frente a 821 MB |
| Caché de ventanas (LRU) | Nada permanente: es descartable | Todas las ventanas ya leídas | Volver a leer el COG: una petición `Range` por ventana | 88.332 B vaciados con `make data-purge`, 0 B después; los derivados de `data/processed` e `data/interim` no se tocan |
| `month_01..month_12` en formato largo | Todos los valores mensuales y la identidad de la celda | Nada: el pivote inverso reconstruye la tabla ancha | No hace falta red; es una vista del mismo Parquet | El Parquet largo se escribe junto al ancho (12 filas por celda) |

## 4. Caché: fuera del repositorio, con LRU y tope

`resolve_cache_dir()` mantiene la caché fuera del proyecto (argumento >
`MCLIMATE_CACHE` > `~/.cache/mal-data-climate`) y rechaza cualquier ruta
dentro del repositorio. Cada lectura de una entrada existente actualiza su
`mtime`, así que `evict(max_gb)` puede borrar por uso real (LRU), no por fecha
de escritura.

```bash
# Tope explícito para esta ejecución; por defecto MCLIMATE_CACHE_MAX_GB o 10 GB
python -m mal_data_climate.data.download --dataset dem --max-gb 2
make data-purge     # vacía SOLO la caché de ventanas
```

`make data-purge` no borra `data/processed` ni `data/interim`: los derivados
son el resultado del pipeline y la caché es solo el atajo de red.
