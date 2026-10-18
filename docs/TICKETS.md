# TICKETS — mal-data-climate Climate Prediction System

> **Fuente:** `resumen_llm.md` §12 (Backlog de mejoras)
> **Fecha de generación:** 2026-10-18
> **Proyecto:** MalariaSentinel / mal-data-climate
> **Horizonte:** 24 meses (predicción interanual)
> **Total de tickets:** 12 (A1-A3, B4-B7, C8-C9, D10-D12)

---

## Resumen de prioridades

| Grupo | Items | Prioridad | Esfuerzo total |
|---|---|---|---|
| **A — Corrección crítica** | A1, A2, A3 | 🔴 Alta | 1-2 días + 1 semana |
| **B — Calidad del modelo** | B4, B5, B6, B7 | 🟡 Media | ~1 semana |
| **C — Producto vivo** | C8, C9 | 🟡 Media | ~3 días |
| **D — Productos accionables** | D10, D11, D12 | 🟢 Baja | ~3 días |

---

## Grupo A — Corrección crítica (antes de código)

### CLIMATE-001: Coherencia espacial en el Monte Carlo

| Campo | Valor |
|---|---|
| **ID** | CLIMATE-001 |
| **Título** | Coherencia espacial en el Monte Carlo |
| **Descripción** | Si se muestrean trayectorias por celda de forma independiente, dos efectos incorrectos: (1) Mapas incoherentes — una celda vive un año Niña húmedo y su vecina uno seco, cuando ENSO mueve regiones enteras juntas. (2) Incertidumbre regional subestimada — al agregar celdas independientes la varianza se cancela, pero en la realidad la anomalía es común — el P10-P90 agregado sale demasiado estrecho. |
| **Grupo** | A — corrección |
| **Prioridad** | 🔴 Alta |
| **Esfuerzo** | Bajo (si se decide pronto) |
| **Dependencias** | Ninguna (decisión de arquitectura temprana) |
| **Criterios de aceptación** | [ ] El muestreo MC usa años-analog completos (campos espacialmente enteros), no celda individual |
| | [ ] Las trayectorias MC preservan la correlación espacial de ENSO |
| | [ ] El P10-P90 agregado regional es >= al P10-P90 individual (no subestimado) |
| | [ ] Documentación en `docs/knowledge/` explica la decisión de arquitectura |
| **Notas** | En vez de muestrear celda a celda, muestrear **años-analog completos**: campos espacialmente enteros de años históricos elegidos por similitud (fase ENSO × estación × tendencia). Los miembros MC pasan a ser "años tipo" enteros. |

---

### CLIMATE-002: Pooling jerárquico de matrices

| Campo | Valor |
|---|---|
| **ID** | CLIMATE-002 |
| **Título** | Pooling jerárquico de matrices de transición por bioma |
| **Descripción** | No puedes estimar una matriz por celda × mes × ENSO. Con ~40 años de registro: por celda-mes-fase ENSO ≈ 40 años × P(fase); Niño/Niña ≈ 20-25% de los años → ≈ 7-14 muestras para estimar una matriz 3×3 (9 parámetros) ⇒ inviable estadísticamente. Solución: estimar la matriz a nivel de bioma o cluster regional (miles de muestras) y aplicar efectos celda estilo-Maher encima (λ = exp(μ + efecto_bioma + efecto_celda)). |
| **Grupo** | A — corrección |
| **Prioridad** | 🔴 Alta |
| **Esfuerzo** | Medio |
| **Dependencias** | CLIMATE-001 (coherencia espacial) |
| **Criterios de aceptación** | [ ] Las matrices de transición se estiman a nivel de bioma (no de celda individual) |
| | [ ] Se aplica corrección celda estilo-Maher (λ = exp(μ + efecto_bioma + efecto_celda)) |
| | [ ] El pooling usa shrinkage por bioma con efecto celda |
| | [ ] Documentación en `docs/knowledge/matematicas/1982_MAHES_POISSON_MODEL.md` |
| **Notas** | La clusterización de biomas deja de ser decorativa — se vuelve el mecanismo de estimación de las matrices. Es un *must* de diseño, no un nice-to-have. |

