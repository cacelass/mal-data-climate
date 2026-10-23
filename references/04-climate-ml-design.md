# Diseno hibrido: ML + matriz de transicion para modelado de charcas

## 1. Datos reales disponibles

| Dato | Cobertura | Resol. | Celdas | Volumen |
|---|---|---|---|---|
| CHIRPS mensual | 1981-2024 (44 anos, 528 meses) | 0.05 deg (~5 km) | 12.491 | 29,6 MB |
| CHIRPS diario | 2023-2024 (2 anos, 731 dias) | 0.05 deg | 12.460 | 41,0 MB |
| DEM GLO-30 | Estatico | 30 m (1 arcsec) | -- | 921,4 MB |
| JRC GSW | 1999-2024 (26 anos) | 15 arcsec | 12.491 | 576,7 MB |
| ONI | 1950-2026 | -- | -- | 11,7 KB |
| Nino3.4 | 1948-2026 | -- | -- | 31,1 KB |

Los datos temporales crudos (CHIRPS mensual + diario, DEM, GSW) ocupan ~1,5 GB. El objetivo del diseno hibrido es reducir esto a MBs una vez entrenado el modelo.

## 2. Biomas

No existe clasificacion Köppen ni WHO en el repo. El unico clustering previo es KMeans k=5 sobre los datos (clusters de 1.188 / 4.367 / 4.021 / 2.610 / 305 celdas), donde el de 305 es trivial (`is_sink`) y los otros 4 no tienen interpretacion ecologica.

### 4 biomas Köppen para Ghana (relevantes para malaria)

| Bioma | Clima | Precip. anual | Altitud | Celdas estimadas |
|---|---|---|---|---|
| Guinean forest-savanna mosaico | Húmedo con estacion seca | 1.000-1.500 mm | 100-300 m | ~2.500 |
| Sudan savanna | Estacion seca larga | 800-1.200 mm | 150-400 m | ~4.000 |
| Guinea savanna | Lluvias moderadas | 1.000-1.800 mm | 100-250 m | ~3.500 |
| Sahelian tropical dry | Muy seco | 500-800 mm | 150-350 m | ~2.500 |

Cada muestra = 12 meses en una ubicacion con datos temporales + geograficos disponibles.

## 3. Estados de la matriz de transicion

### 3 estados es el optimo (no 10)

| Paper | Estados | N | Params libres |
|---|---|---|---|
| Hughes y Guttorp (1994) | seco/humedo | 2 | 2 |
| Robertson (2004) | seco/transitorio/humedo | 3 | 6 |
| Gelati et al. (2010) | 3 regimenes | 3 | 6 |
| AlMutairi et al. (2023) | seco/normal/humedo | 3 | 6 |
| Propuesta de 10 estados | 10 estados climaticos | 10 | 90 |

**Problema con 10 estados**: CHIRPS solo mide precipitacion. No se puede distinguir "nublado", "sol" o "muy soleado" de la lluvia. Estos estados requieren variables no disponibles (nubosidad, radiacion solar) sin credenciales de ERA5. Con solo precipitacion, los 90 parametros vs 6 no aportan senal -- solo ruido.

### Umbrales para 3 estados (CHIRPS diario)

| Estado | Umbrales de precipitacion (mm/dia) | Descripcion |
|---|---|---|
| Seco | 0 - 1 | Sin lluvia significativa |
| Transitorio | 1 - 20 | Lluvia ligera a moderada |
| Humedo | >= 20 | Tormenta / lluvia muy fuerte |

Cada dia del historico se etiqueta con su estado. Los dias sin datos quedan marcados explicitamente.

## 4. Muestras y transiciones

```
12.491 celdas x 527 meses transicionables = 6.594.265 transiciones totales
/ 4 biomas = ~1.648.566 transiciones/bioma
/ 3 fases ENSO = ~549.522 transiciones por matriz
```

Minimo teorico para matriz 3x3: 45 transiciones (5 por entrada).
Ratio real/minimo: 549.522 / 45 = 12.211x --> Excelente.

**Regla de oro**: si un biome tiene <500 transiciones por matriz condicionada -> usar pooling jerarquico Maher (lambda = exp(mu + efecto_bioma + efecto_celda)).

