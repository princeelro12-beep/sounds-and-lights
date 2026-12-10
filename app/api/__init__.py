"""API route package."""

from app.api import routes  # noqa: F401  (routers are registered in main.py)

__all__ = ["routes"]
