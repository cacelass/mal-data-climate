# P0: Resolución Espacial y Falsa Precisión

**Prioridad:** Crítica | **Etiquetas:** `P0`, `geoespacial`, `resolución`, `hidrología`

## Problema
Las fuentes tienen resoluciones muy diferentes:
- CHIRPS: ~5 km
- ERA5: ~10-25 km
- Copernicus DEM: 30 m
- JRC GSW: 30 m

**Tener DEM a 30m NO significa que la precipitación o hidrología se conozcan a esa resolución.** Una celda meteorológica contiene cientos de depresiones topográficas con hidrología diferente.

## Acciones Requeridas
1. Incorporar y evaluar variables topográficas derivadas del DEM:
   - Pendiente (slope)
   - Curvatura (profile + plan curvature)
   - Índice Topográfico de Humedad (TWI = ln(a/tanβ))
   - Área de captación (flow accumulation)
   - Distancia hidrológica a red de drenaje
   - Conectividad hidrológica (D-infinity, MD-infinity)
   - Permeabilidad del suelo (SoilGrids)
   - Capacidad de infiltración
   - Evapotranspiración (MOD16, ERA5-Land, GLEAM)
   - Persistencia de humedad (series temporales GSW)

2. Diferenciar explícitamente en el modelo:
   - Depresión topográfica (geometría)
   - Depresión con capacidad potencial de acumular agua (topografía + suelo)
   - Depresión que efectivamente acumula agua (hidrología + clima)
   - Hábitat potencialmente adecuado para Anopheles (hidrología + biología)

3. **No asumir que todas las depresiones topográficas son criaderos.**

## Criterios de Aceptación
- [ ] Variables topográficas calculadas y validadas contra literatura
- [ ] Modelo de activación usa variables derivadas, no solo DEM raw
- [ ] Documentación clara de limitaciones de resolución
- [ ] Tests que validen que predicciones a 30m degradan grácilmente a resolución climática

## Referencias
- Auditoría técnica §4.P0
- Roadmap Fase 2