"""WriterFlow v1 entry point — DEPRECATED.

This module exists solely for backward compatibility.
New deployments should use:  python -m app.__main__
"""

from app.__main__ import app  # noqa: F401
from app.__main__ import create_app  # noqa: F401
