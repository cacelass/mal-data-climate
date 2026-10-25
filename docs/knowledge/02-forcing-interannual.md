# Forcing interanual con dimension de miembro

## Esquema de columnas con tipos y unidades

| Columna | Tipo | Unidad | Descripcion |
|---------|------|--------|-------------|
| member_id | int64 | adimensional | Id del ano-analog elegido (identificador del miembro del ensemble). |
| enso_phase | string/object | adimensional | Fase ENSO asociada al miembro (el_nino, la_nina o neutro). |
| cell_id | int64 | adimensional | Identificador de celda en el grid. |
| lat | float64 | grados | Latitud de la celda. |
| lon | float64 | grados | Longitud de la celda. |
| month | int8/int64 | mes (1-12) | Mes del ano. |
| precip_mm | float64 | mm | Precipitacion para (member_id, cell_id, month). |

El producto se entrega en formato largo: una fila por (member_id, enso_phase, cell_id, lat, lon, month). El esquema es estable y se preserva en el roundtrip Parquet+ZSTD.

## Por que se conserva la dimension miembro en vez de cuantiles

Aplastar un ensemble a cuantiles por celda destruye la coherencia espacial que CLIMATE-001 necesita. Al muestrear celdas de forma independiente se pierde la estructura de bloques que mueve ENSO y la varianza regional se subestima.

En el analisis reportado: con anos completos se obtiene P10-P90 regional ~274 mm/ano, mientras que con celdas independientes se obtiene ~3,7 mm/ano. Conservar la dimension miembro (id del ano-analog) mantiene todos los pixeles del mismo ano juntos, preservando la correlacion espacial y la varianza regional correcta.

## Como reconstruye un campo un consumidor (ejemplo de 3 lineas de codigo)

```python
from mal_data_climate.data.forcing import read_forcing_parquet, reconstruct_member
product = read_forcing_parquet("forcing_interannual.parquet")
campo = reconstruct_member(product, member_id=1983)  # array 2D espacialmente coherente
```

El consumidor elige un `member_id` y obtiene todas las celdas de ese miembro juntas, sin necesidad de reconstruirlo celda a celda sorteando.
