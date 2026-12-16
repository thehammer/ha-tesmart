"""Load the integration's pure modules without importing the package's __init__ (which needs Home Assistant)."""

import pathlib
import sys
import types

ROOT = pathlib.Path(__file__).resolve().parents[1] / "custom_components" / "tesmart"

pkg = types.ModuleType("tesmart_pure")
pkg.__path__ = [str(ROOT)]
sys.modules["tesmart_pure"] = pkg

import importlib.util

# The Home Assistant tests need pytest-homeassistant-custom-component; the pure-only CI job skips them.
collect_ignore = [] if importlib.util.find_spec("pytest_homeassistant_custom_component") else ["ha"]