---

### CLIMATE-003: Estudio de techo de predecibilidad

| Campo | Valor |
|---|---|
| **ID** | CLIMATE-003 |
| **Título** | Estudio de techo de predecibilidad (techo de skill) |
| **Descripción** | Antes de construir nada, medir cuánto hay que ganar. Si el techo es 12% de mejora, el proyecto es "útil pero modesto" y lo sabes en 2 días; si es 35%, sabes que vale la pena pulir meses. Método (hindcast sobre datos ya disponibles): Datos: CHIRPS diario 1981-2024 (Ghana AOI) + ONI/ERSSTv5 Niño3.4. Métricas objetivo por celda y año Y (2000-2024): días lluviosos anuales, totales por estación, racha máx. Para cada año Y, entrenar SOLO con datos ≤ Y-1 (sin leakage). |
| **Grupo** | A — corrección |
| **Prioridad** | 🔴 Alta |
| **Esfuerzo** | 1-2 días |
| **Dependencias** | Ninguna (primero de todo) |
| **Criterios de aceptación** | [ ] Hindcast walk-forward con split temporal estricto (train ≤ Y-1, test = Y) |
| | [ ] Baseline A (climatología): predecir Y con media 1981-(Y-1) |
| | [ ] Baseline B (ENSO): regresión métrica ~ ONI lags (SON Y-1, MAM Y) |
| | [ ] Baseline C (tendencia): recta temporal ajustada ≤ Y-1 |
| | [ ] Combined: B + C juntas |
| | [ ] Scoring: CRPS (distribuciones) o RMSE (punto), reportar por estación × bioma |
| | [ ] Gate pre-registrado: S (ENSO+tendencia) < 0.05 → replantear; 0.05-0.12 → modesto; 0.12-0.30 → sano; > 0.30 → alto |
| | [ ] Resultado escrito en `docs/` antes del primer commit del prototipo |
| **Notas** | Coste: DuckDB sobre agregados mensuales de CHIRPS — computación de horas, 1-2 días de trabajo. Resultado obligatorio: el número S escrito en `docs/` antes del primer commit. |

---

## Grupo B — Calidad del modelo

### CLIMATE-004: HMM con estados latentes

| Campo | Valor |
|---|---|
| **ID** | CLIMATE-004 |
| **Título** | HMM con estados latentes (monzón activo/break) |
| **Descripción** | Los estados "seco/húmedo/lluvioso" son observaciones ruidosas de un régimen oculto (monzón activo / break). Un HMM con 2-4 estados latentes es el upgrade estándar de las cadenas de Markov para lluvia: captura los ciclos activo/break del monzón mejor que los bins observados. |
| **Grupo** | B — calidad |
| **Prioridad** | 🟡 Media |
| **Esfuerzo** | Medio |
| **Dependencias** | CLIMATE-002 (pooling jerárquico), CLIMATE-003 (techo) |
| **Criterios de aceptación** | [ ] HMM con 2-4 estados latentes implementado en `transition.py` |
| | [ ] Estados latentes capturan ciclos activo/break mejor que bins observados |
| | [ ] Comparación OOS: HMM vs Markov crudo (CRPS por estado) |
| | [ ] Referencia en `docs/knowledge/references/1994_HUGHES_GUTTORP_NHMM.md` |
| **Notas** | Implementar como NHMM con covariables (logit multinomial o kernel gaussiano) — Hughes & Guttorp 1994. Paquetes: `hmmlearn` o `pyhsmm`. |

---

### CLIMATE-005: Markov de orden 2 (rachas)

