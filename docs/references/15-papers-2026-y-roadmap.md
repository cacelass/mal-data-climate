# Papers 2024–2026 y roadmap: de los modelos sintéticos a los datos reales

**Fecha de corte:** 2026-12-15  
**Alcance:** síntesis de la literatura 2024–2026 y de los gaps del corpus
explorados para `mal-data-climate`, con un roadmap priorizado de features
nuevas.  
**Nota de trazabilidad:** los DOI y arXiv se reproducen tal cual fueron
facilitados en la exploración. Este documento no cierra ninguna feature ni
modifica el backlog: los IDs propuestos son sugerencias para el líder.

---

## 1. Resumen ejecutivo

El proyecto acumula **53 features en `done`**. Ese volumen refleja sobre
todo pipeline, modelos y validación sobre datos sintéticos o parciales.
Las tres features que quedan bloqueadas son precisamente las que exigen
realidad externa, no más código local:

| Feature bloqueada | Motivo |
|---|---|
| `VAL-001` | La serie real completa no está en disco y, con el hindcast real ya ejecutado sobre el periodo disponible, el modelo directo no bate a la climatología (skill global −0,053). |
| `HYDRO-001` | No hay todavía SoilGrids, ET de producto ni persistencia observada real para calibrar/validar el modelo hidrológico contra observaciones. |
| `STAKE-001` | Requiere entrevistas reales con ONG/asociaciones/programas de malaria: trabajo externo, no automatizable, y sin conversaciones registradas hasta la fecha. |

### El primer hindcast real (2026-12-15)

El 2026-12-15 se ejecutó el primer hindcast **real**, usando la caché de
CHIRPS disponible y el ONI de la NOAA, para el periodo **2000–2018**:

- **Skill global: −0,053.** El modelo directo no supera a la climatología
  en Ghana.
- **Savanna: negativo en todos los horizontes** evaluados.
- El resultado no es un fallo de ejecución: es una medición. Por primera
  vez el pipeline se ha contrastado con lluvia real y ha perdido contra
  el baseline trivial.

Esto invalida la estrategia implícita anterior —añadir modelos sobre
fixtures— como vía para mejorar la predicción. Un modelo más complejo
entrenado o validado sin datos reales solo produce una respuesta más
precisa a una pregunta equivocada.

### Conclusión y cambio de prioridad

La prioridad ya no es más modelos. Es, en este orden:

1. **Datos reales materializados y trazables** en `data/` (Fase A).
2. **Predictores correctos** según la literatura reciente: EANI/CANI
   para el Atlántico tropical, SEAS5-BCSD ya corregido por sesgo en
   lugar de SEAS5 crudo, y CHIRPS v3 antes de que v2 se agote (Fase B).
3. **Capa de observación Sentinel-1** de superficie de agua por
   depresión, con sus límites de tamaño explícitos (Fase C).
4. **Integración y corpus**: alineación en vivo con `mal-core` y
   refresco de los topics de dominio (Fase D).

Los apartados siguientes documentan la evidencia (papers), el estado
actual del corpus y sus huecos, y el roadmap derivado.

---

## 2. Papers 2024–2026 encontrados

Para cada referencia: **hallazgo** en una o dos frases tal cual se
reporta en la exploración, e **implicación accionable** en una frase.

### 2.1 Predictores oceánicos, lluvia y previsión estacional

- **Xing et al. (2024), *npj Climate and Atmospheric Science* 7:214.**
  DOI: 10.1038/s41612-024-00762-7.
  - *Hallazgo:* el modo Eastern Atlantic Niño (EAN) explica más del 40 %
    de la varianza de la lluvia costera del Golfo de Guinea, frente al
    modo Central Atlantic Niño (CAN). En hindcast, EANI+Niño3.4
    (r = 0,61) supera a ATL3+Niño3.4.
  - *Implicación:* incorporar EANI/CANI como predictores candidatos y
    contrastarlos contra el ONI actual antes de seguir con Niño3.4/ATL3.

