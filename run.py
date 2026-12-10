"""Local development entrypoint: `python run.py`."""

from __future__ import annotations

import uvicorn

from app.core.config import settings
from app.core.logging_config import configure_logging

configure_logging()

if __name__ == "__main__":
    uvicorn.run(
        "app.main:app",
        host=settings.host,
        port=settings.port,
        reload=settings.debug,
    )
