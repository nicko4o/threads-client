from __future__ import annotations

from importlib.metadata import PackageNotFoundError, version

from threads_client.client import ThreadsClient
from threads_client.exceptions import (
    ThreadsAPIError,
    ThreadsAuthenticationError,
    ThreadsError,
    ThreadsMediaProcessingError,
    ThreadsRateLimitError,
    ThreadsTimeoutError,
    ThreadsValidationError,
)
from threads_client.models import (
    CarouselMediaItem,
    ContainerStatus,
    PostCreateResult,
    ThreadsPaging,
    ThreadsPagingCursors,
    ThreadsPost,
    ThreadsPostPage,
    TokenInfo,
)
from threads_client.resources import PostsResource, TokensResource

try:
    __version__ = version("threads-client")
except PackageNotFoundError:
    __version__ = "0.0.0"

__all__ = [
    "CarouselMediaItem",
    "ContainerStatus",
    "PostCreateResult",
    "PostsResource",
    "ThreadsAPIError",
    "ThreadsAuthenticationError",
    "ThreadsClient",
    "ThreadsError",
    "ThreadsMediaProcessingError",
    "ThreadsPaging",
    "ThreadsPagingCursors",
    "ThreadsPost",
    "ThreadsPostPage",
    "ThreadsRateLimitError",
    "ThreadsTimeoutError",
    "ThreadsValidationError",
    "TokenInfo",
    "TokensResource",
    "__version__",
]
