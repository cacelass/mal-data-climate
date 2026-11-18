"""Tests estructurales para BM-003: formalizacion del BM."""

from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def test_bm_formalization_exists():
    path = ROOT / "docs" / "knowledge" / "bm-formalization.md"
    assert path.exists(), "falta docs/knowledge/bm-formalization.md"


def test_bm_formalization_has_sections():
    path = ROOT / "docs" / "knowledge" / "bm-formalization.md"
    text = path.read_text(encoding="utf-8")
    for section in [
        "Notación",
        "Estados y transiciones",
        "Priors y verosimilitud",
        "Supuestos",
        "Identificabilidad",
        "Falsabilidad",
        "Tabla ecuación",
        "Bibliografía",
    ]:
        assert section in text, f"falta seccion: {section}"


def test_bm_formalization_references_code():
    path = ROOT / "docs" / "knowledge" / "bm-formalization.md"
    text = path.read_text(encoding="utf-8")
    assert "climate_model.py" in text
    assert "MatrizTransicion" in text
    assert "pooling_jerarquico" in text
