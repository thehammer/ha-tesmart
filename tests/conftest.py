"""Load the integration's pure modules without importing the package's __init__ (which needs Home Assistant)."""

import pathlib
import sys
import types

ROOT = pathlib.Path(__file__).resolve().parents[1] / "custom_components" / "tesmart"

pkg = types.ModuleType("tesmart_pure")
pkg.__path__ = [str(ROOT)]
sys.modules["tesmart_pure"] = pkg
