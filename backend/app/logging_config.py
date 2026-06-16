"""
Logging configuration.

Sets up a consistent log format across the application. Using a
shared configuration (rather than ad-hoc print statements) makes
it possible to debug issues in the ingestion and retrieval
pipelines, which can otherwise fail silently.
"""

import logging
import sys


def setup_logging() -> None:
    """Configure root logger with a consistent format."""
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
        handlers=[logging.StreamHandler(sys.stdout)],
    )

    # Quiet down noisy third-party loggers so our logs aren't buried
    logging.getLogger("httpx").setLevel(logging.WARNING)
    logging.getLogger("chromadb").setLevel(logging.WARNING)