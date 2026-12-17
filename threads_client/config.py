from __future__ import annotations

from typing import Final

DEFAULT_THREADS_API_HOST: Final[str] = "https://graph.threads.net/v1.0"
DEFAULT_TIMEOUT_SECONDS: Final[float] = 15.0
DEFAULT_CONNECT_TIMEOUT_SECONDS: Final[float] = 10.0
DEFAULT_CAROUSEL_CONCURRENCY_LIMIT: Final[int] = 3
DEFAULT_POLL_MAX_ATTEMPTS: Final[int] = 30
DEFAULT_POLL_DELAY_SECONDS: Final[float] = 5.0
DEFAULT_PUBLISH_MAX_RETRIES: Final[int] = 5
DEFAULT_REQUEST_MAX_RETRIES: Final[int] = 3
DEFAULT_MAX_RETRY_AFTER_SECONDS: Final[float] = 60.0
DEFAULT_PAGE_SIZE: Final[int] = 25
LOG_RESPONSE_BODY_LIMIT: Final[int] = 500

RETRY_BACKOFF_BASE: Final[int] = 2
RETRY_JITTER_RATIO: Final[float] = 0.25

MIN_CAROUSEL_ITEMS: Final[int] = 2
MAX_CAROUSEL_ITEMS: Final[int] = 20

HTTP_STATUS_UNAUTHORIZED: Final[int] = 401
HTTP_STATUS_TOO_MANY_REQUESTS: Final[int] = 429
HTTP_STATUS_SERVER_ERROR: Final[int] = 500
ERROR_CODE_OAUTH_INVALID: Final[int] = 190

ERROR_SUBCODE_MEDIA_NOT_READY: Final[int] = 4279009
ERROR_SUBCODE_CAROUSEL_CHILD_NOT_READY: Final[int] = 4279004
MEDIA_NOT_READY_BACKOFF_FACTOR_SECONDS: Final[int] = 3
MAX_TOPIC_TAG_LENGTH: Final[int] = 50
MAX_ALT_TEXT_LENGTH: Final[int] = 1000
MAX_POLL_OPTION_LENGTH: Final[int] = 25
COUNTRY_CODE_LENGTH: Final[int] = 2
MAX_ERROR_MESSAGE_LENGTH: Final[int] = 500
MIN_SECRET_MASK_LENGTH: Final[int] = 4

DEFAULT_POST_FIELDS: Final[tuple[str, ...]] = (
    "id",
    "text",
    "timestamp",
    "media_type",
    "permalink",
    "media_url",
    "shortcode",
    "thumbnail_url",
    "username",
    "is_quote_post",
    "topic_tag",
    "alt_text",
    "children",
)
DEFAULT_USER_FIELDS: Final[tuple[str, ...]] = (
    "id",
    "username",
    "name",
    "threads_profile_picture_url",
    "threads_biography",
    "is_verified",
)
DEFAULT_PUBLISHING_LIMIT_FIELDS: Final[tuple[str, ...]] = (
    "quota_usage",
    "config",
    "reply_quota_usage",
    "reply_config",
)

VALID_CONTAINER_STATUS_STATES: Final[frozenset[str]] = frozenset(
    {"EXPIRED", "ERROR", "FINISHED", "IN_PROGRESS", "PUBLISHED"}
)
VALID_MEDIA_URL_SCHEMES: Final[frozenset[str]] = frozenset({"http", "https"})

RATE_LIMIT_CODES: Final[tuple[int, ...]] = (4, 17, 32, 341, 613)
TRANSIENT_ERROR_CODES: Final[tuple[int, ...]] = (1, 2, 4, 17, 32, 341, 613)
TRANSIENT_MEDIA_SUBCODES: Final[tuple[int, ...]] = (
    ERROR_SUBCODE_MEDIA_NOT_READY,
    ERROR_SUBCODE_CAROUSEL_CHILD_NOT_READY,
)

SENSITIVE_PARAM_KEYS: Final[frozenset[str]] = frozenset(
    {"access_token", "client_secret", "refresh_token", "short_token", "token"}
)
ENV_FILE_PERMISSIONS: Final[int] = 0o600
ENV_VAR_ACCESS_TOKEN: Final[str] = "THREADS_ACCESS_TOKEN"  # noqa: S105
ENV_VAR_SHORT_TOKEN: Final[str] = "THREADS_SHORT_TOKEN"  # noqa: S105
ENV_VAR_APP_SECRET: Final[str] = "THREADS_APP_SECRET"  # noqa: S105
