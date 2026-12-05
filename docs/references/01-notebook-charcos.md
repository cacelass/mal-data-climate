# Notebook 01: Charcos y habitat (NB-001)

> Hallazgo: HabitatQuery predice P(charco) por nodo con trazabilidad.

## Pregunta
¿Se puede predecir formacion de charcos en nodos del ABM usando datos de
depresion, lluvia antecedente y superficie de agua?

## Conclusion
Si. El contrato de consulta de habitat (HAB-001) proporciona P(charco),
profundidad, area y duracion por nodo. La validacion con datos reales
requiere mapear nodos ABM a depresiones DEM.

## Evidencia
- `notebooks/01_charcos.py` ejecuta HabitatQuery para 5 nodos con lluvia variada.
- Validado: `P(charco)` monotono creciente con lluvia.