- **Atiah et al. (2025), *Hydrology* 12:251.**
  DOI: 10.3390/hydrology12100251.
  - *Hallazgo:* SEAS5.1 supera a CFSv2 en la región; la skill decae con
    el lead y mejora al agregar los pronósticos a escala mensual/decadal.
  - *Implicación:* preferir SEAS5.1 a CFSv2 y agregar mensual/decadal
    en cualquier miembro estacional que se adopte.

- **Weber et al. (2026), *Earth System Science Data* 18:5259.**
  DOI: 10.5194/essd-18-5259-2026.
  - *Hallazgo:* SEAS5-BCSD está listo para usar (0,25°, 1981–2024),
    mientras que SEAS5 crudo presenta CRPSS negativo sobre África.
  - *Implicación:* cualquier uso de SEAS5 en este proyecto debe partir
    de la versión BCSD, nunca del pronóstico crudo.

- **Funk et al. (2026), *Scientific Data* 13:718.**
  DOI: 10.1038/s41597-026-07096-4.
  - *Hallazgo:* se publica CHIRPS v3; la serie v2 termina en diciembre
    de 2026.
  - *Implicación:* planificar la migración del loader a v3 en 2026,
    antes de que v2 deje de ser una opción mantenible.

### 2.2 Observación de superficie de agua y Sentinel-1

- **Dieng et al. (2024), *Water Resources Research*.**
  DOI: 10.1029/2023WR034975.
  - *Hallazgo:* la hidrología explícita alcanza ~96 % frente a ~90 % de
    apoyarse solo en Sentinel-1.
  - *Implicación:* Sentinel-1 debe alimentar el balance hidrológico, no
    sustituirlo; la capa de observación complementa al modelo físico.

- **Slinski et al. (2025), *Frontiers in Water*.**
  DOI: 10.3389/frwa.2025.1320010.
  - *Hallazgo:* APWC (Landsat+Sentinel-1) detecta agua en 22/22 charcas
    estudiadas, pero falla en superficies <1 ha; supera a la GSW.
  - *Implicación:* usar APWC/GSW como referencia cruzada documentando
    el sesgo por debajo de ~1 ha, crítico para charcas pequeñas.

- **Randriamihaja et al. (2025), *Malaria Journal* 24:107.**
  DOI: 10.1186/s12936-025-05344-3.
  - *Hallazgo:* se definen indicadores Sentinel-1 por polígono para
    caracterizar hábitats, con límite práctico en <0,04 ha.
  - *Implicación:* adoptar indicadores por depresión/polígono en lugar
    de medias por celda, declarando el suelo de detección.

- **Khare et al. (2025), *Environmental Research Letters*.**
  DOI: 10.1088/1748-9326/ae137b.
  - *Hallazgo:* DW-GSWE discrepa de la GSWE de Landsat en más del 50 %
    de la ocurrencia.
  - *Implicación:* no mezclar productos de agua sin una matriz de
    desacuerdo previa; cada fuente necesita su propia equivalencia.

- **OPERA DSWx-S1.** DOI: 10.5067/OPDSWS1-L3V1.
  - *Hallazgo:* producto de agua dinámica desde Sentinel-1 a 30 m, con
    revisita de 6–12 días y detección útil por encima de ~3 ha.
  - *Implicación:* candidata a fuente temporal de episodios donde la
    GSW estática no basta, asumiendo su umbral de ~3 ha.

### 2.3 Corrección de sesgo y asimilación

- **Tanguy et al. (2025), *Hydrology and Earth System Sciences* 29:1587.**
  DOI: 10.5194/hess-29-1587-2025.
  - *Hallazgo:* la corrección de sesgo por quantile mapping (QM-BC)
    supera ampliamente al particle filter, y solo a lead corto; el
    orden correcto es BC antes que asimilación.
  - *Implicación:* activar QM-BC por bioma×mes antes que cualquier
    filtro de partículas, con criterio de parada si no aporta.

