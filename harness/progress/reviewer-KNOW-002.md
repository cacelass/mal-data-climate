# reviewer · KNOW-002

- **Fecha:** 2026-12-15
- **Veredicto:** aprobado
- **Certeza:** 0.85

## Criterios (rúbrica R-1..R-6) — revisión ACOTADA KNOW-002 (sin suite completa ni gate, por instrucción; árbol compartido con agentes paralelos HYDRO-001/CLIMATE-014, no tocado)
R-1: cumplido — sources.json: los 9 topics de dominio (enso-predictibilidad, cadenas-markov-lluvia, chirps-era5, depresiones-habitat, malaria-habitat-anopheles, pooling-jerarquico, crps-skill, hindcast-walk-forward, filtro-particulas) tienen bloque know002 con ventana_meses=24, resultado y motivo; 3 con fuente (4 papers en disco: 2601.02050, 2604.26884, 2501.14829, 2610.16816) y 6 sin fuente con candidatas_descartadas motivadas (lista vacía en crps-skill/filtro-particulas con motivo "0 candidatas"). Criterio 2: barrido completo de sources.json → 0 fuentes en estado superada; las 2 de modelos-fundacionales (2305.14314 v1, 2504.12397 v5) corregidas a vigente con last_checked 2026-12-15 y motivo que explica la falsa marca por 429. Paper cripto 2610.01421: fichero ausente en disco y entrada marcada descartada con motivo. Criterio 4: updated=2026-12-15. Criterio 3 (búsqueda): rag search --file_type knowledge "ENSO predictability deep learning forecasts" → success=true, top hits del paper ENSO 2601.02050 (similarity hasta 0.72), verificado por el reviewer en esta sesión sin red.
R-2: cumplido — agents/tests/test_knowledge_tool.py: test_arxiv_429_falla_controlado_no_devuelve_lista_vacia (sin el guard HTTP!=200, arxiv_search devolvería [] y paper_status None en vez de KnowledgeError → pytest.raises falla) y test_refresh_respeta_fuente_descartada (sin el guard de estado descartada, refresh llamaría a paper_status mockeado y sobrescribiría estado a no_verificada → assert descartada falla). Ejecución: OMP_NUM_THREADS=1 uv run pytest agents/tests/test_knowledge_tool.py -q → 25 passed. No se ejecutó la reversión física: árbol compartido con trabajo paralelo, verificado por inspección del diff.
R-3: cumplido — el parche vive en agents/tools/knowledge_tool.py (dueño de arxiv_search/paper_status/refresh), tests en su suite, datos en docs/knowledge/papers/ + sources.json. Sin recurso nuevo ni segundo dueño.
R-4: cumplido — diff KNOW-002 acotado: knowledge_tool.py +14, test_knowledge_tool.py +48, sources.json (know002 + correcciones fundacionales + descarte cripto), 4 papers nuevos, 1 paper retirado (2610.01421.md, -1549). El resto del árbol (hydrology.py, docs INT-005, cost-ghana-v0.1.json, etc.) es trabajo paralelo ajeno, no atribuible a esta feature y no tocado por el reviewer.
R-5: cumplido — sin abstracción nueva: guard HTTP en métodos existentes y skip de fuentes descartadas en refresh; ninguna interfaz/clase añadida.
R-6: cumplido — grep de secretos/rutas absolutas sobre el diff KNOW-002: limpio; ruff check agents/tools/knowledge_tool.py agents/tests/test_knowledge_tool.py: All checks passed. (No se ejecutó secrets scan completo por el alcance acotado ordenado.)

## Bloqueantes
(ninguno)

## No bloqueante
- Criterio 3, mitad refresh --dry-run: NO re-ejecutado por el reviewer (arXiv en 429 en la sesión según lo declarado y verificación acotada sin red); la mitad de búsqueda sí re-verificada en vivo. La lógica de refresh queda cubierta por los tests ejecutados (25 passed).
- Cobertura somera declarada en los propios motivos know002 de malaria-habitat-anopheles, pooling-jerarquico, crps-skill, hindcast-walk-forward y filtro-particulas: exploración limitada por 429 persistente (1 query explorable / top6) en vez de pool top15 con ambas queries; el descarte se apoya en el dry-run previo al bloqueo. Declarado en sources.json, no oculto; se acepta como honesto pero reduce la certeza.
- Afirmación "6962 chunks" del índice no re-verificada; la búsqueda local funciona y devuelve el paper nuevo, que es lo que importa.
- Feature en estado pending en featureslist.json (el líder la abre al cerrar); este registro no la marca done.
