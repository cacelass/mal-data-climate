# Notebook 02: Bucle ABM pregunta-respuesta (NB-001)

> Hallazgo: ABM consulta HabitatQuery en cada paso temporal.

## Pregunta
¿Como interactua el ABM con el modulo de habitat para decidir donde se
forman charcos y como afecta a la transmision de malaria?

## Conclusion
El ABM pregunta a HabitatQuery si en un nodo se forma charco. La respuesta
(P(charco), profundidad, area) se usa para determinar superficies de agua
temporales. El bucle se cierra con el modelo de transmision.

## Evidencia
- `notebooks/02_abm_loop.py` simula 10 nodos x 30 dias de consultas.
- Validado: 300 consultas, monotonico con lluvia.