- **El Gharamti et al. (2024), *Hydrology and Earth System Sciences* 28:3133.**
  DOI: 10.5194/hess-28-3133-2024.
  - *Hallazgo:* un EnKF-OI híbrido con covarianza climatológica evita
    el colapso del ensemble en la asimilación.
  - *Implicación:* si se asimila, hacerlo con covarianza climatológica
    de fondo en lugar de covarianza de flujo pura.

### 2.4 Embeddings geoespaciales

- **Herzog et al. (2025), arXiv:2511.13655 — OlmoEarth.**
  - *Hallazgo:* OlmoEarth ofrece embeddings geoespaciales reutilizables
    como entrada para tareas regionales sin reentrenar desde cero.
  - *Implicación:* evaluar OlmoEarth como representación de entrada
    antes de construir features espectrales ad hoc.

- **Corley et al. (2026), arXiv:2603.02080.**
  - *Hallazgo:* el pooling por estadísticas sobre embeddings mejora
    ~6 % bajo split espacial.
  - *Implicación:* usar pooling por estadísticas (no solo la media) y
    validar siempre con split espacial, no aleatorio.

- **Brown et al. (2025), arXiv:2507.22291 — AlphaEarth.**
  - *Hallazgo:* AlphaEarth proporciona embeddings anuales, con acceso
    cerrado según la exploración.
  - *Implicación:* descartarlo como dependencia práctica; no construir
    loaders sobre un producto al que no se puede leer.

- **Ai2 (2026), arXiv:2610.32294 — OlmoEarth v1.3.**
  - *Hallazgo:* leer Ghana sin agregar al vuelo costaría ~305 GB/año
    (128 días), lo que exige lectura con zarr/obstore y agregación en
    origen.
  - *Implicación:* la lectura real debe hacerse con zarr/obstore y
    pooling al leer; bajar el cubo completo es inviable.

---

## 3. Estado del corpus y gaps

La exploración del corpus deja un inventario con huecos concretos. Esta
es la foto actual, sin edulcorar:

| Área | Estado / gap |
|---|---|
| Topics del corpus (`sources.json`) | 53 topics registrados; **38 sin fuente fija** todavía. |
| Topics de dominio | Los **9 topics de dominio no tienen candidatos** aún. |
| Manifest de datos | Declara **5 datasets (~1,57 GB) ausentes en disco**: solo están el manifiesto y una caché parcial. |
| ERA5 / ET | Sin credenciales CDS. Además, el loader actual pide solo la hora 00:00, insuficiente para FAO-56. |
| SoilGrids | **Sin loader**: no existe lectura de suelos en el proyecto. |
| GSW | Solo está materializado `occurrence`; sin capas temporales no hay episodios de persistencia observados. |
| OlmoEarth | Sin lectura con zarr/obstore: en la práctica, **NO-GO** con el acceso actual. |
| BM en `mal-core` | Existe código C++ (`mal_abm_fast`, `pool_hydrology.hpp`) **sin binario compilado en esa ruta**; conceptualmente duplica HYDRO-002. |
| Integración INT-003 | Unilateral: `mal-core` no expone schema de forcing contra el que contrastar. |
| Etiquetado climático | Sin etiquetado Köppen de las zonas de estudio. |
| CHIRPS (loader actual) | El COG 2019–2024 devuelve **404** con el loader actual. |

Lectura de conjunto:

- El cuello de botella no es algorítmico: es de **materialización**
  (ficheros que el manifest declara y el disco no tiene) y de **acceso**
  (credenciales, loaders y formatos). De ahí que `VAL-001` e
  `HYDRO-001` lleven bloqueadas desde antes del hindcast real.
- La capa de observación está construida sobre un único
  producto estático (GSW `occurrence`), insuficiente para hablar de
  episodios de persistencia que es lo que el hidrograma necesita.
- Hay trabajo paralelo en el repo padre (`mal-core`) que compite con
  HYDRO-002: sin una alineación explícita, habrá dos implementaciones
  del mismo balance hidrológico divergiendo en silencio.

