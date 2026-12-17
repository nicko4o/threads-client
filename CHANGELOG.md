# Changelog

All notable changes to this project will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

## [0.6.0] - 2026-12-17

### Added
- `InsightsResource` (`client.insights`) with `get_media()` (`GET /{media_id}/insights`) and `get_user()` (`GET /{user_id}/threads_insights`) backed by `InsightMetric`, `InsightValue`, `InsightTotalValue`, `InsightBreakdown`, `InsightBreakdownResult`, and `DemographicsBreakdown`.
- `PostsResource.list_mentions()` and `PostsResource.iter_mentions()` (`GET /{user_id}/mentions`).
- OAuth and token inspection helpers on `TokensResource` (`client.tokens`): `build_authorization_url()`, `exchange_code()` (`POST /oauth/access_token`, returning `ShortLivedTokenInfo`), and `debug()` (`GET /debug_token`, returning `TokenDebugInfo`).
- Redaction support for `code` and `input_token` in `SENSITIVE_PARAM_KEYS`.

## [0.5.0] - 2026-12-17

### Added
- `RepliesResource` (`client.replies`) with `list()`, `iter_replies()`, `list_conversation()`, `iter_conversation()`, `list_user_replies()`, `iter_user_replies()`, `list_pending()`, `iter_pending()`, `hide()`, `unhide()`, `approve()`, and `ignore()`.
- `LocationsResource` (`client.locations`) with `search()` supporting query text and/or `(latitude, longitude)` coordinates backed by `ThreadsLocation`.
- `PostsResource.repost(post_id)`, `PostsResource.list_ghost_posts()`, and `PostsResource.iter_ghost_posts()`.
- `PostOptions` support for text spoilers (`text_entities` via `TextEntity`), media spoilers (`is_spoiler_media` on `PostOptions` and `CarouselMediaItem`), long-form `text_attachment` (`TextAttachment`), `gif_attachment` (`GifAttachment`), and Instagram Story cross-sharing (`crossreshare_to_ig`, `crossreshare_to_ig_dark_mode`) with fail-fast validation.
- Optional `fields` parameter on `UsersResource.get_publishing_limit()` with `ALL_PUBLISHING_LIMIT_FIELDS` and expanded `PublishingLimit` fields (`delete_quota_usage`, `delete_config`, `location_search_quota_usage`, `location_search_config`).
- Expanded `ThreadsPost` with typed `ThreadsObjectRef`, `ThreadsPollAttachment`, `ThreadsGifAttachment`, and `ThreadsTextAttachment` response models plus forward-compatible `extra="allow"`.

## [0.4.0] - 2026-12-17

### Added
- `UsersResource` (`client.users`) with `get_me()`, `get(user_id)`, and `get_publishing_limit()` backed by `ThreadsUser`, `QuotaConfig`, and `PublishingLimit` models.
- `PostOptions` and `PollAttachment` Pydantic models with fail-fast validation for `quote_post_id`, `reply_control`, `alt_text`, `link_attachment`, `poll_attachment`, `location_id`, `is_ghost_post`, `is_made_with_ai`, `enable_reply_approvals`, and `allowlisted_country_codes`.
- Per-item `alt_text` support on `CarouselMediaItem` and `PostsResource.create_carousel_item_container()`.
- Single-step text publishing via `auto_publish_text=True` on `PostsResource.create()` and `create_container()`.
- `PostsResource.get(post_id, fields=...)` for fetching single post details including carousel `children`.
- `since`, `until`, `before`, and optional `fields` overrides on `PostsResource.list()` (and `since`, `until`, `fields` on `iter_posts()`), plus expanded `ThreadsPost` fields.

### Changed
- **Breaking**: Consolidated `topic_tag` and `reply_to_id` parameters on `PostsResource.create()`, `create_container()`, `create_carousel()`, and `create_carousel_container()` into the `options: PostOptions | None` parameter.

## [0.3.0] - 2026-12-17

### Added
- `Retry-After` header support with configurable `max_retry_after` cap (default `60s`) on `ThreadsClient` / `Transport`, exposing `retry_after` on `ThreadsAPIError` and failing fast when server wait time exceeds the cap.
- Bounded jitter on exponential retry backoff to prevent thundering-herd retries across concurrent bots.
- Optional `poll_max_attempts` and `poll_delay` parameters on `PostsResource.create()` and `PostsResource.create_carousel()`.
- Environment variable support (`THREADS_ACCESS_TOKEN`, `THREADS_SHORT_TOKEN`, `THREADS_APP_SECRET`) for CLI token commands.

### Changed
- **Breaking**: Moved `typer` from core dependencies to optional extra `threads-client[cli]`. Pure SDK installations no longer pull CLI dependencies.
- **Breaking**: Enforced Meta Threads carousel item count bounds (`2 <= len(items) <= 20`) and `http(s)://` URL validation for `CarouselMediaItem.url`, `image_url`, and `video_url`.
- Applied `concurrency_limit` semaphore to carousel child container status polling in `PostsResource.create_carousel()`.
- Sourced `__version__` dynamically from package metadata (`importlib.metadata`).

### Removed
- **Breaking**: Removed redundant convenience aliases `ThreadsClient.post()`, `ThreadsClient.post_carousel()`, and `ThreadsClient.delete_post()`. Use `client.posts.create()`, `client.posts.create_carousel()`, and `client.posts.delete()`.
- **Breaking**: Removed legacy re-exports (`BaseResource`, `ClientContext`, `PostsResource`, `TokensResource`, `sanitize_topic_tag`) from `threads_client.client`. Import resources from `threads_client` or `threads_client.resources`.