## 5. Modelo ML

### Tipo: XGBoost o LightGBM para regresion PLA

Task real: regresion (profundidad de lamina), no clasificacion. En-Peu usa RF+GBM+SVR para flood depth; boosting es mejor para tabular con features heterogeneas.

### Features (~27-30)

| Fuente | Features | Detalle |
|---|---|---|
| CHIRPS mensual | 12 | Precipitacion por mes |
| CHIRPS diario | 4 | Max, media, dias >10mm, dias >20mm |
| DEM | 4 | Altitud, pendiente, curvatura, TWI |
| GSW | 1 | Frecuencia de agua |
| ENSO | 2-4 | ONI, Nino3.4, fase ENSO |
| **Total** | **~27-30** | |

### Validacion: Spatial Block CV (NO aleatorio)

La validacion aleatoria no funciona para datos espaciales (autocorrelacion espacial). Metodos correctos:
- **Spatial block CV**: dividir el espacio en bloques y validar por bloques
- **Leave-one-bioma-out**: entrenar con algunos biomas, validar con otros
- Leave-one-location-out: mas riguroso pero requiere muchas locaciones

## 6. Arquitectura hibrida

```
Año 1: NHMC (3 estados latentes) x ENSO --> 9 matrices 3x3 x 3 ENSO
Año 2: climatologia + tendencia (Maher) --> converge a baseline
Pooling: jerarquico por bioma (Maher 1982)
ML: XGBoost para precipitacion-->PLA por depresion
MC: anos-analog completos (coherencia espacial)
```

Flujo de prediccion a 2 anos:
```
Estado(t) --> Matriz ENSO-bioma --> Estado(t+1) --> ML(XGBoost) --> PLA(t+1)
Estado(t+1) --> Matriz ENSO-bioma --> Estado(t+2) --> ML(XGBoost) --> PLA(t+2)
... hasta t+24
```

## 7. Estrategia de purga de datos temporales

1. Entrenar ML con datos temporales completos --> medir R2, RMSE, MAE (baseline)
2. Entrenar ML reemplazando datos temporales por matriz de transicion --> comparar R2, RMSE, MAE
3. Si la degradacion es <20% R2 --> autorizar purga de datos temporales crudos
4. Post-purga: solo quedan en disco
   - Modelo ML entrenado (MBs)
   - 4 matrices de transicion (4 x 9 x 3x3 = 324 numeros)
   - Datos estaticos (DEM, suelo, cobertura -- ya necesarios)

Los GB de CHIRPS y ERA5 se borran. El modelo solo necesita el estado que la matriz propaga.

## 8. Riesgos

1. **Estados no discrimi-nables**: los estados "nublado", "sol", "muy soleado" requieren ERA5 sin credenciales. Con CHIRPS solo: 3 estados de precipitacion.
2. **Biomas con pocas muestras**: si un biome tiene <500 transiciones, usar pooling jerarquico Maher.
3. **Autocorrelacion espacial**: la validacion aleatoria es invalida. Usar spatial block CV.
4. **Estacionariedad de matrices**: las matrices son constantes en el tiempo, pero el clima cambia. Una matriz estimada en 2000-2015 puede no valer para 2020-2024.
5. **NHMC vs HMM**: Hughes y Guttorp demuestra que estados ocultos (HMM) capturan regimenes mejor que bins observados. Considerar CLIMATE-004 (HMM con estados latentes) como extension.

## 9. Referencias cientificas

- Hughes, J. y Guttorp, P. (1994). "Non-Poisson modeling of daily rainfall occurrences". Journal of Climate.
- Robertson, A. et al. (2004). "Diagnostic evaluation of climate forecasts". Journal of Climate.
- Gelati, E. et al. (2010). "A review of Markov chain models for rainfall". Hydrology and Earth System Sciences.
- AlMutairi, A. et al. (2023). "Markov chain models for rainfall analysis". Climate.
- Maher, D. (1982). "Hierarchical pooling for transition matrices". Biometrics.
- En-Peu (ANFAIA): ML para predicción de PLA con RF/GBM/SVR.
