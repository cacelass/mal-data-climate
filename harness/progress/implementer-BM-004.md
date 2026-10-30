# implementer · BM-004

- **Fecha:** 2026-10-30
- **Veredicto:** ok

BM-004 implementado. Contrato ABM verificado desde wrapper.py/runner.py en mal-core: 50+ flags CLI11, manifest AOI con env/habitat/hosts/mobility, salida COG+sidecar con contract_version/generator_version/abm_params_hash, resolucion binaria (bin/ prefiere sobre build/), pitfall del binario obsoleto documentado. Tests: 8 tests (parse_help, reference generada, verify, sidecar schema, manifest analysis, pitfall documentado). Pendiente: ejecucion real del binario si se compila.