| Campo | Valor |
|---|---|
| **ID** | CLIMATE-005 |
| **Título** | Markov de orden 2 para captura de rachas |
| **Descripción** | El umbral biológico es "≥7-14 días de agua estancada" — eso es persistencia, que el orden 1 modela mal. Orden 2 sigue siendo estimable (con el pooling de CLIMATE-002) y captura que los meses lluviosos son estriados. Alternativa directa: modelar la distribución de longitudes de racha húmeda. |
| **Grupo** | B — calidad |
| **Prioridad** | 🟡 Media |
| **Esfuerzo** | Bajo |
| **Dependencias** | CLIMATE-002 (pooling jerárquico) |
| **Criterios de aceptación** | [ ] Markov de orden 2 implementado (transición depende de estado_t y estado_{t-1}) |
| | [ ] Captura de rachas húmedas/seca validada OOS |
| | [ ] Comparación con distribución de longitudes de racha (Geometric/Negative Binomial) |
| | [ ] Umbral biológico 7-14 días verificado como output del modelo |
| **Notas** | Alternativa: Hidden Semi-Markov (HSMM) con duración explícita de rachas húmeda/seca. Ver catálogo en §13.2 resumen_llm.md. |

---

### CLIMATE-006: Modos ATL3, IOD, AMO

| Campo | Valor |
|---|---|
| **ID** | CLIMATE-006 |
| **Título** | Incorporar modos de teleconexión (ATL3, IOD, AMO) |
| **Descripción** | ATL3 (Atlántico tropical) afecta directamente a la costa guineana — Ghana está en su huella. IOD (Océano Índico) — teleconexión al monzón de África occidental. AMO — señal multidecadal del Sahel (solo como covariable de tendencia, no como dimensión de matriz). Guardia n ≥ 30 por régimen (umbral de edgebet). |
| **Grupo** | B — calidad |
| **Prioridad** | 🟡 Media |
| **Esfuerzo** | Bajo |
| **Dependencias** | CLIMATE-004 (HMM con estados latentes) |
| **Criterios de aceptación** | [ ] ATL3 implementado como covariable en NHMM |
| | [ ] IOD implementado como covariable en NHMM |
| | [ ] AMO implementado como covariable de tendencia |
| | [ ] n ≥ 30 por régimen verificado para cada modo |
| | [ ] Skill reportado por modo (CRPS por ATL3/IOD/AMO) |
| **Notas** | Ver §13.1: la forma correcta es un NHMM con covariables (logit multinomial o kernel gaussiano) — Hughes-Guttorp. |

---

### CLIMATE-007: Híbrido SEAS5 año 1

| Campo | Valor |
|---|---|
| **ID** | CLIMATE-007 |
| **Título** | Híbrido estadístico-dinámico con SEAS5 para el año 1 |
| **Descripción** | El sistema estacional Copernicus (SEAS5, ~7 meses de lead, ya vía CDS que usas para ERA5) condiciona los primeros 1-2 ciclos estacionales; tu cadena Markov×ENSO cubre más allá. Sube bastante el skill del año 1, que es donde se mira primero. Tercer miembro del ensemble. |
| **Grupo** | B — calidad |
| **Prioridad** | 🟡 Media |
| **Esfuerzo** | Medio |
| **Dependencias** | CLIMATE-003 (techo de predecibilidad) |
| **Criterios de aceptación** | [ ] SEAS5 integrado vía CDS (misma auth que ERA5) |
| | [ ] SEAS5 usado para meses 1-12, Markov×ENSO para meses 13-24 |
| | [ ] SEAS5 como tercer miembro del ensemble (λ_fusion con w OOS) |
| | [ ] Skill del año 1 mejorado vs Markov solo |
| | [ ] Referencia en `docs/knowledge/references/2021_COPERNICUS_SEAS5.md` |
| **Notas** | Tercer miembro del ensemble: (1) Markov mes×ENSO, (2) Climatología+tendencia (Maher), (3) SEAS5 (primer año). Fusión λ_fusion con pesos OOS por bioma. |

---

## Grupo C — Producto vivo

### CLIMATE-008: Filtro de partículas (MC mensual re-ponderado)

