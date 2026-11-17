# Política de rama, PR, revisión y merge

> Fuente: feature `PROC-001`. Complementa `AGENTS.md` (sección "Git push workflow")
> y el arnés de features (`harness/featureslist.json`).

## Reglas que no se saltan

1. **Los agentes nunca hacen `push` ni `merge`.** El push es siempre una decisión
   explícita del humano. `git push --force` está prohibido; solo se usa
   `git ps` (`push --force-with-lease`) tras reescritura local, y siempre por
   decisión humana.

2. **Una feature = una rama = un PR.** La rama sigue la convención de prefijo
   por área: `common/`, `core/`, `exec/`, `sim/`, `data/`, `docs/`, `feat/`,
   `fix/`. Ejemplo: `feat/FEAT-001-reproducible-features`.

3. **No se commitea directo a `main`.** Todo cambio entra por PR, aunque sea
   del mantenedor. `main` solo recibe merges aprobados.

4. **El arnés es la fuente de verdad del backlog.** Un PR externo puede
   referenciar features del backlog (`FEAT-001`, `INT-002`, …) en el título o
   en el cuerpo; el arnés las marca y registra sin que el autor toque
   `harness/featureslist.json` ni `harness/progress/`. Esos ficheros los escribe
   únicamente el agente `harness`.

## Flujo de una feature

```
1. harness next            → elige la feature pendiente con deps en done
2. harness start --id X    → marca in_progress, vuelca criterios en current.md
3. harness claim --files   → reclama los ficheros que tocará
4. implementer → reviewer  → bucle hasta aprobado (máx. 3 rechazos)
5. harness finish          → puerta GATE-1..4 (init.sh verde, evidencia real,
                            reviewer aprobado, certeza suficiente)
6. documentation update_prd → regenera docs/prd.md
7. git commit_feature --dry-run → propone versión + mensaje + ficheros
8. (humano confirma) git commit_feature → commit
9. (humano decide) git push / git ps
```

## Plantilla de PR

Ver `.github/PULL_REQUEST_TEMPLATE.md`. Todo PR debe incluir: gate verde,
criterios de aceptación cumplidos, evidencia reproducible, riesgos y SHA del
commit.

## Revisión de un PR que toca el BM en C++

El simulador (BM) vive en `../mal-core/src/mal_core/abm/` (C++ + pybind11).
Un PR que lo toca debe:

1. Compilar el binario: `cd ../mal-core && cmake --build build --target malariasim_abm`.
2. Ejecutar el smoke del contrato: `uv run pytest tests/test_abm_contract.py -q`.
3. Verificar que el `contract_version` del sidecar no cambió sin actualizar
   `mal_data_climate/abm_contract.py` y `references/04-abm.md`.
4. Si cambió la firma CLI, actualizar `ABM_FLAGS` y el pitfall del binario
   obsoleto documentado en `references/04-abm.md`.

Los agentes no ejecutan el merge: dejan el PR listo y notifican al humano.