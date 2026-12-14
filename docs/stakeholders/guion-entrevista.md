# Guion de entrevista a partes interesadas — STAKE-001

> **BORRADOR — sin conversaciones realizadas a fecha de redacción**
>
> Este documento es el guion *previo* a las entrevistas. No contiene
> resultados, citas ni acuerdos: ninguna conversación con ONGs,
> asociaciones o programas ha tenido lugar todavía. La plantilla de
> registro del §10 está vacía a propósito y solo se rellena tras una
> conversación real.

## 1. Propósito y uso

Validar o refutar, con las organizaciones usuarias, las premisas del
sistema antes de fijar formato, resolución y horizonte de entrega.
Cada bloque de preguntas apunta a una premisa concreta (§2): si una
respuesta la contradice, se registra el cambio que motiva, no se
defiende la premisa.

Duración prevista de la entrevista: 45–60 minutos. Registrar solo con
permiso expreso del interlocutor; en caso contrario, notas tomadas
durante la conversación.

## 2. Premisas a validar o refutar

| # | Premisa | Fuente en el repo |
|---|---|---|
| P1 | El producto es la **probabilidad de activación** (agua persistente ≥ 7–14 días) de cada depresión del DEM, mes a mes, en trayectorias Monte Carlo de 24 meses. | `references/00-objetivo.md` §1 |
| P2 | Las ubicaciones de las depresiones son ~estáticas (las fija el DEM); lo dinámico es la **frecuencia de activación**. | `references/00-objetivo.md` §1; `docs/references/08-resolucion-espacial.md` |
| P3 | El sistema **no predice casos ni incidencia de malaria**: de hábitat a incidencia intervienen factores humanos que modela el ABM, no esta capa. | `references/00-objetivo.md` §1 («Qué NO es») |
| P4 | El sistema **no hace pronóstico meteorológico de corto plazo** (días–2 semanas) ni alertas tempranas. | `references/00-objetivo.md` §1 |
| P5 | El sistema **no predice charcas sub-píxel observadas**: modela *activación de depresiones*, no la charca métrica concreta. | `references/00-objetivo.md` §1; `references/02-eda.md` §3; `docs/references/08-resolucion-espacial.md` |
| P6 | A 12–24 meses el entregable es una **proyección condicional por escenarios**, no una predicción puntual; el skill decae con el horizonte y el año 2 tiende a climatología + tendencia. | `docs/references/09-enso-24m.md`; `references/01-estado-del-arte.md` §2 (AlMutairi et al. 2023) |
| P7 | La calidad se mide contra el baseline **climatología mensual + tendencia lineal** con un gate pre-registrado (S), por estación × bioma; un bioma que no supera el gate degrada a «solo climatología». El valor de S en Ghana aún no está calculado. | `references/00-objetivo.md` §2 y §4; `references/02-eda.md` §3 |
| P8 | La lluvia se conoce a ~5 km (CHIRPS) y la forma del terreno a 30 m (DEM), pero entre ambas escalas hay procesos que ningún producto ve; el DEM no dice si hay agua hoy. | `docs/references/08-resolucion-espacial.md` |
| P9 | La persistencia del agua exige un **balance hídrico** (evapotranspiración, infiltración, suelo); la racha de días de lluvia por sí sola no discrimina las depresiones. | `references/02-eda.md` §2.5; `docs/references/07-hidrologia.md` |
| P10 | El producto de entrega es la probabilidad por depresión × mes × miembro MC, agregada en mapa con escenario modal y bandas P10–P90, como capa `forcing_interannual` para el SDSS/ABM; derivados accionables: índice de prioridad de depresiones y «peor mes» en 24 meses. | `references/00-objetivo.md` §5 |
| P11 | El usuario primario previsto es un programa de eliminación (Ghana, primera AOI) para **planificación estacional e interanual** (larvicidas, equipos), no alertas de corto plazo. | `references/00-objetivo.md` §5 |
| P12 | La señal ENSO sobre la precipitación en Ghana es débil y dependiente de la estación (correlación regional ≈ −0,03 en el EDA); no debe prometerse un efecto ENSO fuerte. | `references/02-eda.md` §2.3 |

## 3. Apertura: límites declarados antes de preguntar

Leer literalmente y confirmar comprensión:

> «Este sistema predice probabilidad de que una depresión del terreno
> acumule agua persistente durante 7–14 días, mes a mes, en escenarios
> a 24 meses. No predice casos de malaria, no es un pronóstico del
> tiempo a días, y no localiza charcas concretas de metros. A 24 meses
> no hay una predicción única: hay escenarios con probabilidades, y en
> el segundo año la información adicional sobre la climatología puede
> ser pequeña.»

Pregunta de control: *«Con sus palabras, ¿qué cree que este sistema le
puede dar de útil y qué cree que no puede darle?»* Registrar la
reformulación del interlocutor tal cual; es la primera prueba de P3–P6.

## 4. Necesidades de información y decisiones

1. ¿Qué decisiones de planificación (compras, larvicida, equipos,
   calendarios) fijan hoy con información climática, y con qué
   antelación? ¿Qué cambia si la anticipación es estacional o
   interanual?
2. ¿Qué decisión concreta tomaría de forma distinta con una
   probabilidad de activación por depresión y mes? ¿Y cuál seguiría
   tomando igual?
3. ¿Qué información usan hoy para decidir dónde y cuándo intervenir?
   ¿Qué les falta y qué les sobra?
4. Si el sistema solo pudiera entregar **una** cosa, ¿cuál de estas
   elegiría: (a) mapa de probabilidad de activación, (b) ranking de
   prioridad de depresiones, (c) «peor mes» esperado en 24 meses,
   (d) escenario modal con bandas P10–P90? ¿Por qué?
5. ¿Qué ocurriría con su planificación si el segundo año apenas
   aportara información sobre la climatología histórica (P6)?

## 5. Horizonte temporal, resolución y formato

### Horizonte (valida P1, P4, P6)

1. ¿Su horizonte de decisión es de días, semanas, meses o años?
   ¿Qué decisiones quedan fuera si no hay alerta a 7–14 días?
2. ¿La persistencia «agua ≥ 7–14 días» es el criterio útil para
   ustedes, o necesitan otro umbral de duración?
3. ¿Con qué cadencia necesitarían recibir la actualización (mensual,
   estacional, única por ciclo)?

### Resolución espacial (valida P2, P5, P8)

4. ¿A qué unidad espacial toman la decisión: depresión concreta,
   localidad/comunidad, distrito, región? ¿Qué resolución tiene hoy
   esa unidad en sus datos?
5. Sabiendo que la lluvia se conoce a ~5 km y la forma del terreno a
   30 m (P8), ¿qué nivel de detalle espacial les es realmente útil:
   mapa por depresión, agregado por localidad o por distrito?
6. ¿Qué harían con un mapa que señala depresiones *potenciales* pero
   no confirma charcas observadas ni presencia de larvas (P5)?

### Formato (sin premisa previa: esto se descubre, no se valida)

7. ¿En qué formato trabajan de forma realista: PDF/mapa imprimible,
   tabla (CSV/Excel), Parquet, servicio/API, visor web? ¿Conectividad
   y equipos disponibles en campo?
8. Idioma(s) de entrega, tamaño máximo manejable e integración con
   sus sistemas actuales.

## 6. Confianza, incertidumbre y límites

1. **Probabilidades:** «70 % de probabilidad de activación el mes X»
   significa que, en 7 de cada 10 trayectorias comparables, la
   depresión se activa. ¿Se interpreta así en su equipo? ¿Cómo lo
   explicarían a un decisor no técnico?
2. **Bandas P10–P90 y escenario modal (P10):** ¿qué aportan a su
   decisión frente a un único valor? ¿O son ruido para ustedes?
3. **Degradación a climatología (P7):** si una zona no supera el gate
   de skill, el mapa mostraría solo climatología histórica, etiquetado
   como tal. ¿Aceptable, o preferirían que esa zona no apareciera?
4. **Skill decreciente (P6/P12):** ¿qué nivel de incertidumbre les
   hace descartar el producto para una decisión? ¿Qué evidencia
   (hindcast, validación con sus observaciones) necesitarían para
   confiar?
5. **Límites que invalidan el uso:** casos de malaria (P3), alerta
   meteorológica de corto plazo (P4) y charca exacta sub-píxel (P5)
   están fuera. Si alguna de esas tres cosas es imprescindible para
   ustedes, ¿el resto del producto sigue siendo útil o no?
