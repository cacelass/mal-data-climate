# P0: Validación Científica Real — Hindcast con Datos Reales

**Prioridad:** Crítica | **Etiquetas:** `P0`, `validación`, `ciencia`, `hindcast`

## Problema
El archivo `models/baseline_metrics.json` contiene resultados **sintéticos** (`source: synthetic`, `rows: 30`). No demuestran capacidad predictiva sobre datos climáticos reales de Ghana. Tampoco está demostrado el rendimiento de matrices de transición ni modelos probabilísticos.

## Acciones Requeridas
1. Construir dataset histórico real (CHIRPS + ERA5 + ENSO + DEM + GSW para Ghana, 2000-2024)
2. Separar estricta temporalmente: entrenamiento (2000-2018) / evaluación (2019-2024)
3. Generar predicciones históricas usando **solo** información disponible en cada fecha de origen
4. Evaluar horizontes: 1 mes, 3 meses, 6 meses, 12 meses, 24 meses
5. Comparar contra:
   - Climatología histórica (media por mes/bioma)
   - Modelos estadísticos sencillos (persistencia, tendencia lineal)
   - Modelos ENSO (Markov condicionado por fase ENSO)
6. Evaluar por bioma y por estación (seca/lluviosa)
7. Evaluar calibración probabilística (reliability diagrams, sharpness)
8. Calcular intervalos de confianza mediante **bootstrap por bloques temporales** (no i.i.d.)
9. Registrar: datasets, versiones, configuración, hashes de cada experimento

## Métrica de Skill
```
S = 1 - (CRPS_modelo / CRPS_climatología)
```
- S > 0: mejora frente a climatología
- S = 0: equivalente
- S < 0: inferior

**No declarar éxito por mejorar una única métrica o periodo.** El modelo debe demostrar mejoras reproducibles frente a benchmarks sencillos.

## Criterios de Aceptación
- [ ] Hindcast completo 2000-2024 con walk-forward validation
- [ ] CRPS calculado por horizonte, bioma, estación
- [ ] Skill S > 0 demostrado en al menos 2 de 3 horizontes principales
- [ ] Calibración probabilística verificada (PIT histograms)
- [ ] Intervalos de confianza al 95% via block bootstrap
- [ ] Informe reproducible con hashes de datos, código, config
- [ ] Resultados en `models/baseline_metrics_real.json` con `source: real`

## Referencias
- Auditoria técnica §4.P0
- Roadmap Fase 1