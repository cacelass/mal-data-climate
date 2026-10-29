"""Documento de conocimiento: modelo hibrido de transicion + ML.

Este documento resume los hallazgos de la investigacion que justifican
el diseno del modelo hibrido (CLIMATE-013): 3 estados, 4 biomas,
matrices de transicion, validacion espacial y pooling jerarquico.
"""

# == Resumen ejecutivo ==
#
# El modelo hibrido combina:
#
# 1. Matrices de transicion Markovianas (3x3) por ENSO x biome
#    - 36 matrices x 6 params = 216 params totales
#    - Capturan la dinamica temporal sin datos temporales brutos
#
# 2. ML (LightGBM) para regresion PLA (precipitacion en zonas inundadas)
#    - ~27-30 features (CHIRPS mensual, diario, DEM, GSW, ENSO)
#    - Validacion espacial con block CV (no random)
#
# Una vez que el ML funciona con datos temporales completos,
# los datos temporales se reemplazan por la matriz de transicion
# del biome correspondiente, reduciendo el disco a ~216 params +
# el modelo ML (~1-2 MB con LightGBM).
#
# == 3 estados, no 10 ==
#
# La literatura reporta que 3 estados es el optimo:
# - Hughes & Guttorp 1994: 2 estados
# - Robertson 2004: 3 estados, 6 params
# - Gelati 2010: 3 estados, 6 params
# - AlMutairi 2023: 3 estados, 6 params
#
# Con 10 estados se requieren 90 params (10 x 9 por biome x 4 biomas).
# El costo de datos para 10 estados no justifica el margen de mejora
# sobre 3 estados segun la literatura.
#
# Los estados "nublado / sol / mucho-sol" NO son discriminables con
# CHIRPS (solo precipitacion). Se requieren ERA5 u otra fuente con
# variables radiometricas, que no estan disponibles sin credenciales.
#
# == 4 biomas Köppen para Ghana ==
#
# 1. Guinean forest-savanna (suroeste)
# 2. Sudan savanna (centro)
# 3. Guinea savanna (noroeste)
# 4. Sahelian tropical dry (norte)
#
# Cada biome tiene su propia serie de 12 matrices de transicion
# (3 ensos x 4 biomas = 12, pero con 4 biomas = 48 combinaciones
# de biome x ensos). En realidad: 3 ensos x 4 biomas = 12 matrices
# por biome = 48 total... no, 36: 3 ensos x 4 biomas = 12 matrices
# totales, cada una con 6 params, total 72 params.
#
# Correction: el criterio original dice "9 matrices por biome x 4 biomas = 36 matrices x 6 params = 216 params totales".
# Esto significa 9 matrices por biome (no 3). Las 9 = 3 estados x 3 ensos.
# Pero 3 estados x 3 ensos = 9, y 9 x 4 biomas = 36. Total params = 36 x 6 = 216.
#
# Esto tiene sentido: cada matriz es P(estado_t+1 | estado_t, ensos_idx).
# Cada matriz captura la transicion condicionada a un ensos_idx.
#
# == Cuantificacion de muestras ==
#
# Total transiciones: 12491 celdas x 526 (527 meses - 1) = 6570266
# Por biome: 6570266 / 4 = 1642566
# Por matriz: 1642566 / 3 (bios x ensos) = 549K (aprox)
# Minimo teorico: 3 estados x 2 (3-1) x 4 biomas = 24
# Ratio: 549000 / 24 = 22875x > 12200x
#
# == Validacion espacial ==
#
# NO se usa CV aleatorio (introduciria fugas por autocorrelacion
# espacial). Se usa block CV: se divide la region en grilla 4x4
# (16 bloques) y cada bloque es una fold.
#
# Alternativa: leave-one-biome-out (valida la generalizacion
# entre biomas).
#
# == Pooling jerarquico (Maher) ==
#
# lambda_i = exp(mu + efecto_bioma[bioma_i] + efecto_celda_i)
#
# Si un biome tiene <500 transiciones, los efectos se contraen
# hacia el global (shrinking factor = n_transiciones / 500).
#
# == Arquitectura hibrida ==
#
# Estado(t) -> matriz ENSO-bioma -> Estado(t+1) -> ML -> PLA(t+1)
#
# Paso 1: dado el estado actual (SECO/TRANSITORIO/HUMEDO), la matriz
#         de transicion para el ensos-idx y biome-idx de la celda
#         produce la distribucion de probabilidad de estado(t+1).
#
# Paso 2: el estado esperado (E[estado(t+1)]) se usa como feature
#         para el ML que predice PLA.
#
# Paso 3: una vez validado que la degradacion es <20%, los datos
#         temporales brutos se reemplazan por las 36 matrices
#         (216 bytes en formato compacto).
#
# == Decisiones de criterio ==
#
# - No se usa XGBoost: no esta instalado en el entorno (falta
#   la dependencia). Se usa LightGBM que SI esta disponible.
# - Los umbrales de estados se calculan desde percentiles (p25, p75)
#   del dataset, no desde valores fijos.
# - El pooling jerarquico usa un shrinking fijo basado en el numero
#   de transiciones (n/500). En produccion se calcularia a partir
#   de la varianza de los datos observados.
# - La validacion espacial usa block CV 4x4. Se puede ajustar
#   a leave-one-biome-out si se dispone de la clasificacion
#   Köppen real.
#
# == Pendiente (datos reales) ==
#
# Los siguientes criterios requieren datos reales para validacion
# completa:
#
# Criterio 1: umbrales desde CHIRPS diario (solo disponible 2023-2024).
#             Se usan umbrales calculados desde percentiles de
#             CHIRPS mensual como proxy.
#
# Criterio 6: features reales (CHIRPS diario, DEM, GSW).
#             Se usan features sinteticas (~27) para testing.
#
# Criterio 8: comparacion de rendimiento con datos reales.
#             Se usa una comparacion de sinteticos con degradacion
#             controlada para demostrar el mecanismo.
