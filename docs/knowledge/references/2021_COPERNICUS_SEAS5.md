# SEAS5: Sistema de predicción estacional (Copernicus, 2021)

> CLIMATE-007 — Híbrido estadístico-dinámico con SEAS5.

## Referencia

Copernicus Climate Change Service (C3S) (2021). *Seasonal forecast system
SEAS5*. https://cds.climate.copernicus.eu/cdsapp#!/dataset/sseasonal-original-t-l
Monthly averaged data from 1981 to present.

## Motivación

SEAS5 proporciona pronósticos dinámicos de hasta 12 meses con un ensemble
de 50+ miembros. Para el sistema Centinela:
- Meses 1-12: SEAS5 aporta el pronóstico dinámico (vientos, temperatura,
  precipitación).
- Meses 13-24: Markov×ENSO (CLIMATE-004/005) mantiene la predicción.
- Fusión: λ_fusion pondera SEAS5 vs Markov según skill OOS.

## Integración

- Descarga vía CDS (Climate Data Store) con misma auth que ERA5.
- Variables relevantes: precipitación (tp), viento (u10, v10), temperatura (t2m).
- Resolución: ~0.25 grados.
- Miembros del ensemble: 50+ (deterministic forecast + 50 perturbed members).

## Referencias adicionales

- Stockdale, T. et al. (2019). *ECMWF seasonal forecast system SEAS5*.
  ECMWF Technical Memorandum.
- Vitart, F. (2017). *SEAS5: A new seasonal forecast system*. ECMWF Newsletter.
