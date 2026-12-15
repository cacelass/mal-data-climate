"""
Tests del mantenimiento del corpus de conocimiento (`knowledge_tool` + `rag refresh`).

Cierran el contrato de `rag refresh`: leer `docs/knowledge/sources.json`,
verificar cada fuente contra arXiv (¿versión más reciente?), detectar papers
nuevos y — solo sin `--dry-run` — descargarlos a `docs/knowledge/papers/`,
actualizar el registro y reindexar. La red y el descargador se simulan: lo que
se testea es la lógica, no arXiv.
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from agents.tools.knowledge_tool import KnowledgeTool
from agents.tools.rag_tool import _file_type

_ATOM = """<?xml version="1.0" encoding="UTF-8"?>
<feed xmlns="http://www.w3.org/2005/Atom">
  <entry>
    <id>http://arxiv.org/abs/1412.6980v9</id>
    <title>Adam: A Method for Stochastic Optimization</title>
    <summary>We introduce Adam, an algorithm for first-order gradient-based optimization.</summary>
    <published>2014-12-22T00:00:00Z</published>
    <updated>2024-01-18T00:00:00Z</updated>
    <author><name>Diederik P. Kingma</name></author>
  </entry>
</feed>
"""


def _fuentes(tmp_path: Path, version: int = 3) -> dict:
    data = {
        "version": 1,
        "updated": "2026-01-01",
        "topics": [
            {
                "topic": "optimizadores",
                "queries": ["adam optimizer"],
                "sources": [
                    {"arxiv_id": "1412.6980", "title": "Adam", "version": version, "status": "activa", "last_checked": "2026-01-01"},
                ],
            }
        ],
    }
    (tmp_path / "docs" / "knowledge").mkdir(parents=True, exist_ok=True)
    (tmp_path / "docs" / "knowledge" / "sources.json").write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
    return data


def _paper(arxiv_id: str, version: int = 1, publicado: str = "2026-08-01") -> dict:
    return {
        "arxiv_id": arxiv_id,
        "version": version,
        "title": "Paper nuevo",
        "abstract": "resumen",
        "published": publicado + "T00:00:00Z",
        "updated": publicado + "T00:00:00Z",
        "url": f"http://arxiv.org/abs/{arxiv_id}v{version}",
        "authors": [],
    }


# -- parsing Atom ---------------------------------------------------------------
def test_parsea_atom_y_extrae_id_y_version():
    papers = KnowledgeTool._parse_atom(_ATOM)
    assert len(papers) == 1
    assert papers[0]["arxiv_id"] == "1412.6980"
    assert papers[0]["version"] == 9
    assert papers[0]["title"].startswith("Adam")
    assert papers[0]["published"].startswith("2014")


def test_atom_roto_no_revienta():
    assert KnowledgeTool._parse_atom("<no es xml") == []


# -- registro de fuentes --------------------------------------------------------
def test_carga_y_guarda_el_registro(tmp_path):
    _fuentes(tmp_path)
    data = KnowledgeTool.load_sources(tmp_path)
    assert data is not None and data["topics"][0]["topic"] == "optimizadores"


def test_registro_ausente_o_corrupto_devuelve_none(tmp_path):
    assert KnowledgeTool.load_sources(tmp_path) is None
    (tmp_path / "docs" / "knowledge").mkdir(parents=True)
    (tmp_path / "docs" / "knowledge" / "sources.json").write_text("{no json", encoding="utf-8")
    assert KnowledgeTool.load_sources(tmp_path) is None


def test_sin_registro_refresh_no_hace_nada(tmp_path):
    informe = KnowledgeTool.refresh(tmp_path, dry_run=True)
    assert "error" in informe


def test_el_fichero_sanea_ids_con_barra():
    assert KnowledgeTool._nombre_fichero("cs/0211133") == "cs-0211133.md"


# -- descarga a markdown -------------------------------------------------------
def test_prefiere_el_html_de_arxiv_cuando_existe(tmp_path, monkeypatch):
    monkeypatch.setattr(KnowledgeTool, "_html_disponible", lambda arxiv_id: True)
    monkeypatch.setattr(
        KnowledgeTool,
        "_fetch",
        lambda arxiv_id, base: b"<html><body><h1>Titulo</h1><p>Cuerpo del paper.</p></body></html>",
    )
    md = KnowledgeTool.fetch_paper_markdown("9999.0001")
    assert "Cuerpo del paper" in md
    assert "<html" not in md, "el HTML se convierte a texto, no se guarda crudo"


def test_cae_al_pdf_con_markitdown_si_no_hay_html(tmp_path, monkeypatch):
    monkeypatch.setattr(KnowledgeTool, "_html_disponible", lambda arxiv_id: False)
    monkeypatch.setattr(KnowledgeTool, "_fetch", lambda arxiv_id, base: b"%PDF-1.4 fake")
    monkeypatch.setattr(KnowledgeTool, "_pdf_a_markdown", lambda pdf: "# Paper\ncontenido")
    md = KnowledgeTool.fetch_paper_markdown("9999.0001")
    assert md == "# Paper\ncontenido"


def test_sin_html_y_sin_markitdown_falla_con_instruccion(tmp_path, monkeypatch):
    monkeypatch.setattr(KnowledgeTool, "_html_disponible", lambda arxiv_id: False)
    monkeypatch.setattr(KnowledgeTool, "_fetch", lambda arxiv_id, base: b"%PDF-1.4 fake")
    monkeypatch.setattr(KnowledgeTool, "_pdf_a_markdown", lambda pdf: (_ for _ in ()).throw(KnowledgeError("markitdown no instalado")))
    from agents.tools.knowledge_tool import KnowledgeError

    with pytest.raises(KnowledgeError):
        KnowledgeTool.fetch_paper_markdown("9999.0001")


# -- refresh en seco (no escribe nada) -----------------------------------------
def test_dry_run_informa_sin_tocar_nada(tmp_path, monkeypatch):
    _fuentes(tmp_path, version=3)
    monkeypatch.setattr(
        KnowledgeTool,
        "paper_status",
        lambda arxiv_id, **kw: _paper("1412.6980", version=9, publicado="2022-01-01"),
    )
    monkeypatch.setattr(
        KnowledgeTool,
        "arxiv_search",
        lambda query, **kw: [_paper("9999.0001", version=1, publicado="2026-08-01")],
    )

    informe = KnowledgeTool.refresh(tmp_path, dry_run=True)

    assert informe["dry_run"] is True
    assert len(informe["updated_sources"]) == 1, "la fuente 1412.6980 tiene v9 > v3"
    assert informe["updated_sources"][0]["desde"] == 3
    assert informe["updated_sources"][0]["hasta"] == 9
    assert len(informe["new_papers"]) == 1
    assert informe["new_papers"][0]["arxiv_id"] == "9999.0001"
    assert informe["errors"] == []
    # no se ha escrito nada
    assert not (tmp_path / "docs" / "knowledge" / "papers").exists()
    guardado = json.loads((tmp_path / "docs" / "knowledge" / "sources.json").read_text(encoding="utf-8"))
    assert guardado["topics"][0]["sources"][0]["version"] == 3


def test_dry_run_marca_superada_cuando_hay_version_nueva(tmp_path, monkeypatch):
    _fuentes(tmp_path, version=3)
    monkeypatch.setattr(KnowledgeTool, "paper_status", lambda *a, **kw: _paper("1412.6980", version=9))
    monkeypatch.setattr(KnowledgeTool, "arxiv_search", lambda *a, **kw: [])
    informe = KnowledgeTool.refresh(tmp_path, dry_run=True)
    assert informe["topics"][0]["sources"][0]["status"] == "superada"
    assert informe["topics"][0]["sources"][0]["version_nueva"] == 9


def test_dry_run_respeta_el_filtro_de_topics(tmp_path, monkeypatch):
    _fuentes(tmp_path)
    monkeypatch.setattr(KnowledgeTool, "paper_status", lambda *a, **kw: _paper("1412.6980", version=9))
    monkeypatch.setattr(KnowledgeTool, "arxiv_search", lambda *a, **kw: [_paper("9999.0001")])
    informe = KnowledgeTool.refresh(tmp_path, dry_run=True, topics=["otro"])
    assert informe["topics"] == []
    assert informe["new_papers"] == []


# -- refresh real (escribe y reindexa) -----------------------------------------
def test_refresh_descarga_actualiza_y_reindexa(tmp_path, monkeypatch):
    _fuentes(tmp_path)
    monkeypatch.setattr(KnowledgeTool, "paper_status", lambda *a, **kw: _paper("1412.6980", version=3))
    monkeypatch.setattr(
        KnowledgeTool,
        "arxiv_search",
        lambda query, **kw: [_paper("9999.0001", publicado="2026-08-01")],
    )
    monkeypatch.setattr(KnowledgeTool, "fetch_paper_markdown", lambda arxiv_id: f"# {arxiv_id}\ncontenido")
    monkeypatch.setattr(
        "agents.tools.knowledge_tool.RagTool.index_project",
        lambda root: {"total_chunks": 5, "new_chunks": 1},
    )

    informe = KnowledgeTool.refresh(tmp_path, dry_run=False)

    ruta = tmp_path / "docs" / "knowledge" / "papers" / "optimizadores" / "9999.0001.md"
    assert ruta.exists(), "el paper nuevo se descarga a docs/knowledge/papers/"
    assert "contenido" in ruta.read_text(encoding="utf-8")
    assert len(informe["downloads"]) == 1
    assert informe["reindex"]["total_chunks"] == 5

    guardado = json.loads((tmp_path / "docs" / "knowledge" / "sources.json").read_text(encoding="utf-8"))
    ids = [s["arxiv_id"] for s in guardado["topics"][0]["sources"]]
    assert "9999.0001" in ids, "el nuevo paper entra en el registro"
    assert guardado["topics"][0]["sources"][0]["last_checked"].startswith("2026")


def test_refresh_sin_red_falla_de_forma_controlada(tmp_path, monkeypatch):
    _fuentes(tmp_path)
    monkeypatch.setattr(KnowledgeTool, "paper_status", lambda *a, **kw: (_ for _ in ()).throw(RuntimeError("sin red")))
    monkeypatch.setattr(KnowledgeTool, "arxiv_search", lambda *a, **kw: (_ for _ in ()).throw(RuntimeError("sin red")))
    informe = KnowledgeTool.refresh(tmp_path, dry_run=True)
    assert informe["errors"], "los fallos de red se reportan, no se tragan"
    assert informe["topics"][0]["sources"][0]["error"]


# -- el corpus se etiqueta como knowledge en el RAG ----------------------------
def test_el_corpus_se_clasifica_como_knowledge():
    assert _file_type("docs/knowledge/matematicas/probabilidad.md") == "knowledge"
    assert _file_type("docs/knowledge/papers/optimizadores/1412.6980.md") == "knowledge"
    assert _file_type("README.md") == "doc"


def test_refresh_con_topics_como_string_se_normaliza(context, monkeypatch):
    """Desde la CLI los topics llegan como texto 'a,b'; la acción los separa."""
    _fuentes(context.root)
    monkeypatch.setattr(KnowledgeTool, "paper_status", lambda *a, **kw: _paper("1412.6980", version=3))
    monkeypatch.setattr(KnowledgeTool, "arxiv_search", lambda *a, **kw: [])
    informe = KnowledgeTool.refresh(context.root, dry_run=True, topics="optimizadores")
    assert [t["topic"] for t in informe["topics"]] == ["optimizadores"]


def test_la_accion_refresh_del_agente_expone_dry_run(context):
    from agents.agents.rag_agent import RagAgent

    agente = RagAgent(context=context)
    assert "refresh" in agente.actions()
    assert any("papers" in a for a in agente.action_aliases()["refresh"])


def _registro_sin_fuentes(tmp_path: Path) -> None:
    (tmp_path / "docs" / "knowledge").mkdir(parents=True, exist_ok=True)
    (tmp_path / "docs" / "knowledge" / "sources.json").write_text(
        json.dumps(
            {
                "version": 1,
                "updated": "2026-01-01",
                "topics": [{"topic": "optimizadores", "queries": ["adam optimizer"], "sources": []}],
            }
        ),
        encoding="utf-8",
    )


# -- refresh --from-objective (el corpus sigue al objetivo de SCOPE-001) ------
def test_refresh_from_objective_incluye_el_objetivo(context, monkeypatch):
    _registro_sin_fuentes(context.root)
    (context.root / "references").mkdir(exist_ok=True)
    (context.root / "references" / "00-objetivo.md").write_text("# Objetivo\n\nPregunta: ¿qué tratamiento reduce el churn?\n", encoding="utf-8")
    monkeypatch.setattr(KnowledgeTool, "arxiv_search", lambda *a, **kw: [])

    from agents.agents.rag_agent import RagAgent

    resultado = RagAgent(context=context).refresh(dry_run=True, from_objective=True)
    assert resultado.data.get("objective")
    assert "Pregunta: ¿qué tratamiento" in resultado.data["objective"]
    assert any("Objetivo" in w for w in resultado.warnings)


def test_refresh_from_objective_sin_objetivo_avisa(context, monkeypatch):
    _registro_sin_fuentes(context.root)
    monkeypatch.setattr(KnowledgeTool, "arxiv_search", lambda *a, **kw: [])

    from agents.agents.rag_agent import RagAgent

    resultado = RagAgent(context=context).refresh(dry_run=True, from_objective=True)
    assert any("SCOPE-001" in w for w in resultado.warnings)


def test_run_refresh_dry_run_limpio_no_crashea_por_warnings(context, monkeypatch):
    """`run()` es el camino de la CLI: refresh limpio ⇒ avisos=[].

    Antes RagAgent devolvía `warnings=None` en ese camino feliz y
    `BaseAgent.run()` reventaba en `len(result.warnings)`.
    """
    _registro_sin_fuentes(context.root)
    monkeypatch.setattr(KnowledgeTool, "arxiv_search", lambda *a, **kw: [])

    from agents.agents.rag_agent import RagAgent

    resultado = RagAgent(context=context).run("refresh", dry_run=True)
    assert resultado.success
    assert resultado.warnings == []


def test_refresh_real_persiste_estado_y_motivo(tmp_path, monkeypatch):
    """El refresh sin dry-run escribe `estado`/`motivo` por fuente en el JSON.

    Antes solo persistía `last_checked`: la clasificación vigente/superada
    vivía solo en el informe y se perdía al guardar el registro.
    """
    _fuentes(tmp_path, version=3)
    ruta = tmp_path / "docs" / "knowledge" / "sources.json"
    data = json.loads(ruta.read_text(encoding="utf-8"))
    data["topics"][0]["sources"].append(
        {"arxiv_id": "9999.0002", "title": "Otra", "version": 1, "status": "activa", "last_checked": "2026-01-01"}
    )
    ruta.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
    monkeypatch.setattr(
        KnowledgeTool,
        "paper_status",
        lambda arxiv_id, **kw: _paper(arxiv_id, version=9) if arxiv_id == "1412.6980" else _paper(arxiv_id, version=1),
    )
    monkeypatch.setattr(KnowledgeTool, "arxiv_search", lambda *a, **kw: [])
    monkeypatch.setattr(
        "agents.tools.knowledge_tool.RagTool.index_project",
        lambda root: {"total_chunks": 5, "new_chunks": 1},
    )

    KnowledgeTool.refresh(tmp_path, dry_run=False)

    guardado = json.loads(ruta.read_text(encoding="utf-8"))
    por_id = {s["arxiv_id"]: s for s in guardado["topics"][0]["sources"]}
    assert por_id["1412.6980"]["estado"] == "superada"
    assert "v9" in por_id["1412.6980"]["motivo"]
    assert por_id["9999.0002"]["estado"] == "vigente"
    assert "sin versión más reciente" in por_id["9999.0002"]["motivo"]
    assert guardado["updated"] == por_id["1412.6980"]["last_checked"]


def test_pdf_binario_sin_html_falla_como_knowledgeerror(monkeypatch):
    """RestTool decodifica UTF-8 estricto: un PDF binario no debe propagar
    `UnicodeDecodeError` crudo, sino el `KnowledgeError` del contrato."""
    from agents.tools.knowledge_tool import KnowledgeError

    monkeypatch.setattr(KnowledgeTool, "_html_disponible", lambda arxiv_id: False)
    monkeypatch.setattr(
        KnowledgeTool,
        "_fetch",
        lambda arxiv_id, base: (_ for _ in ()).throw(UnicodeDecodeError("utf-8", b"\xb5", 11, 12, "invalid start byte")),
    )
    with pytest.raises(KnowledgeError):
        KnowledgeTool.fetch_paper_markdown("9999.0001")


def test_refresh_real_una_descarga_rota_no_tumba_el_refresh(tmp_path, monkeypatch):
    """Si un paper falla al descargar, el error va al informe y el resto
    del refresh (persistencia incluida) sigue."""
    _fuentes(tmp_path)
    monkeypatch.setattr(KnowledgeTool, "paper_status", lambda *a, **kw: _paper("1412.6980", version=3))
    monkeypatch.setattr(KnowledgeTool, "arxiv_search", lambda *a, **kw: [_paper("9999.0001")])
    monkeypatch.setattr(
        KnowledgeTool,
        "fetch_paper_markdown",
        lambda arxiv_id: (_ for _ in ()).throw(RuntimeError("boom")),
    )
    monkeypatch.setattr(
        "agents.tools.knowledge_tool.RagTool.index_project",
        lambda root: {"total_chunks": 5, "new_chunks": 1},
    )

    informe = KnowledgeTool.refresh(tmp_path, dry_run=False)

    assert any("descarga 9999.0001" in e for e in informe["errors"])
    guardado = json.loads((tmp_path / "docs" / "knowledge" / "sources.json").read_text(encoding="utf-8"))
    assert guardado["topics"][0]["sources"][0]["estado"] == "vigente"


# -- KNOW-002: 429 no es "sin resultados"; lo descartado no resucita -------------
def test_arxiv_429_falla_controlado_no_devuelve_lista_vacia(monkeypatch):
    """Un 429 de la API trae cuerpo vacío; parsearlo como [] hacía creer que
    no hay papers nuevos (y que una fuente 'no existe'). Debe lanzar."""
    from agents.exceptions import ToolExecutionError  # noqa: F401 (no debe propagarse cruda)
    from agents.tools.knowledge_tool import KnowledgeError
    from agents.tools.rest_tool import RestResponse, RestTool

    monkeypatch.setattr(RestTool, "get", staticmethod(lambda url, timeout=20: RestResponse(429, {}, "")))

    with pytest.raises(KnowledgeError):
        KnowledgeTool.arxiv_search("particle filter precipitation")
    with pytest.raises(KnowledgeError):
        KnowledgeTool.paper_status("1412.6980")


def test_refresh_respeta_fuente_descartada(tmp_path, monkeypatch):
    """Una fuente con estado='descartada' (ruido documentado: cripto en
    ingenieria-features, KNOW-002) no vuelve a vigente en la verificación
    de vigencia ni entra como novedad aunque la búsqueda la devuelva."""
    _fuentes(tmp_path)
    ruta = tmp_path / "docs" / "knowledge" / "sources.json"
    data = json.loads(ruta.read_text(encoding="utf-8"))
    data["topics"][0]["sources"][0]["estado"] = "descartada"
    data["topics"][0]["sources"][0]["motivo"] = "ruido: transferencia oblicua cripto, no feature engineering"
    ruta.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")

    def _status_no_debe_llamarse(arxiv_id, **kw):
        raise AssertionError("una fuente descartada no se verifica contra arXiv")

    monkeypatch.setattr(KnowledgeTool, "paper_status", _status_no_debe_llamarse)
    monkeypatch.setattr(KnowledgeTool, "arxiv_search", lambda *a, **kw: [_paper("1412.6980", version=9)])
    monkeypatch.setattr(KnowledgeTool, "fetch_paper_markdown", lambda arxiv_id: (_ for _ in ()).throw(AssertionError("no re-descargar lo descartado")))
    monkeypatch.setattr(
        "agents.tools.knowledge_tool.RagTool.index_project",
        lambda root: {"total_chunks": 5, "new_chunks": 0},
    )

    informe = KnowledgeTool.refresh(tmp_path, dry_run=False)

    assert informe["downloads"] == []
    assert informe["new_papers"] == []
    guardado = json.loads(ruta.read_text(encoding="utf-8"))
    por_id = {s["arxiv_id"]: s for s in guardado["topics"][0]["sources"]}
    assert por_id["1412.6980"]["estado"] == "descartada"
    assert "cripto" in por_id["1412.6980"]["motivo"]
