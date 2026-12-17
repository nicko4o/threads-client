from __future__ import annotations

from importlib.metadata import PackageNotFoundError, version

from threads_client.client import ThreadsClient
from threads_client.config import ALL_PUBLISHING_LIMIT_FIELDS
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
    ApprovalStatus,
    CarouselMediaItem,
    ContainerStatus,
    GifAttachment,
    PollAttachment,
    PostCreateResult,
    PostOptions,
    PublishingLimit,
    QuotaConfig,
    ReplyControl,
    TextAttachment,
    TextEntity,
    TextEntityType,
    ThreadsGifAttachment,
    ThreadsLocation,
    ThreadsObjectRef,
    ThreadsPaging,
    ThreadsPagingCursors,
    ThreadsPollAttachment,
    ThreadsPost,
    ThreadsPostChild,
    ThreadsPostChildren,
    ThreadsPostPage,
    ThreadsTextAttachment,
    ThreadsUser,
    TokenInfo,
)
from threads_client.resources import (
    LocationsResource,
    PostsResource,
    RepliesResource,
    TokensResource,
    UsersResource,
)

try:
    __version__ = version("threads-client")
except PackageNotFoundError:
    __version__ = "0.0.0"

__all__ = [
    "ALL_PUBLISHING_LIMIT_FIELDS",
    "ApprovalStatus",
    "CarouselMediaItem",
    "ContainerStatus",
    "GifAttachment",
    "LocationsResource",
    "PollAttachment",
    "PostCreateResult",
    "PostOptions",
    "PostsResource",
    "PublishingLimit",
    "QuotaConfig",
    "RepliesResource",
    "ReplyControl",
    "TextAttachment",
    "TextEntity",
    "TextEntityType",
    "ThreadsAPIError",
    "ThreadsAuthenticationError",
    "ThreadsClient",
    "ThreadsError",
    "ThreadsGifAttachment",
    "ThreadsLocation",
    "ThreadsMediaProcessingError",
    "ThreadsObjectRef",
    "ThreadsPaging",
    "ThreadsPagingCursors",
    "ThreadsPollAttachment",
    "ThreadsPost",
    "ThreadsPostChild",
    "ThreadsPostChildren",
    "ThreadsPostPage",
    "ThreadsRateLimitError",
    "ThreadsTextAttachment",
    "ThreadsTimeoutError",
    "ThreadsUser",
    "ThreadsValidationError",
    "TokenInfo",
    "TokensResource",
    "UsersResource",
    "__version__",
]
