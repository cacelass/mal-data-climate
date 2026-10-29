# implementer · GLOBAL-003

- **Fecha:** 2026-10-29
- **Veredicto:** ok

GLOBAL-003 implementado. Paquete de region autocontenido con spec declarativo. Funciones: build_region_package(spec, base_path), region_status(region_id), load_region(region_id). Manifest con URL, sha256, fecha, licencia, atribucion por fichero. Idempotencia: carga manifest existente si ya hay derivados. Status: built/partial/stale con motivo. Tests: 18 tests (build desde spec, derivados por producto, manifest, idempotencia, status built/partial/stale/no existe, file entry roundtrip, manifest save/load, load_region con rutas, helpers sha256). Pendiente con datos reales: descarga + hashing de ficheros reales.
