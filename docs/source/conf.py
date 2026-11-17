import os
import sys

sys.path.insert(0, os.path.abspath("../.."))

project = "mal_data_climate"
copyright = "2026, Alejandro Cancelas Chapela"
author = "Alejandro Cancelas Chapela"

extensions = [
    "sphinx.ext.autodoc",
    "sphinx.ext.viewcode",
    "sphinx.ext.napoleon",
    "myst_parser",
]

templates_path = ["_templates"]
exclude_patterns = []

language = "es"

html_theme = "sphinx_rtd_theme"
html_static_path = ["_static"]
