# 12 — Adaptación del método En-Peu a charcas (HAB-002)

**Fuente atribuida:** ANFAIA/En-Peu — *En-Peu: Prediction de Profundidad de
Lámina de Agua en Inundaciones Urbanas*,
<https://github.com/ANFAIA/En-Peu>.

**Decisión de licencia:** el repo ANFAIA/En-Peu no declara LICENSE.
Por tanto **se reutiliza el método y el diseño experimental, no el código
ni los datos**: no se ha copiado código de ANFAIA ni se ha usado ningún
dato En-Peu. `mal_data_climate/habitat/enpeu.py` está escrito desde cero
reutilizando solo la idea metodológica (regresión tabular RF/GBM,
importancia por permutación y PDP). Si la licencia de ANFAIA se aclara en
el futuro, esta decisión debe revisarse.

**Contexto honesto:** en este entorno no hay un DEM real de depresiones
ni observaciones En-Peu. El builder acepta registros de depresiones
(lat/lon, área, profundidad geométrica y, opcionales, pendiente y
distancia a la red) aportados por el llamante —p. ej. la salida de un
detector de depresiones a 30 m tipo GLOBAL-006— y construye el dataset
con targets. En el demo/test, los targets de profundidad/duración se
generan con una regla física documentada + ruido con semilla y quedan
**etiquetados como fixture sintética**
(`provenance="synthetic_physical_rule_fixture_NOT_real_data"`). Ningún
resultado de abajo es evidencia sobre charcas reales.

## 1. Inventario de variables tipo En-Peu

Categorías: **reutilizable** = el mismo concepto sirve para charcas (con
fuentes propias); **sustituible** = la forma urbana se sustituye por un
análogo rural; **inaplicable** = sin análogo rural, se descarta.

| Variable | Clase | Justificación para charcas en depresiones |
|---|---|---|
| Profundidad geométrica de la depresión | reutilizable | Es la geometría que limita la lámina: en En-Peu la profundidad es el *target* urbano; aquí es *feature* (`geom_depth_m`) y el target es la profundidad de agua resultante. |
| Área de la depresión | reutilizable | Huella de la depresión (`area_m2`); junto a la profundidad define el volumen capaz. |
| Volumen de la depresión | reutilizable | Capacidad de almacenamiento (`volume_capacity_m3 = shape_factor·A·D_geom`, paraboloide). Ojo: es volumen *de la depresión*, no flow accumulation. |
| Pendiente | reutilizable | Controla drenaje y tiempo de residencia (`slope`, si viene el registro). |
| Elevación / altitud | reutilizable | Contexto topográfico e hidrogeológico; no es feature de la fixture (el builder HAB-002 no la modela), reutilizable en registros reales. |
| Distancia a agua / red de drenaje | reutilizable | Proximidad a cauces/red (`distance_to_network_m`, si viene): drenaje, recarga o conexión con cursos permanentes. |
| Precipitación reciente/antecedente | reutilizable | Es quien llena la depresión; en la fixture es la constante `fill_fraction`, en datos reales sería lluvia por evento/fecha (CHIRPS) y hoy **no** es feature por registro. |
| Temperatura / evapotranspiración (ETo) | reutilizable | Pérdida por evaporación en el balance de duración; en la fixture es constante de config (`evaporation_mm_day`), no feature por registro. |
| Humedad del suelo / infiltración | reutilizable | Pérdida por infiltración (`infiltration_mm_day` en la fixture); en datos reales variaría por suelo (SoilGrids). |
| TWI (índice topográfico de humedad) | reutilizable | Humedad potencial del terreno; GLOBAL-006 ya lo calcula por depresión. No entra en la fixture mínima HAB-002. |
| Curvatura topográfica | reutilizable | Forma cóncava/convexa de la depresión; GLOBAL-006 la calcula. No entra en la fixture mínima. |
| Flow accumulation / área contributiva | reutilizable | Agua que converge a la depresión desde su cuenca; en datos reales, clave del llenado. No entra en la fixture (sin DEM no se puede derivar). |
| Uso del suelo | sustituible | Las clases urbanas En-Peu no transfieren: se sustituyen por cubierta rural/vegetación e impermeabilidad del suelo. |
| Dosel / sombra (urbano) | sustituible | El sombreado urbano se sustituye por cobertura vegetal/NDVI rural (afecta evaporación). No implementado en la fixture. |
| Rugosidad superficial | sustituible | La rugosidad urbana (edificios, calles) se sustituye por rugosidad microtopográfica del terreno. No implementada en la fixture. |
| Orientación de calles | inaplicable | No hay calles en el contexto rural de charcas; el aspecto del terreno es otro concepto y de segundo orden aquí. |
| Proximidad a barrancos | inaplicable | Variable de inundación urbana española (caminos de avenida); su análogo rural ya está cubierto por distancia a la red y flow accumulation. |
| Infraestructura urbana (alcantarillado, viales, densidad edificada) | inaplicable | Sin contrapartida en depresiones naturales a 30 m; incluirla sería fuga de dominio urbano. |

