## Resumen

<!-- Qué cambia y por qué. Una o dos frases. -->

## Feature del backlog

- ID: `XXXX-000`
- Título: <!-- título de harness/featureslist.json -->

## Checklist

- [ ] `./init.sh` termina con `ENTORNO LISTO` (gate verde)
- [ ] `make lint` pasa sin errores
- [ ] `make typecheck` pasa (mypy --strict)
- [ ] `make test` pasa con cobertura ≥ 80 %
- [ ] Cada criterio de aceptación de la feature está cumplido y tiene evidencia
- [ ] El reviewer aprobó (ver `harness/progress/reviewer-<ID>.md`)
- [ ] `docs/prd.md` regenerado (`documentation update_prd`)
- [ ] Versión subida y CHANGELOG actualizado (`git commit_feature`)
- [ ] Sin secretos ni rutas absolutas en el diff

## Evidencia reproducible

```
# pega aquí la salida real de ./init.sh / make test
```

## Riesgos y supuestos

<!-- Qué podría romperse, qué se asume, qué queda fuera de alcance. -->

## Si toca el BM (C++)

- [ ] Binario recompilado (`cmake --build`)
- [ ] `tests/test_abm_contract.py` verde
- [ ] `contract_version` del sidecar verificado
- [ ] `references/04-abm.md` actualizado si cambió la firma