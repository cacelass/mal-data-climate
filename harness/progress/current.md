# Tarea actual

**Feature:** HAB-001
**Estado:** in_progress
**Iniciada:** 2026-12-03
**Responsable:** implementer

## Objetivo

Inversion del flujo actual: el ABM no recibe un raster de habitat ya cocinado, pregunta por un nodo y una fecha y nosotros contestamos si alli se forma charco, cuanto dura y con que confianza. La respuesta se deriva de depresiones a 30 m, ocurrencia de agua (GSW), lluvia antecedente y matrices de transicion, y viaja al ABM por el manifest de AOI: precomputada por ventana y mes, nunca por HTTP dentro del bucle C++. El ABM ya tiene logica propia de habitat (habitat_engine.hpp, pool_hydrology) asi que el contrato debe decir quien manda donde, o tendremos dos modelos discutiendo.

## Criterios de aceptación

- [ ] Contrato de consulta documentado y versionado: (nodo, fecha, lluvia antecedente) devuelve P(charco), profundidad, area, duracion, confianza y procedencia
- [ ] La respuesta se precomputa por ventana y mes y llega al ABM por el manifest de AOI, sin red en el bucle
- [ ] Cada respuesta es trazable a la depresion y a la lluvia que la justifican, y reproducible bit a bit
- [ ] Se compara con la logica de habitat del ABM (habitat_engine, pool_hydrology) y se documenta quien manda en cada caso
- [ ] La cache por (nodo, mes) es idempotente y el total no supera el tope de 10 GB

## Bitácora

Spec aprobada por el humano; contrato en features/HAB-001.feature.

## Bloqueos

_(ninguno)_
