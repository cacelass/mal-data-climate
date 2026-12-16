# implementer · INT-004

- **Fecha:** 2026-12-16
- **Veredicto:** ok

INT-004 ronda 2: mal-core adopto el contrato (src/mal_core/schemas/forcing_interannual.py + monthly_to_daily.py, 48 tests). Roundtrip write_forcing->read_forcing_interannual diff=0 en 10 campos y 12 metadatos, sin bump. Commits: mal-core en monorepo 59c3854; docs/integration_contract.md 140b691. Reviewer r1 rechazo solo por criterio 3 (doc desactualizado), r2 APROBADO mu.cert 0.95.