## 2. Builder reproducible versionado por hash

`build_dataset(records, config, synthetic_targets=...)`:

- **Entrada:** `DepressionRecord(lat, lon, area_m2, geom_depth_m,
  slope=None, distance_to_network_m=None, depth_m=None,
  duration_days=None)`. Los targets observados pueden venir en el
  registro; con `synthetic_targets=True` se generan con la regla física
  (abajo) y el dataset se etiqueta como sintético.
- **Features (siempre en este orden):** `area_m2`, `geom_depth_m`,
  `log_area_m2`, `volume_capacity_m3`, `slope`,
  `distance_to_network_m`. Las dos últimas son NaN si el registro no las
  trae (los modelos ML las imputan por mediana; regla física y media no
  las usan).
- **Targets:** `depth_m` (m) y `duration_days` (días).
- **Hash:** `dataset_hash` = sha256 del JSON canónico
  (`sort_keys`, separadores compactos) de features + targets + config.
  Mismo input + misma config ⇒ mismo hash; cualquier cambio en una
  feature, un target o la config cambia el hash.
- **Config (`DatasetConfig`):** `block_size_deg=0.5`,
  `fill_fraction=0.65`, `shape_factor=0.5`, `evaporation_mm_day=3.0`,
  `infiltration_mm_day=5.0`, `noise_depth_rel=0.08`,
  `noise_duration_rel=0.10`, `seed=42`.

### Regla física de la fixture sintética (documentada, no datos reales)

```
V_cap      ≈ shape_factor · A · D_geom            (paraboloide: media D/2)
fill_eff   = fill_fraction · clip(1 − 0.8·slope, 0.55, 1.0)
depth_m    = shape_factor · fill_eff · D_geom     (el área se cancela)
loss_mm/d  = (evap + infilt) · (1 + 0.3·exp(−distancia/500))
duration   = depth_mm / loss_mm/d
```

ambos multiplicados por ruido gaussiano relativo con semilla de la
config. Es decir: por construcción de la fixture,
**depth ≈ k · profundidad geométrica** con correcciones menores de
pendiente (profundidad) y distancia a la red (duración). La fixture
(`make_synthetic_depressions`, n=240, semilla 42, extensión
4.8–6.8 °N / −2.5–−0.5 °E, área lognormal, profundidad geométrica
mediana ≈0.55 m) solo ejercita el método; no procede de ningún DEM.

## 3. Evaluación: baseline trivial → regla física → ML (bloques espaciales)

Protocolo (`evaluate_models`), declarado en ese orden **antes** de
modelar:

1. **`mean_baseline`** (trivial): media del fold de entrenamiento.
2. **`physical_rule_geom_depth`** (regla física sencilla): `y ≈ k·D_geom`
   con `k` through-origin ajustado en el fold de entrenamiento.
3. **`random_forest`** y **`hist_gradient_boosting`** (sklearn).

Validación **espacial por bloques** (`spatial_block_folds`): bloques de
rejilla lat/lon de 0.5° asignados completos a folds (round-robin
determinista sobre los bloques ordenados; prohibido el split aleatorio).
Cada muestra es test en exactamente un fold y las métricas (R², RMSE,
MAE) se calculan sobre las predicciones out-of-fold. Se evalúan **ambos**
targets; ninguno se excluye.

Demo (`python -m mal_data_climate.habitat.enpeu --demo`, n=240, seed=42,
4 folds), hash del dataset resultante:
`586114feae8592383822909b65f4e7bffc65b1761f3c754ed1e697047707d50d`.

