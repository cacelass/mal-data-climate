"""Tests estructurales para PROC-001: flujo de rama y PR."""

from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def test_pr_policy_exists_and_covers_rules():
    path = ROOT / "docs" / "pr-review-policy.md"
    assert path.exists(), "falta docs/pr-review-policy.md"
    text = path.read_text(encoding="utf-8")
    assert "push" in text and "merge" in text
    assert "nunca" in text.lower()
    assert "main" in text
    assert "harness" in text


def test_pr_template_exists_and_has_checklist():
    path = ROOT / ".github" / "PULL_REQUEST_TEMPLATE.md"
    assert path.exists(), "falta .github/PULL_REQUEST_TEMPLATE.md"
    text = path.read_text(encoding="utf-8")
    assert "init.sh" in text
    assert "make lint" in text
    assert "make typecheck" in text
    assert "make test" in text
    assert "BM" in text or "bm" in text.lower()


def test_pr_gate_workflow_exists():
    path = ROOT / ".github" / "workflows" / "pr-gate.yml"
    assert path.exists(), "falta .github/workflows/pr-gate.yml"
    text = path.read_text(encoding="utf-8")
    assert "harness gate" in text
    assert "make lint" in text
    assert "make typecheck" in text
    assert "make test" in text
    assert "PULL_REQUEST_TEMPLATE" in text


def test_pr_workflow_reference_exists():
    path = ROOT / "references" / "06-pr-workflow.md"
    assert path.exists(), "falta references/06-pr-workflow.md"
    text = path.read_text(encoding="utf-8")
    assert "push" in text and "merge" in text
    assert "BM" in text or "bm" in text.lower() or "C++" in text
