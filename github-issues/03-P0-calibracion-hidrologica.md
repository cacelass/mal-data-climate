# P0: Calibración Hidrológica — Balance Hídrico y Persistencia

**Prioridad:** Crítica | **Etiquetas:** `P0`, `hidrología`, `calibración`, `físico-estadístico`

## Problema
La arquitectura pretende predecir activación de depresiones y persistencia de agua 7-14 días, pero faltan componentes de calibración física:
- SoilGrids no integrado
- Evapotranspiración no modelada
- Balance hídrico simplificado no calibrado con observaciones reales

## Balance Hídrico Objetivo
```
ΔW = P - ET - I - Q
```
- P: precipitación (CHIRPS/ERA5)
- ET: evapotranspiración (MOD16/GLEAM/ERA5-Land)
- I: infiltración (función de suelo, pendiente, humedad antecedente)
- Q: escorrentía (función de topografía, suelo, intensidad lluvia)

## Acciones Requeridas
1. Integrar **SoilGrids** (textura, densidad aparente, materia orgánica, pH, profundidad)
2. Investigar productos ET: MOD16A2, ERA5-Land, GLEAM, SSEBop
3. Estimar propiedades hidráulicas del suelo (pedotransfer functions: Saxton & Rawls, Rosetta)
4. Modelar infiltración (Green-Ampt, Philip, o curva SCS-CN adaptada)
5. Modelar escorrentía (curva número SCS, kinematic wave, o ML calibrado)
6. Estimar almacenamiento de agua en depresión (geometría DEM + balance hídrico)
7. Modelar evaporación de agua libre (Penman-Monteith, Priestley-Taylor)
8. Estimar persistencia: días hasta que ΔW ≤ 0
9. Calibrar parámetros usando observaciones reales (GSW, sondas, literatura)
10. Cuantificar incertidumbre (Monte Carlo en parámetros + forcing)

## Enfoque Híbrido Físico-Estadístico
- Usar física para estructura y restricciones
- Usar ML (XGBoost, RF, NN) para parámetros difíciles (infiltr, evap) **solo donde haya datos de calibración**
- Conservar interpretabilidad física: no cajas negras puras

## Criterios de Aceptación
- [ ] SoilGrids descargado, procesado, alineado a grid CHIRPS
- [ ] ET integrado y validado contra torres de flujo (FLUXNET) si disponibles
- [ ] Balance hídrico calibrado con observaciones de agua superficial (GSW, altimetría, in-situ)
- [ ] Persistencia predicha vs observada: RMSE < 3 días, bias < 1 día
- [ ] Incertidumbre propagada y reportada
- [ ] Documentación de assumptions y limitaciones

## Referencias
- Auditoría técnica §4.P0
- Roadmap Fase 2
- Saxton & Rawls (2006) Soil Water Characteristics
- Allen et al. (1998) FAO-56 Penman-Monteith