| Target | Modelo | R² | RMSE | MAE |
|---|---|---:|---:|---:|
| depth_m | mean_baseline | −0.008 | 0.0872 | 0.0659 |
| depth_m | physical_rule_geom_depth | +0.949 | 0.0197 | 0.0144 |
| depth_m | random_forest | +0.918 | 0.0249 | 0.0151 |
| depth_m | hist_gradient_boosting | +0.843 | 0.0344 | 0.0190 |
| duration_days | mean_baseline | −0.002 | 9.2013 | 6.7659 |
| duration_days | physical_rule_geom_depth | +0.910 | 2.7597 | 2.0075 |
| duration_days | random_forest | +0.902 | 2.8740 | 1.8709 |
| duration_days | hist_gradient_boosting | +0.807 | 4.0356 | 2.3559 |

El mejor ML en ambos targets es RandomForest (por RMSE).

### Importancia y PDP (mejor modelo, RandomForest ajustado full-fit)

Importancia por permutación (5 repeticiones, scoring RMSE; unidades del
target —m para depth, días para duration):

- depth_m: `geom_depth_m`=0.1071, `slope`=0.0060,
  `distance_to_network_m`=0.0012 (resto ≈ 0).
- duration_days: `geom_depth_m`=10.7913, `slope`=0.7891,
  `volume_capacity_m3`=0.5236.

PDP (`partial_dependence`, kind=average, solo features numéricas) de
`geom_depth_m`, monótono creciente como manda la regla generadora:
depth_m pasa de 0.0624 a 0.3488 m sobre el grid 0.239–1.158 m;
duration_days, de 6.39 a 38.73 días. Diagnóstico descriptivo sobre el
modelo full-fit (optimista), no estimación held-out.

### Veredicto explícito

**El ML NO aporta frente a la regla física de la depresión en esta
fixture.** Supera con mucho al baseline trivial (la media no explica
nada), pero RandomForest empeora a `y ≈ k·D_geom` en profundidad
(RMSE 0.0249 vs 0.0197 m) y también en duración (2.874 vs 2.760 días);
HistGradientBoosting empeora más. La permutación y el PDP confirman que
todo el peso está en la profundidad geométrica, con la pendiente como
efecto secundario menor —exactamente lo que la regla física ya captura
sin coste de modelo—.

Caveat obligatorio: este veredicto es sobre la **fixture sintética**,
cuyo proceso generador es casi exactamente esa regla física (más ruido).
Con targets *reales* —donde el llenado depende de la lluvia del evento,
el suelo y el área contributiva, ausentes de la regla geométrica— hay
que repetir esta misma comparación por bloques antes de adoptar (o
descartar) el ML. Lo que HAB-002 deja listo es ese protocolo, no una
conclusión sobre charcas reales.

## 4. Limitaciones

- Sin DEM real, sin datos En-Peu y sin targets observados: todo número
  de arriba es de la fixture sintética etiquetada.
- Cada registro es una depresión con un único evento sintético
  (`fill_fraction` constante): no hay dimensión temporal ni lluvia,
  suelo o temperatura por registro (son constantes de config).
- `duration_days` se deriva de `depth_m` y la pérdida: los dos targets
  no son independientes en la fixture.
- Bloques adyacentes pueden caer en folds distintos (sin buffer): la
  autocorrelación espacial en los bordes no está anulada, solo el
  solape de bloques.
- Features colineales por construcción (`area`, `log_area`,
  `volume_capacity=0.5·A·D_geom`, `geom_depth`) reparten la importancia
  por permutación; la dominancia de `geom_depth_m` debe leerse con esa
  cautela.
- Permutación y PDP se calculan sobre el modelo ajustado con todo el
  dataset: describen al modelo, no una capacidad predictiva nueva.

## 5. Uso y reproducción

```bash
OMP_NUM_THREADS=1 MKL_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 \
  uv run python -m mal_data_climate.habitat.enpeu --demo

OMP_NUM_THREADS=1 MKL_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 \
  uv run pytest tests/test_habitat_enpeu.py -q
```

Con registros reales (targets observados), el llamante pasa
`DepressionRecord(..., depth_m=..., duration_days=...)` y
`build_dataset(records, config)` —sin `synthetic_targets`—; el hash
versiona exactamente esos datos y esa config.
