# 08 — Resolución espacial: qué puede y qué no puede decir un DEM de 30 m

> RES-001. Código: `mal_data_climate/features/terrain_derived.py`
> (`slope_horn`, `curvatures`, `flow_accumulation`,
> `topographic_wetness_index`, `distance_to_drainage`,
> `drainage_connectivity_fraction`, `block_average_dem`,
> `classify_depressions`, demo con `python -m
> mal_data_climate.features.terrain_derived --demo`).

## El problema en una tabla

| Fuente | Resolución típica | Qué resuelve | Qué no resuelve |
|--------|-------------------|--------------|-----------------|
| CHIRPS | ~0,05° ≈ 5 km | Lluvia agregada: estacionalidad, anomalías a escala regional | Dónde llueve dentro de la celda; un charco de 20 m |
| ERA5 (reanálisis) | ~10–25 km | Forzamiento meteorológico a gran escala | Convección local y microtopografía |
| DEM (p. ej. Copernicus GLO-30) | 30 m | **Forma** del terreno: pendiente, curvatura, cubetas, cauces | Si hay agua hoy, ni cuánta, ni durante cuánto tiempo |
| JRC Global Surface Water | 30 m | Ocurrencia de agua superficial en el pasado | Agua de esta semana; agua bajo dosel denso |

Una celda CHIRPS de 5 km contiene ~(5000/30)² ≈ **28 000 píxeles de DEM**;
una de ERA5 a 25 km, ~700 000. «Tenemos el DEM a 30 m» no implica conocer
la precipitación ni la hidrología a 30 m: la lluvia se conoce a km y la
topografía a 30 m, y entre ambas escalas hay procesos (infiltración,
escorrentía sub-celda, pisadas, obras humanas) que ninguno de los dos
productos ve. Lo que sí se puede hacer a 30 m —y es lo que hace este
módulo— es derivar variables de forma y **no confundirlas con agua
observada**.

## Qué se deriva y con qué método

Funciones puras sobre arrays `numpy` `(z, cellsize)`, con nodata = no
finito (NaN donde la plantilla 3×3 toca nodata; bordes por extrapolación
lineal, finita pero menos fiable):

| Derivada | Método (declarado en el código) | Limitación principal |
|----------|--------------------------------|----------------------|
| Pendiente `tan(β)` | Horn (1981), 3×3 ponderado 1-2-1 | Suaviza cambios sub-píxel; en bordes, extrapolación |
| Curvatura de perfil y plan | Segundas derivadas centrales + fórmulas tipo Evans; perfil < 0 cóncavo (retiene), plan < 0 convergente; 0 en llano estricto | Explota cerca de pendientes casi nulas si no se guarda el llano |
| Acumulación de flujo | D8 simple (un receptor: máximo descenso), **sin relleno de depresiones** | Las microcubetas del DEM cortan el flujo; sin dispersión (D∞/MFD), infiltración ni evaporación |
| TWI = ln(a/tan β) | `a` = acumulación × cellsize (ancho de contorno ≈ cellsize); suelo `tan β ≥ 1e-3` | El suelo de pendiente *es* el TWI en llanos: declararlo al comparar |
| Distancia a drenaje | EDT euclidiana a celdas con acumulación ≥ umbral (en celdas: reescalar al cambiar de resolución) | Si no hay red definida, distancia = NaN (indefinida), no 0 |
| Conectividad | Fracción de celdas de drenaje cuyo flujo D8 alcanza el borde del ráster | Binaria y dependiente de la ventana; una cubeta cerrada «no conecta» y aun así puede ser el charco |

## Los 4 niveles y qué significa cada uno

El clasificador (`DepressionLevel`, umbrales en `DepressionThresholds`)
es **anidado**: cada nivel exige el anterior. Los umbrales por defecto son
heurísticos sin calibrar en campo; están escritos en el código para poder
discutirlos, no porque estén medidos.

| Nivel | Regla (resumen) | Qué afirma | Qué **no** afirma |
|-------|-----------------|------------|-------------------|
| 0 `NONE` | No cumple ni la forma | Nada | Que no pueda haber agua (un neumático no es una depresión topográfica) |
| 1 `TOPOGRAPHIC_DEPRESSION` | Pendiente ≤ 0,20 y (perfil o plan cóncavo/convergente, o mínimo local) | La *forma* es de cubeta/vaguada | Que llegue agua, que se quede, ni que haya larvas |
| 2 `POTENTIAL_DEPRESSION` | Nivel 1 con pendiente ≤ 0,05 (~3°) | *Capacidad* potencial de retener si llegara agua | Que el agua llegue (eso lo decide la lluvia y la cuenca, no la forma) |
| 3 `ACCUMULATION_DEPRESSION` | Nivel 2 con área aguas arriba ≥ 20 000 m² y TWI ≥ 7 | Según este D8, aquí se acumula escorrentía | Persistencia temporal ni agua real observada |
| 4 `HABITAT_POTENTIAL` | Nivel 3 con pendiente ≤ 0,02, TWI ≥ 9, distancia a drenaje ≤ 150 m **y cellsize ≤ 90 m** | Forma + acumulación + proximidad al agua son *compatibles* con agua estancada si llueve | Que sea un criadero: sin precipitación, persistencia (GSW temporal), suelo, vegetación, insolación y larvas, no hay afirmación de hábitat |

