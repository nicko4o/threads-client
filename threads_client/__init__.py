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
    PollAttachment,
    PostCreateResult,
    PostOptions,
    PublishingLimit,
    QuotaConfig,
    ReplyControl,
    ThreadsPaging,
    ThreadsPagingCursors,
    ThreadsPost,
    ThreadsPostChild,
    ThreadsPostChildren,
    ThreadsPostPage,
    ThreadsUser,
    TokenInfo,
)
from threads_client.resources import PostsResource, TokensResource, UsersResource

try:
    __version__ = version("threads-client")
except PackageNotFoundError:
    __version__ = "0.0.0"

__all__ = [
    "CarouselMediaItem",
    "ContainerStatus",
    "PollAttachment",
    "PostCreateResult",
    "PostOptions",
    "PostsResource",
    "PublishingLimit",
    "QuotaConfig",
    "ReplyControl",
    "ThreadsAPIError",
    "ThreadsAuthenticationError",
    "ThreadsClient",
    "ThreadsError",
    "ThreadsMediaProcessingError",
    "ThreadsPaging",
    "ThreadsPagingCursors",
    "ThreadsPost",
    "ThreadsPostChild",
    "ThreadsPostChildren",
    "ThreadsPostPage",
    "ThreadsRateLimitError",
    "ThreadsTimeoutError",
    "ThreadsUser",
    "ThreadsValidationError",
    "TokenInfo",
    "TokensResource",
    "UsersResource",
    "__version__",
]
