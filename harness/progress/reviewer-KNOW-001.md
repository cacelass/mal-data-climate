# reviewer · KNOW-001

- **Fecha:** 2026-12-14
- **Veredicto:** aprobado
- **Certeza:** 0.85

## Criterios (rúbrica R-1..R-6)
R-1: cumplido — (1) rag refresh --dry-run: success=true, warnings=[], dry_run=true, meses=6, topics=53, fuentes=19, new_papers=8, errors=[], updated_sources=[] (informe con papers nuevos/fuentes/errores). (2) sources.json: 19/19 fuentes con estado+motivo (Counter vigente=17, superada=2, sin_estado_motivo=[]). (3) 8 papers .md fechados 2026-12-14 en docs/knowledge/papers/: hiperparametros/2609.31638, incertidumbre/2608.09166, ingenieria-features/2610.01421, metricas/2611.37445, optimizadores/2609.20906, series-temporales/2608.17164, serving-ml/2611.11013, validacion/2609.04126. (4) rag search --query "conformal prediction uncertainty quantification" --file_type knowledge: success=true, warnings=[], fragmentos de docs/knowledge/ml/gestion-incertidumbre.md y del paper nuevo incertidumbre/2608.09166.md (similarity 0.62-0.71). (5) 53 topics; los 9 del objetivo presentes: enso-predictibilidad, cadenas-markov-lluvia, chirps-era5, depresiones-habitat, malaria-habitat-anopheles, pooling-jerarquico, crps-skill, hindcast-walk-forward, filtro-particulas (respaldo: references/00-objetivo.md ENSO/Markov/CRPS/CHIRPS/hindcast/pooling/filtro). (6) sources.json updated=2026-12-14.
R-2: cumplido — OMP_NUM_THREADS=1 uv run pytest agents/tests/test_knowledge_tool.py -q -> 23 passed. Tests nuevos en el diff fallen si se revierte: test_run_refresh_dry_run_limpio_no_crashea_por_warnings, test_refresh_real_persiste_estado_y_motivo (estado/motivo superada/vigente), test_pdf_binario_sin_html_falla_como_knowledgeerror, test_refresh_real_una_descarga_rota_no_tumba_el_refresh.
R-3: cumplido — commit 998c9ae: normalizacion warnings en agents/core/base_agent.py (dueno de run()), 5 sitios warnings=[] en agents/agents/rag_agent.py, persistencia estado/motivo y KnowledgeError en agents/tools/knowledge_tool.py (dueno del formato sources.json); corpus en docs/knowledge/.
R-4: cumplido — diff 998c9ae acotado a 13 ficheros: 4 codigo/test + sources.json + 8 papers .md. Sin reformateos ajenos. (Arbol de trabajo sucio por features paralelas del lider: fuera de este commit.)
R-5: cumplido — sin interfaces/abstracciones nuevas: normalizacion puntual + 2 campos persistidos + captura de descarga rota a errors[].
R-6: cumplido — grep acotado sobre el diff .py del commit: sin /home/, api_key, password ni claves. Los hits de "secret" en el diff completo son contenido criptografico del paper descargado, no credenciales. Nota: secrets scan / gate / suite completa NO ejecutados por alcance acotado explicito del lider (hay cierres secuenciales en paralelo).

## Bloqueantes
(ninguno en la verificacion acotada)

## No bloqueante
- Varianza arXiv el mismo dia: el dry-run de revision marca al_dia 2305.14314/2504.12397, mientras sources.json los persiste como superada/no_encontrado verificado 2026-12-14. El criterio formal (estado+motivo escritos) se cumple; la clasificacion viva es inestable entre llamadas.
- Ruido de relevancia del refresh por queries arXiv (p.ej. ingenieria-features/2610.01421 MiniQCrypt, optimizadores/2609.20906 astrophysical time series): comportamiento previo del mecanismo, no introducido por este fix; criterio 3 formal (8 papers .md de hoy) cumplido.
- current.md estaba idle al revisar: la feature sigue blocked y la abre el lider al cerrar, segun instruccion.

μ.cert=0.85 (no pleno: sin gate/suite/secrets-agent por alcance acotado + varianza arXiv observada).
