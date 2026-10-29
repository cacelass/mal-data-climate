# implementer · CLIMATE-003

- **Fecha:** 2026-10-29
- **Veredicto:** ok

CLIMATE-003 implementado con datos sinteticos. Hindcast walk-forward con 4 baselines: A(climatologia), B(ENSO), C(tendencia), D(combined). Metricas: RMSE, MAE, CRPS. WalkForwardCV genera splits temporales estrictos (train<=Y-1, test=Y). Predicibilidad: umbral <0.05 replantear, 0.05-0.12 modesto, 0.12-0.30 sano, >0.30 alto. Tests: 16 tests (split temporal, climatologia, ENSO, tendencia, combined, scoring, gate, integracion). Guard contra NaN en tendencia (varianza anos=0). Pendiente con datos reales: estudio con CHIRPS mensual/diario y ONI real. Evidencia: 247 passed, 30 skipped.
