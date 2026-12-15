# explorer · STAKE-001

- **Fecha:** 2026-12-15
- **Veredicto:** ok

## Respuesta
NO existe ningún registro real de conversaciones con ONGs/asociaciones/programas de malaria en el workspace padre ni en mal-data-climate: ni entrevista realizada, acta, reunión, contacto identificado ni nota de campo. Lo único útil para STAKE-001 es preparatorio (guion + borrador de términos, ambos explícitamente «sin conversaciones») y material aspiracional de captación en el repo padre. No hay nombres de interlocutores que reutilizar; cualquier contacto habrá que construirlo de cero.

## Dónde está
- `mal-data-climate/docs/stakeholders/guion-entrevista.md:3-9,133,162-197` (2026-12-14, commit fff062a «docs(stakeholders): guion… (STAKE-001, sin conversaciones aun)»): guion borrador; §7 «vacío — sin conversaciones» y plantilla §10 con placeholder `YYYY-MM-DD — <organización>`, sin rellenar.
- `mal-data-climate/docs/stakeholders/terminos-comparticion-borrador.md:3-9,154` (2026-12-14): borrador no negociado con nadie; tabla de revisiones vacía.
- `mal-data-climate/harness/featureslist.json:731-744`: STAKE-001 sigue `blocked`; `blocked_reason` = «Requiere entrevistas con ONGs/asociaciones (trabajo externo, no automatizable)». Criterios 1 y 3 (guion, borrador) están cubiertos por los dos ficheros anteriores; el 2 solo en la columna «qué podemos darles» y el 4 (resultado de conversaciones) no.
- `docs/presentacion-10-minutos.md:22,26,204,229` y `docs/guion-presentacion-5-minutos-publico-general.md:201-205` (padre, 2026-10-17): aspiracional — «Buscamos una ONG o programa de malaria que aporte una zona piloto…»; no acredita contacto alguno.
- Falsos positivos descartados: ANFAIA en todo el repo = financiador/org GitHub/crédito (p.ej. `README.md:162`, `social-networks/*/linkedin-post.md`), y ANFAIA/En-Peu = transferencia de método (`mal-data-climate/references/01-estado-del-arte.md:20`), sin entrevista registrada; NMCP = nombre de AOI (`mal-commonlib/src/mal_commonlib/aois.yaml:17`) y fuente de datos pendiente (`docs/plans/in-process/inv-incidence-data-source.md:11-17`); «stakeholders/workshops» en `papers/` = literatura genérica; «contact» en `data/*/eml.xml` = metadatos de datasets; «entrevista de arranque» en `mal-data-climate/.opencode/agents/lider.md:19` = plantilla del harness.
- Evidencia de búsqueda: grep case-insensitive sobre `/home/cancelas/Proyectos/MalariaSentinel` con `stakeholder|ONG|NGO|entrevista|meeting|reunion|acta|ANFAIA|NMCP|contacto|workshop|programa de malaria` (+ variantes `conversacion|notas de campo|field notes|reunion con`); glob `**/*{stakeholder,ONG,NGO,entrevista,meeting,reunion,acta,ANFAIA,NMCP,contacto,workshop,…}*` → solo 2 hits (el guion y el paper En-Peu); revisados `docs/`, `papers/`, `.opencode/` (solo agentes/config), `agents/memory/runtime` (solo config+docker-compose, sin dump), `social-networks/` (vídeos/posts) y `agents/workspace/` de mal-data-climate; `doc search` y `rag search` devuelven como top hit la propia STAKE-001 blocked y papers, nada más.

## Riesgos y sorpresas
- No confundir el guion con la conversación: las líneas 3-9 del guion y el mensaje del commit fff062a dicen literalmente que ninguna conversación ha tenido lugar. STAKE-001 no puede avanzar a done sin trabajo externo real.
- `acta` sin límite de palabra genera falsos positivos masivos («exactamente»); filtrar con `\b` al repetir la búsqueda.
- ANFAIA ya figura como financiador, pero eso no es evidencia de validación externa con programas de malaria/ONGs de salud.

## Sin verificar
- Grafo Neo4j en vivo (vía memory_query): en disco no hay dump en `agents/memory/runtime`, solo configuración; no se consultó la BD externa.
- Canales fuera del repo (email, issues/discusiones de GitHub en remoto, mensajes de LinkedIn): no accesibles desde el workspace; si hubo contactos, no dejaron registro en ficheros.
- PDFs solo-imagen sin capa de texto: el glob por nombre no halló ninguno con patrón de conversación, pero no se hizo OCR.