| Campo | Valor |
|---|---|
| **ID** | CLIMATE-008 |
| **Título** | Filtro de partículas: pronóstico auto-correctivo mensual |
| **Descripción** | Tu Monte Carlo produce N miembros. Cada mes llega CHIRPS observado (latencia ~2 días prelim) → re-ponderar los miembros: los que predijeron bien el mes pasado ganan peso. Los primeros 12-18 meses dejan de ser open-loop y se corrigen solos con la realidad. Requisito arquitectónico (desde el día 1): guardar los miembros MC completos (o sus estadísticas mensuales por celda), no solo los percentiles — el filtro es re-weighting, no re-entrenamiento. |
| **Grupo** | C — producto vivo |
| **Prioridad** | 🟡 Media |
| **Esfuerzo** | Medio |
| **Dependencias** | CLIMATE-001 (coherencia espacial), CLIMATE-002 (pooling jerárquico) |
| **Criterios de acceptance** | [ ] Miembros MC completos guardados (no solo percentiles) |
| | [ ] Re-weighting mensual con CHIRPS observado implementado |
| | [ ] Peso de cada miembro proporcional a log-likelihood del mes observado |
| | [ ] Los primeros 12-18 meses se corrigen con observación real |
| | [ ] Producto dinámico: PDF actualizable mensualmente, no estático |
| **Notas** | Es la diferencia entre un PDF estático y un producto que el programa de eliminación usa cada mes. |

---

### CLIMATE-009: Degradación elegante por bioma (kill switch en mapa)

| Campo | Valor |
|---|---|
| **ID** | CLIMATE-009 |
| **Título** | Degradación elegante por bioma con kill switch |
| **Descripción** | Si el hindcast (§11.4) falla el gate CRPS para un bioma, ese bioma no se apaga: se muestra como "climatología únicamente" (sin claim de skill). El mapa nunca miente — cada región declara su nivel de skill real. Patrón directo de `degraded_zones` / kill-switches de edgebet (§9). |
| **Grupo** | C — producto vivo |
| **Prioridad** | 🟡 Media |
| **Esfuerzo** | Bajo |
| **Dependencias** | CLIMATE-003 (techo de predecibilidad), CLIMATE-008 (filtro de partículas) |
| **Criterios de aceptación** | [ ] Gate CRPS por bioma implementado (pre-registrado antes de entrenar) |
| | [ ] Bioma que falla gate → muestra "climatología únicamente" (sin claim de skill) |
| | [ ] Mapa declara skill real por región (no miente) |
| | [ ] Kill switch implementado (patrón edgebet `degraded_zones`) |
| | [ ] Referencia en edgebet `monitoring/kill_switches.py` |
| **Notas** | Patrón de edgebet: `degraded_zones()` (ΔBrier vs versión anterior = alerta temprana). |

---

## Grupo D — Productos accionables

### CLIMATE-010: Índice de prioridad de depresiones

| Campo | Valor |
|---|---|
| **ID** | CLIMATE-010 |
| **Título** | Índice de prioridad de depresiones |
| **Descripción** | Inventario estático (tu amigo) × activación climatológica histórica = ranking "top-N depresiones hotspot" por región. Accionable ya para larvicidas dirigidos — y gratis: es estático × media histórica, no necesita proyección. |
| **Grupo** | D — productos accionables |
| **Prioridad** | 🟢 Baja |
| **Esfuerzo** | Bajo |
| **Dependencias** | CLIMATE-003 (techo de predecibilidad) |
| **Criterios de aceptación** | [ ] Inventario estático de depresiones (DEM 30 m) disponible |
| | [ ] Activación climatológica histórica calculada por depresión |
| | [ ] Ranking "top-N depresiones hotspot" generado por región |
| | [ ] Output: CSV/Parquet con depresión_id, región, índice_prioridad, prob_activación_histórica |
| | [ ] Producto usable inmediatamente (sin esperar proyección) |
| **Notas** | Producto "ya" — estático × media histórica. No requiere proyección interanual. |

---

### CLIMATE-011: Escenarios what-if de calentamiento