### Fixed
- Fixed `PostsResource.poll_container_status()` hanging until timeout when a container is already in `PUBLISHED` state.
- Wrapped malformed or non-JSON 200 responses and schema validation failures as `ThreadsAPIError` instead of leaking raw `JSONDecodeError` or `ValidationError`.
- Fixed negative Meta API error codes being dropped during error parsing.
- Fixed CLI `.env` updates to create missing parent directories, clean up temporary files on failure, and preserve `export KEY=...` entries.

### Security
- Redacted sensitive tokens and secrets from raised `ThreadsAPIError` messages (both HTTP and network errors) in addition to log output.
- Hid `access_token` from `repr()` output on `ClientContext` and `TokenInfo`.
- Blocked absolute URLs and path-traversal characters in resource path identifiers (`container_id`, `post_id`, `user_id`) to prevent SSRF and credential leakage.

## [0.2.1] - 2026-09-14

### Added
- Automatic backoff retry protection for Carousel container creation against Meta eventual consistency error `4279004` (`Carousel child not ready`).
- Automatic retry and taxonomy mapping for Meta API rate limit codes `32` (`Page request limit reached`) and `613` (`Calls to api exceeded limit`) via `ThreadsRateLimitError`.
- Transient error tolerance in `PostsResource.poll_container_status` to gracefully absorb temporary network hiccups and 502/504 gateway spikes without prematurely failing the publishing pipeline.
- RFC 3986 root-path resolution in `BaseResource._resolve_url` supporting root-level endpoints such as OAuth token exchange and renewal.
- Infinite loop prevention in `iter_posts` detecting stagnant or repetitive pagination cursors.
- Dedicated unit test coverage for `Transport` (HTTP verbs, network error retry, media delay linear backoff, query params forwarding on POST) and gateway error fallback.

### Fixed
- Fixed unversioned OAuth token endpoints (`/access_token` and `/refresh_access_token`) previously misdirected to `/v1.0/` versioned paths.
- Removed dead code exception catch in `_extract_error_dict` and added defensive message truncation for oversized HTML gateway responses.
- Fixed weak typing in `Transport` dispatch methods and eliminated scope creep where non-POST requests could carry invalid body payloads.

### Changed
- Unified retry orchestration within `Transport`, eliminating duplicated manual retry loops in `PostsResource.publish_container` and restoring default retry capabilities in `PostsResource.get_container_status`.

## [0.2.0] - 2026-09-04

### Added
- Atomic container status probe `PostsResource.get_container_status(container_id)` returning `ContainerStatus` for non-blocking inspection without polling delays.
- Domain constant `VALID_CONTAINER_STATUS_STATES` validating Meta container status values (`EXPIRED`, `ERROR`, `FINISHED`, `IN_PROGRESS`, `PUBLISHED`).

### Changed
- Refactored `PostsResource.poll_container_status` to orchestrate status polling on top of `get_container_status`.

## [0.1.0] - 2026-09-04

### Added
- Modular architecture with dedicated `transport/` (`Transport`, `mask_url`, `mask_text`, `retry`) and `resources/` (`BaseResource`, `PostsResource`, `TokensResource`) subpackages.
- Async generator `iter_posts()` on `PostsResource` providing automated cursor-based pagination traversal across all user posts.
- Comprehensive credential redaction in HTTP error logs across URL query strings, request payloads, and response bodies for all sensitive keys.
- Atomic file replacement (`tempfile` + `os.replace`) with strict `0o600` file permissions in `threads-client` CLI.
- Fail-fast authentication validation raising `ThreadsAuthenticationError` when post operations are attempted without an access token.
- Strict mutual exclusivity validation in `PostsResource.create` preventing simultaneous `image_url` and `video_url` payloads.
- Immediate terminal failure handling for container status `EXPIRED` in `poll_container_status`.
- Credential Single Source of Truth (SSOT) via `ClientContext` allowing dynamic updates to `client.access_token` and `client.user_id` to propagate seamlessly to underlying resources.
- Named constant `DEFAULT_PAGE_SIZE` (25) in `config.py` eliminating magic numbers in pagination endpoints.
- PEP 561 typing support with `threads_client/py.typed` marker file enabling downstream type checkers (e.g. `mypy`, `pyright`).
- Strongly typed pagination models `ThreadsPaging` and `ThreadsPagingCursors` supporting `cursors.before`, `cursors.after`, `next`, and `previous` pagination URLs.
- Strongly typed `ContainerStatusState` Literal enforcement on `ContainerStatus.status`.
- Developer workflow tooling: `Makefile` targets (`install`, `lint`, `format`, `mypy`, `vulture`, `test`, `build`, `clean`).
- GitHub Actions workflows for multi-python CI matrix testing (`.github/workflows/ci.yml`) and PyPA Trusted Publishing via OIDC (`.github/workflows/publish.yml`).

### Changed
- Refactored `ThreadsClient` into a clean, lightweight Facade (< 100 LOC) delegating transport and resource logic to modular components.
- Decoupled `ThreadsClient` authentication initialization: `access_token` is now optional (defaulting `user_id="me"`), allowing unauthenticated OAuth token exchanges.
- Replaced custom string-matching helper `find_by_signature` with generic async iterator `iter_posts()`.
- Enhanced CLI error handling to catch `ThreadsAPIError` gracefully and exit with code 1 instead of emitting raw Python tracebacks.

### Fixed
- Fixed 150-second hang on expired media containers by detecting `EXPIRED` terminal status immediately.
- Fixed potential credential leakage of `client_secret` and `short_token` in HTTP error logs.
- Fixed non-atomic file writing and overly permissive file mode when saving tokens in `.env`.
