"""What ships as Pam Core. Everything else in this checkout belongs to the deployment it was built for.

The overlay packages carry organisation-specific heuristics and sample data. They stay importable in a source
checkout and are excluded from the wheel. pyproject.toml and tests/harness/test_core_boundary.py enforce this list.
"""
OVERLAY_PACKAGES = ()