| Campo | Valor |
|---|---|
| **ID** | CLIMATE-011 |
| **Título** | Escenarios what-if de calentamiento |
| **Descripción** | Como la tendencia es paramétrica (el evolutivo), abrir el gancho: "+0.5°C adicional" o "año Niño con doble frecuencia". Los programas de eliminación planifican con escenarios, no con una sola trayectoria. |
| **Grupo** | D — productos accionables |
| **Prioridad** | 🟢 Baja |
| **Esfuerzo** | Bajo |
| **Dependencias** | CLIMATE-003 (techo), CLIMATE-005 (Markov orden 2), CLIMATE-007 (SEAS5) |
| **Criterios de aceptación** | [ ] Gancho de escenario implementado en la cadena de cálculo |
| | [ ] Escenario "+0.5°C adicional" genera trayectorias MC consistentes |
| | [ ] Escenario "año Niño con doble frecuencia" implementado |
| | [ ] Output: comparativa de escenarios (trayectorias + estadísticas) |
| | [ ] Referencia en §12.4 de resumen_llm.md |
| **Notas** | Los programas de eliminación planifican con escenarios, no con una sola trayectoria. |

---

### CLIMATE-012: GEV en máximos de racha húmeda

| Campo | Valor |
|---|---|
| **ID** | CLIMATE-012 |
| **Título** | GEV en máximos de racha húmeda |
| **Descripción** | Para la pregunta de planificación "¿cuál es el peor mes de los próximos 2 años?": ajuste de extremos (GEV) a los máximos anuales de longitud de racha húmeda. Cola de la distribución, no la media. Alternativa: GPD (peaks-over-threshold) con umbral biológico directo (7-14 días). |
| **Grupo** | D — productos accionables |
| **Prioridad** | 🟢 Baja |
| **Esfuerzo** | Medio |
| **Dependencias** | CLIMATE-005 (Markov orden 2, para rachas), CLIMATE-001 (coherencia espacial MC) |
| **Criterios de aceptación** | [ ] GEV ajustado a máximos anuales de racha húmeda (por celda) |
| | [ ] Parámetros GEV estimados (shape, scale, location) con IC |
| | [ ] "Peor mes de los próximos 2 años" calculable por celda |
| | [ ] P(racha ≥ 14 días) calculable vía GPD (peaks-over-threshold) |
| | [ ] Extremos reportados por bioma × estación |
| **Notas** | Cola de la distribución, no la media. Complementa el modelo principal con información de extremos. |

---

## Orden de ejecución recomendado

| Paso | Ticket | Qué | Coste | Por qué primero |
|---|---|---|---|---|
| 1 | **CLIMATE-003** | Techo de predecibilidad | 1-2 días | Te dice si el proyecto es 12% o 35% antes de invertir |
| 2 | **CLIMATE-001** + **CLIMATE-002** | Coherencia espacial + pooling | ~1 semana | Decisiones de arquitectura temprana |
| 3 | **CLIMATE-008** | Filtro de partículas | días | Requiere MC de CLIMATE-001 |
| 4 | **CLIMATE-009** | Kill switch por bioma | días | Rigor desde el día 1 |
| 5 | **CLIMATE-004** + **CLIMATE-005** + **CLIMATE-006** + **CLIMATE-007** | Calidad iterativa | ~1 semana | Escalar calidad sobre base correcta |
| 6 | **CLIMATE-010** + **CLIMATE-011** + **CLIMATE-012** | Productos D | ~3 días | Valor inmediato en paralelo |

> **Nota:** A1 (CLIMATE-001) y A2 (CLIMATE-002) no son mejoras opcionales — son las dos trampas en las que un prototipo "funciona en el notebook" pero da resultados **incorrectos** (incoherencia espacial) o **ingenuos** (matrices sin datos suficientes).

---

## Referencias cruzadas

- **resumen_llm.md §12:** Backlog original de 12 mejoras
- **resumen_llm.md §12.1:** Grupo A — corrección crítica
- **resumen_llm.md §12.2:** Grupo B — calidad del modelo
- **resumen_llm.md §12.3:** Grupo C — producto vivo
- **resumen_llm.md §12.4:** Grupo D — productos accionables
- **resumen_llm.md §12.5:** Orden de ejecución
- **edgebet:** `monitoring/kill_switches.py`, `models/conformal.py`, `models/model_registry.py`

---

## Historial

| Fecha | Acción | Autor |
|---|---|---|
| 2026-10-18 | Generación inicial desde resumen_llm.md | Agente supervisor |
