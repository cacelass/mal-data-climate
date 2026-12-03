# implementer · CLIMATE-009

- **Fecha:** 2026-12-03
- **Veredicto:** ok

CLIMATE-009: gate de skill por bioma con kill switch.

Nuevo modulo mal_data_climate/ml/skill_gate.py: BiomeGate con register (umbrales por bioma), evaluate (CRPS MAE proxy por bioma), is_degraded, get_fallback (climatología únicamente), get_skill_map; KillSwitch con activate/deactivate, is_zone_degraded, filter_valid_zones, to_dict/from_dict; SkillGateManager con setup, evaluate (auto-activate kill switch), get_status.

tests/test_skill_gate.py: 10 tests (registration, evaluate, degraded, fallback, skill_map, kill_switch_activate, kill_switch_filter, kill_switch_serialization, skill_gate_manager, main_demo).

Suite: 411 passed, 30 skipped. Cobertura 84%. Lint y typecheck verdes.
