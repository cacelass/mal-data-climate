# implementer · INT-001

- **Fecha:** 2026-10-30
- **Veredicto:** ok

INT-001 implementado. Mapa de integracion mal-data-climate <-> mal-commonlib: tabla dataset->loader con unidades, nodata, rejilla, cache_dir, manifest_keys. 5 contratos (chirps_monthly, chirps_daily, dem, gsw, enso). 3 gaps (ERA5->adapt_there, SMAP->discarded, WorldPop->adapt_there). make_integration_check() detecta cambios por hash SHA256. save_reference genera references/07-integracion.md con tabla, gaps y flujo de cambios. Tests: 12 tests (campos completos, manifest_keys, verify valido, gaps decision, integration_check, flujo cambios, ContractMap helpers). Pendiente: verificacion con import real de loaders mal-commonlib.
