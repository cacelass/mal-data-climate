# Notebook 00: Exploracion de datos (NB-001)

> Hallazgo: inventario de datos para Ghana.

## Pregunta
¿Que datos estan disponibles para Ghana y como se distribuyen?

## Conclusion
Chirps diario/semanal cubre 2000-presente con resolucion 0.05 grados.
ERA5 ofrece vientos 6h y temperatura. GSW proporciona superficie de agua.
Datos de 30m (Landsat/Sentinel) tienen coste prohibitivo para cobertura
continental (> 10 GB).

## Evidencia
- `notebooks/00_datos.py` ejecuta sobre manifest.json y reporta por dataset.
- Validado: `python notebooks/00_datos.py`
