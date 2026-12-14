"""Tests de PIPE-001: pipeline unico (mal_data_climate.pipeline) y shim de main.py.

El main.py raiz original (pipeline generico PCA/UMAP/KNN/RF/XGB) existia al
abordar PIPE-001, asi que examples/main_legacy.py debe existir como archivo
historico y main.py debe ser solo el shim de deprecacion.
"""

import sys
from pathlib import Path

import pytest

from mal_data_climate import pipeline

ROOT = Path(__file__).resolve().parents[1]


def test_help_exits_zero_and_lists_subcommands(capsys):
    with pytest.raises(SystemExit) as excinfo:
        pipeline.main(["--help"])
    assert excinfo.value.code == 0
    out = capsys.readouterr().out
    assert "status" in out
    assert "download" in out
    assert "features" in out


def test_main_without_args_returns_zero_and_prints_help(capsys):
    result = pipeline.main([])
    assert isinstance(result, int)
    assert result == 0
    out = capsys.readouterr().out
    assert "Pipeline unico" in out


def test_status_returns_zero(capsys):
    assert pipeline.main(["status"]) == 0
    out = capsys.readouterr().out
    assert "cli de descarga" in out
    assert "estado: ok" in out


def test_health_alias_returns_zero():
    assert pipeline.main(["health"]) == 0


def test_unavailable_stage_says_so_without_running(capsys):
    assert pipeline.main(["train"]) == 2
    err = capsys.readouterr().err
    assert "no disponible" in err


def test_legacy_stage_reports_deprecated_without_running(capsys):
    assert pipeline.main(["legacy"]) == 2
    out = capsys.readouterr().out
    assert "DEPRECADO" in out
    assert "examples/main_legacy.py" in out


def test_download_list_delegates_to_real_cli(capsys):
    # Delega en mal_data_climate.data.download.cli.main, que ya usa make data-download.
    assert pipeline.main(["download", "--list"]) == 0
    out = capsys.readouterr().out
    assert "Datasets disponibles" in out


def test_main_none_delegates_using_sys_argv(monkeypatch, capsys):
    # Regresion PIPE-001: la ruta __main__ llama main(None) (= sys.argv).
    # Con argv=None el reparto previo debe leer sys.argv[1:], o argparse
    # rechaza --list como "unrecognized arguments" (EXIT 2).
    monkeypatch.setattr(sys, "argv", ["mal_data_climate.pipeline", "download", "--list"])
    assert pipeline.main(None) == 0
    out = capsys.readouterr().out
    assert "Datasets disponibles:" in out

    # features comparte el mismo reparto: su --help es el de cell_features.
    monkeypatch.setattr(sys, "argv", ["mal_data_climate.pipeline", "features", "--help"])
    with pytest.raises(SystemExit) as excinfo:
        pipeline.main(None)
    assert excinfo.value.code == 0
    out = capsys.readouterr().out
    assert "features por celda" in out


def test_main_legacy_exists_because_original_main_existed():
    legacy = ROOT / "examples" / "main_legacy.py"
    assert legacy.exists(), "habia un main.py original: debe quedar archivado en examples/main_legacy.py"
    text = legacy.read_text(encoding="utf-8")
    assert "def run_full_pipeline" in text
    assert "pca_clf" in text


def test_root_main_is_deprecation_shim_not_legacy_pipeline():
    text = (ROOT / "main.py").read_text(encoding="utf-8")
    assert "mal_data_climate.pipeline" in text
    assert "examples/main_legacy.py" in text
    assert "def run_full_pipeline" not in text