Dos decisiones deliberadas:

- **No toda depresión es un criadero.** Los niveles 1–2 existen
  precisamente para que una vaguada seca no se disfrace de hábitat, y el
  4 se llama *potencial* a propósito.
- **La conectividad al borde no es puerta del nivel 4.** Una cubeta que
  no evacua es, en gran parte, lo que buscamos; exigir que alcanzara el
  borde excluiría los charcos cerrados y premiaría los cauces que drenan.
  La conectividad se reporta como diagnóstico de evacuación de la red.

## Degradación grácil al agregar

`block_average_dem` promedia bloques (p. ej. 30 m → 240 m) y el test de
`tests/test_terrain_derived.py` verifica el comportamiento:

- Las derivadas siguen **finitas** en las celdas válidas (pendiente,
  curvaturas, TWI, acumulación, distancia con umbral reescalado) y la
  altura media se conserva.
- Los niveles bajos sobreviven pero **suavizados**: la cubeta de 30 m se
  convierte en una suave concavidad entre bloques.
- `HABITAT_POTENTIAL` **desaparece a resolución gruesa por guarda
  explícita** (`cellsize ≤ 90 m`): a 240 m un charco de decenas de metros
  es sub-celda, y etiquetarlo sería inventar certeza que el dato no tiene.
  A esa resolución el producto legítimo es contexto de cuenca (niveles
  1–3), no localización de criaderos.

Ojo con los umbrales «en celdas» al agregar: la misma red física son
menos celdas a mayor resolución (≈ área/cellsize²). El área aguas arriba
del nivel 3 ya está en m² por eso; el umbral de la red de drenaje hay que
reescalarlo a mano (la demo muestra cómo).

## Referencias metodológicas (breves)

- Horn, R. W. (1981). *Hill shading and the reflectance map*. Proc. IEEE
  69(1) — pendiente por diferencias finitas 3×3 ponderadas.
- Zevenbergen, L. W. & Thorne, C. R. (1987). *Quantitative analysis of
  land surface topography*. Earth Surface Processes and Landforms 12 —
  curvaturas desde segundas derivadas de la plantilla 3×3.
- Evans, I. S. (1972/1979). *General surface form characteristics* —
  curvaturas de perfil y plan usadas aquí (perfil < 0 cóncavo).
- Beven, K. J. & Kirkby, M. J. (1979). *A physically based, variable
  contributing area model of basin hydrology*. hydrological sciences
  bulletin 24(1) — TWI = ln(a/tan β).
- O'Callaghan, J. F. & Mark, D. M. (1984). *The extraction of drainage
  networks from digital elevation data*. Computer Vision, Graphics and
  Image Processing 28 — flujo D8 por máximo descenso.
- Jenson, S. K. & Domingue, J. O. (1988). *Extracting topographic
  structure from digital elevation data*. Photogrammetric Engineering &
  Remote Sensing 54 — relleno de depresiones (deliberadamente **no**
  aplicado aquí: sin relleno la cubeta estanca el flujo, que es la señal
  que clasifica el nivel 3; con relleno habría que buscar otra señal).
- Wilson, J. P. & Gallant, J. C. (2000). *Terrain Analysis: Principles
  and Applications*. Wiley — marco general; recordatorio de que toda
  derivada depende de la resolución del DEM de entrada.

## Limitaciones que quedan abiertas

1. Umbrales sin calibrar contra persistencia de agua ni presencia
   larvaria: los niveles son una hipótesis ordenada, no un inventario.
2. D8 sin relleno ni dispersión: cuencas cortadas por microdepresiones
   del DEM y acumulación frágil en llanos (donde el TWI lo manda el suelo
   de pendiente).
3. Sin lluvia a 30 m: el paso de «acumulación potencial» a «agua hoy»
   exige bajar CHIRPS con criterio (p. ej. reparto proporcional a la
   acumulación) o usar persistencia GSW, y aun así seguirá sin ver
   charcos efímeros ni antrópicos.
4. Ventanas: la distancia a drenaje y la conectividad dependen del borde
   de la ventana DEM elegida; una cuenca cortada por la ventana miente.
