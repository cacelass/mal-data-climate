# 06 — Flujo de PR y revisión (PROC-001)

## Política

Ver `docs/pr-review-policy.md`. Resumen:

- Los agentes **nunca** hacen `push` ni `merge`. El push es siempre decisión
  humana (`git push` o `git ps` tras reescritura).
- Una feature = una rama = un PR. Prefijos: `common/`, `core/`, `exec/`,
  `sim/`, `data/`, `docs/`, `feat/`, `fix/`.
- No se commitea directo a `main`.
- El arnés es la fuente de verdad del backlog; un PR externo puede referenciar
  features (`FEAT-001`, …) y el arnés las marca sin que el autor toque
  `harness/`.

## Plantilla y CI

- Plantilla: `.github/PULL_REQUEST_TEMPLATE.md` (checklist de gate, criterios,
  evidencia, riesgos, sección BM).
- CI: `.github/workflows/pr-gate.yml` exige `harness gate`, `make lint`,
  `make typecheck`, `make test` y la presencia de la plantilla.

## Revisar un PR que toca el BM (C++)

1. Compilar: `cd ../mal-core && cmake --build build --target malariasim_abm`.
2. Smoke del contrato: `uv run pytest tests/test_abm_contract.py -q`.
3. Verificar `contract_version` del sidecar y actualizar
   `mal_data_climate/abm_contract.py` + `references/04-abm.md` si cambió.
4. Si cambió la firma CLI, actualizar `ABM_FLAGS` y el pitfall del binario
   obsoleto en `references/04-abm.md`.

Los agentes dejan el PR listo y notifican al humano; no ejecutan el merge.