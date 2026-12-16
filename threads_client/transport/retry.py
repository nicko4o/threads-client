from __future__ import annotations

import secrets

from threads_client.config import (
    MEDIA_NOT_READY_BACKOFF_FACTOR_SECONDS,
    RETRY_BACKOFF_BASE,
    RETRY_JITTER_RATIO,
)

_JITTER_RESOLUTION = 1000


def calc_exponential_backoff(attempt: int) -> float:
    """Calculate exponential backoff delay in seconds with bounded jitter."""
    base = float(RETRY_BACKOFF_BASE**attempt)
    jitter_fraction = secrets.randbelow(_JITTER_RESOLUTION + 1) / _JITTER_RESOLUTION
    return base + (base * RETRY_JITTER_RATIO * jitter_fraction)


def calc_media_not_ready_backoff(attempt: int) -> float:
    """Calculate linear backoff delay for media processing in seconds."""
    return float(MEDIA_NOT_READY_BACKOFF_FACTOR_SECONDS * (attempt + 1))
