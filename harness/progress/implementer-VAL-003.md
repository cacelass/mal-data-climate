# implementer · VAL-003

- **Fecha:** 2026-12-15
- **Veredicto:** ok

VAL-003: hindcast real ejecutado (CHIRPS cache .npy 2000-2018 + ONI NOAA real, sin fuga, skill global -0,0532 reportado tal cual). evaluation/real_data.py + rebuild_result en hindcast.py + tests/test_hindcast_real.py (29 passed con walk_forward). baseline_metrics_real.json con source real y procedencia con hashes. Decisión de gate: S<0.05 => degradar a climatología.