6. ¿Qué uso *no* debería hacerse nunca de estas probabilidades en su
   programa (p. ej., sustituir vigilancia entomológica o epidemiológica)?

## 7. Qué piden ellos / qué podemos darles

Rellenar la primera columna **solo** con lo que el interlocutor pida
expresamente en la conversación. Nada en esta tabla se da por pedido.

| Qué piden ellos (a registrar en la entrevista) | Qué podemos darles, según lo documentado | Límite explícito |
|---|---|---|
| *(vacío — sin conversaciones)* | Probabilidad de activación por depresión × mes × miembro MC a 24 meses, escenario modal + bandas P10–P90, capa `forcing_interannual` (Parquet). | Proyección por escenarios, no predicción puntual (P6); skill por estación × bioma, gate aún sin calcular en Ghana (P7). |
| *(vacío)* | Índice de prioridad de depresiones (hotspots para larvicida) y «peor mes» en 24 meses. | Priorización sobre probabilidad modelada; no es inventario de criaderos confirmados (P5). |
| *(vacío)* | Contexto climático/hidrológico: estacionalidad, anomalías ENSO, persistencia estimada vía balance hídrico. | Sin calibrar con observaciones de campo en el repo (P9); ENSO débil en Ghana (P12). |
| *(vacío)* | Agregados por localidad/distrito/región si la decisión lo requiere. | La lluvia de entrada es ~5 km; no hay detalle de lluvia sub-celda (P8). |
| *(vacío)* | Formato a concretar en la entrevista (§5). | El Parquet `forcing_interannual` es un contrato técnico para el SDSS/ABM, no un formato de usuario final asumido (P10). |
| *(vacío)* | **No** predicción de incidencia de malaria. | Eso corresponde al ABM del Centinela con sus escenarios, no a esta capa (P3). |
| *(vacío)* | **No** alerta meteorológica a días ni pronóstico de cuándo lloverá. | Fuera de alcance (P4). |
| *(vacío)* | **No** localización exacta de charcas de metros ni confirmación de larvas. | Se modela activación de depresiones; charcas sub-píxel y bajo dosel no se observan (P5, P8). |

## 8. Datos que podrían aportar (sin compromiso)

1. ¿Disponen de observaciones útiles para validar: charcas o
   depresiones con agua persistente ≥ 7–14 días, fechas, visitas de
   campo, datos entomológicos? ¿Con qué resolución y cobertura?
2. ¿Qué restricciones tendría compartirlas (atribución, uso solo para
   validación, agregación mínima, embargo)? — Conecta con
   `terminos-comparticion-borrador.md`; no acordar nada en esta
   entrevista.

## 9. Cierre

1. Orden forzado: de todo lo hablado, ¿qué tres cosas son
   imprescindibles, cuáles serían deseables y cuáles sobran?
2. ¿Qué premisa de las que hemos compartido (§2) daría por falsa para
   su contexto?
3. ¿Quién más debería ver el producto antes de decidir formato?
4. Próximo paso propuesto (registrar sin comprometer): ¿segunda
   conversación, revisión de un ejemplo de salida, o ninguna?

## 10. Plantilla de registro por conversación

Copiar un bloque por conversación. Dejar en blanco lo no tratado.
Distinguir cita literal de interpretación propia.

```markdown
### Conversación YYYY-MM-DD — <organización>

- Fecha y hora:
- Organización y rol del interlocutor (sin datos personales innecesarios):
- Modalidad y duración:
- Permiso de registro: sí / no

#### Respuestas por bloque
- Apertura / reformulación de límites (§3):
- Necesidades y decisiones (§4):
- Horizonte (§5):
- Resolución espacial (§5):
- Formato (§5):
- Confianza e incertidumbre (§6):
- Límites aceptados o que invalidan el uso (§6):
- Datos que podrían aportar (§8):
- Cierre y prioridades (§9):

#### Premisas afectadas
- P_validada / P_refutada / P_sin_tratar (una línea por premisa):

#### Cambios que esto motiva
- En producto (resolución, formato, horizonte):
- En documentación o en el guion:
- En los términos de compartición:

#### Compromisos
- Ninguno adquirido en esta conversación: sí / no
- Seguimiento acordado (sin fechas inventadas):
```
