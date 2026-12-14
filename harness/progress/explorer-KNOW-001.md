# explorer · KNOW-001

- **Fecha:** 2026-12-14
- **Veredicto:** ok

## Respuesta
NO completable tal cual en este entorno; SI desbloqueable con 2 arreglos previos: (1) bug warnings=None que crashea el camino feliz de rag refresh via CLI/run(), (2) uv sync --extra rag (chromadb+markitdown ausentes, sin .rag-index). Ademas hay 2 huecos codigo-vs-criterio: el estado vigente/superada no se persiste en sources.json y from_objective no crea topics. DNS a export.arxiv.org resuelve; HTTP no probado.

## 1. Causa exacta del crash (arreglo: 1-6 lineas, riesgo bajo)
- AgentResult.warnings tipado list[str] con default [] en agents/core/base_agent.py:110, pero el dataclass no valida: AgentResult(warnings=None) se acepta (replicado sin red).
- RagAgent devuelve warnings=avisos or None en 5 sitios: agents/agents/rag_agent.py:137 index_urls, :236 search, :260 status, :293 evaluate, :383 refresh. En refresh: avisos solo se rellena si hay from_objective, superadas o errores (:340-376); dry-run limpio (sin errores, sin superadas, sin from_objective) => avisos=[] => warnings=None.
- BaseAgent.run() lo asume lista: agents/core/base_agent.py:258 warnings=len(result.warnings) => TypeError. Es bug del camino FELIZ: si falla la red, avisos no vacio y no crashea (pero success=false, ver abajo). redaction.py:111-113 si tolera None; unico consumidor intolerante (:258) mas cli.py:48 for-w-in-warnings en modo no-JSON.
- Por que la suite no lo ve: los tests llaman al metodo directo saltando run(), p.ej. agents/tests/test_knowledge_tool.py:267,279 RagAgent(...).refresh(...); ningun test assert warnings is None (grep=0), varios assert not/any sobre warnings compatibles con [].
- Arreglo minimo: 1 linea en base_agent.py:258 len(result.warnings or []) — pero deja cli.py:48 crasheando en no-JSON y JSON warnings=null. Recomendado: normalizar en run() tras redactar (~2 lineas, protege a todo agente) y/o quitar los 5 'or None' en rag_agent (6 lineas, 2 ficheros). Riesgo bajo.
- Ojo success en refresh (rag_agent.py:378): dry-run con errores y sin nuevos/superadas => success=false aun arreglado el crash. Criterio 1 exige red arXiv funcional y sin errores en los topics corridos.

## 2. Estado real
- docs/knowledge/sources.json EXISTE: updated 2026-08-11, 44 topics genericos ML, 11 fuentes todas status=activa, last_checked 2026-08-08/11 (hoy 2026-12-14, ~4 meses). Sin menciones ENSO/malaria/markov/clima (grep=0).
- docs/knowledge/papers/ NO EXISTE (se crea sola en run real, agents/tools/knowledge_tool.py:~300 mkdir parents). Corpus md actual: 77 ficheros sin papers.
- RAG NO operativo: import chromadb y markitdown fallan (ModuleNotFoundError), .rag-index ausente, RagTool.available()=False, status={available:False, mismatch: 'chromadb no disponible. Instala: uv sync --extra rag'} (agents/tools/rag_tool.py:264,273). uv.lock ya contiene chromadb/markitdown: sync solo instala en venv. Backlog ya lo dice: harness/featureslist.json:152-154 blocked 'extra rag no instalado'. search --file_type knowledge imposible hasta instalar+indexar (si funcionaria: _documentos incluye docs/knowledge/**/*.md y _file_type=knowledge, rag_tool.py:85,619).
- references/00-objetivo.md EXISTE (SCOPE-001 done en featureslist.json) pero sus topics NO estan en sources.json; from_objective solo mete 1200 chars en el informe y avisa que el lider derive topics (rag_agent.py docstring :296-320) — no los escribe.
- Red: /etc/resolv.conf stub systemd-resolved presente; getent hosts export.arxiv.org resuelve (Fastly 151.101.x); env solo NO_PROXY, sin HTTP(S)_PROXY. HTTP egress NO probado por instruccion.
- Hueco criterio 2: knowledge_tool.py:247-259 marca superada/al_dia solo en el estado local del informe; al persistir (:322-328) solo escribe last_checked+updated y anade fuentes nuevas status=nueva. Las 11 activas seguirian 'activa' en el JSON: criterio 2 literal exige parche (persistir status/version) o registrar el informe motivos via harness record.
- Hueco fecha (criterio 6): solo el run NO-dry-run actualiza updated/last_checked y llama save_sources. Dry-run no toca nada.
- current.md ahora es BM-001 in_progress: KNOW-001 requiere start secuencial del lider.

## 3. Veredicto y orden minimo
Veredicto: NO hoy; SI tras (a) fix warnings + (b) uv sync --extra rag; luego viable si HTTP a arXiv funciona.
Orden: 0) fix warnings (+test a nivel run() no metodo directo). 1) uv sync --extra rag; rag index (make index-rag) y comprobar rag status + search --file_type knowledge sobre los 77 md. 2) rag refresh --dry-run (55 llamadas: 44 queries + 11 paper_status, timeout 20s c/u knowledge_tool.py) revisar informe. 3) Derivar topics de 00-objetivo.md, anadirlos a sources.json (decision lider/humano), repetir dry-run --topics. 4) Decidir parche persistencia status o registro del informe. 5) refresh real: descarga papers/<topic>/<id>.md (solo 1a query/topic, max 3, ultimos 6 meses; HTML arXiv o PDF+markitdown; sin chroma el reindex devuelve error dict rag_tool.py:737 y counts None). 6) Verificar search knowledge con papers, fechas actualizadas, ./init.sh ENTORNO LISTO.

## Riesgos y sorpresas
- Fix de 1 linea en :258 deja vivo cli.py:48 (no-JSON). Tests directos en verde no prueban la CLI: anadir test con run().
- Sin red el dry-run tarda (55 timeouts secuenciales) y da success=false; DNS ok no garantiza egress HTTP ni a PyPI para el sync del paso 1. Primer index puede necesitar descargar embedder ONNX (sin verificar).
- refresh real escribe sources.json y papers/ y reindexa: no correrlo como 'prueba' sin quererlo.

## Sin verificar
- Egress HTTP a export.arxiv.org/PyPI (solo DNS, por instruccion sin descargar).
- ./init.sh ENTORNO LISTO (no ejecutado: explorer solo lectura, correria tests/cache).
- Que arXiv devuelva superadas/candidatos concretos y exito de uv sync --extra rag en este venv.
- Crash replicado solo a nivel dataclass+len(:258); no se ejecuto el refresh real (red+escritura audit) — ruta trazada en codigo y crash reportado por el lider.