---

## 4. Roadmap de features nuevas priorizadas

Lo siguiente no es backlog cerrado: es la propuesta priorizada que
sale de los apartados 1–3. Los ID son **sugeridos**. El esfuerzo se
expresa en S (corto), M (medio) y L (largo) relativos.

| ID sugerido | Título | Por qué | Criterio de éxito medible | Esfuerzo |
|---|---|---|---|---|
| DATA-011 | Materializar manifest | Sin disco no hay VAL/HYDRO reales | sha256 = manifest, ≤10 GB, validador en verde | M |
| DATA-012 | Loader SoilGrids 250 m | Falta la capa de suelos de HYDRO-001 | Loader alineado a CHIRPS, test verde, procedencia registrada | M |
| DATA-013 | ET real | ERA5 sin credenciales y 00:00 no sirve a FAO-56 | ET desde CDS con credenciales o GLEAM/MOD16 público, cobertura declarada | M–L |
| DATA-014 | GSW temporal (episodios) | `occurrence` no da persistencia ≥7–14 d | Episodios ≥7–14 d (o DSWx-S1) con equivalencia documentada | L |
| INT-004 | Alineación en vivo con `mal-core` | INT-003 unilateral; BM C++ duplica HYDRO-002 | Diff de schema = 0 contra `mal-core` | M |
| DATA-015 / EMB-001 | Lectura real OlmoEarth | Sin zarr/obstore es NO-GO (~305 GB/año Ghana) | zarr/obstore + stats-pooling + split espacial; Δ≥0,03 o se descarta | L |
| CLIMATE-014 | EANI/CANI + barrera primaveral | EAN >40 % varianza costera (Xing 2024) | ΔCRPSS ≥0,02 en JJAS contra el baseline actual | M |
| CLIMATE-015 | Miembro SEAS5-BCSD 0–6 m | SEAS5 crudo CRPSS<0 en África (Weber 2026) | Miembro integrado fusionado por bioma, CRPSS reportado por lead | M–L |
| CLIMATE-016 | QM-BC bioma×mes antes que PF | Tanguy 2025: BC >> PF a lead corto | Activación solo donde ΔCRPSS ≥0,02; si no, *kill* | M |
| OBS-001 | Indicadores S1 por depresión | Límites por tamaño (<0,04 ha / <1 ha / ~3 ha) | Indicadores por depresión + matriz GSW/DW/DSWx | L |
| KNOW-002 | Refresh de topics | 38/53 sin fuente fija; 9 de dominio sin candidatos | Topics de dominio y fundacionales con fuentes fijadas | S–M |
| CHIRPS v3 (Fase B) | Loader CHIRPS v3 | v2 termina dic-2026 (Funk 2026); COG 2019–2024 da 404 | Loader v3 activo; gate S recalculado con CRPS, no RMSE | M |

### Fases

**Fase A — Datos** (`DATA-011` … `DATA-014`). Materializar el manifest
con sha256 y techo de 10 GB, añadir SoilGrids 250 m alineado con
CHIRPS, resolver la ET real (CDS con credenciales o, en su defecto,
GLEAM/MOD16 público) y construir los episodios temporales de agua
(GSW temporal o DSWx-S1) con equivalencia documentada. Esta fase es
el desbloqueo de `VAL-001` e `HYDRO-001`: sin ella, todo lo demás se
valida contra sintéticos.

**Fase B — Predictores** (`CLIMATE-014`, `CLIMATE-015`,
`CLIMATE-016`, **CHIRPS v3**). EANI/CANI con la barrera primaveral
explícita (umbral ΔCRPSS ≥0,02 en JJAS), SEAS5-BCSD como miembro
0–6 meses fusionado por bioma, y QM-BC por bioma×mes **antes** que
ningún filtro de partículas. CHIRPS v3 entra como ítem explícito de
esta fase: loader nuevo y recálculo del gate S con **CRPS, no RMSE**,
aprovechando para resolver el 404 de 2019–2024. La v2 se agota en
diciembre de 2026: migrar es obligatorio, no opcional.

**Fase C — Observación y embeddings** (`OBS-001`, `DATA-015`/`EMB-001`).
Indicadores Sentinel-1 por depresión con umbrales de tamaño declarados
y matriz de desacuerdo GSW/DW-GSWE/DSWx-S1, dado que Khare et al.
(2025) muestran discrepancias >50 % entre productos. En paralelo,
lectura real de OlmoEarth con zarr/obstore, pooling por estadísticas y
split espacial (Corley et al. 2026): si la mejora no alcanza Δ≥0,03
sobre el baseline, la feature se descarta en lugar de arrastrarse.

**Fase D — Integración y corpus** (`INT-004`, `KNOW-002`). Alineación
en vivo con `mal-core` hasta que el diff de schema sea 0, cerrando la
unilateralidad de INT-003 y la duplicación BM/HYDRO-002. Y refresco
del corpus (`sources.json`): fijar fuentes para los topics de dominio
y los fundacionales, hoy mayoritariamente sin candidato.

### Orden de ejecución recomendado

1. **DATA-011 primero.** Es la condición de todo lo demás: series
   reales completas y verificables por sha256.
2. **CHIRPS v3 en paralelo**, por la fecha de fin de v2 (dic-2026)
   y porque resuelve el 404 que hoy impide cerrar 2019–2024.
3. **Fase B** sobre datos ya materializados; cada predictor entra
   con su umbral ΔCRPSS y su criterio de descarte ya escritos.
4. **Fases C y D** sin prisa pero sin bloqueo: la observación S1 y
   los embeddings no deben retrasar la validación climática, y la
   alineación con `mal-core` debe preceder a cualquier calibración
   hidro que luego haya que rehacer.

---

## 5. Limitaciones y honestidad

Tres límites que deben acompañar a cualquier uso de este documento:

1. **El skill real de `VAL-001` es negativo (−0,053).** El modelo
   directo, con CHIRPS de caché y ONI real (2000–2018), no bate a la
   climatología en Ghana, y en savanna pierde en todos los
   horizontes. Hasta que la Fase B demuestre ΔCRPSS positivo contra
   ese baseline, no debe afirmarse capacidad predictiva alguna.
2. **La descarga CHIRPS 2019–2024 falla con 404** en el loader
   actual. El periodo de validación 2019–2024 sigue, por tanto, sin
   cerrar; el hindcast real disponible cubre 2000–2018. La migración
   a CHIRPS v3 (Fase B) es también la vía para resolverlo.
3. **Ningún paper citado autoriza afirmar predicción de incidencia
   de malaria.** La literatura revisada cubre lluvia, predicción
   estacional, superficie de agua y corrección de sesgo. La
   incidencia es salida del ABM de `mal-core` (el BM), no de esta
   capa climática: confundir ambas cosas sería el error exacto que
   el hindcast real acaba de dejar en evidencia.

Añádase, en menor medida, que los umbrales de detección de agua
dependen del producto (<0,04 ha en indicadores S1 por polígono,
<1 ha en APWC, ~3 ha en DSWx-S1) y que los productos discrepan entre
sí con frecuencia: toda capa de observación debe declarar su suelo
de detección y su matriz de desacuerdo.

---

## 6. Cierre

El proyecto no necesita otro modelo: necesita cerrar el ciclo entre
datos reales, predictores que la literatura respalda y observación
con límites declarados. Cuando DATA-011 y CHIRPS v3 estén en disco,
y CLIMATE-014/015/016 hayan pasado —o caído— por sus umbrales
ΔCRPSS, `VAL-001` e `HYDRO-001` podrán reabrirse sobre evidencia, no
sobre fixtures. Hasta entonces, el resultado honesto es el que ya
tenemos: skill −0,053, y un roadmap ordenado para cambiarlo.
