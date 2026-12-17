# threads-client

[![Python 3.11+](https://img.shields.io/badge/python-3.11+-blue.svg)](https://www.python.org/downloads/)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](https://opensource.org/licenses/MIT)

Production-grade, async-first Python SDK for the Meta Threads Graph API. Built for automated bots, content publishing pipelines, and social media management.

## Features

- **Async-First Architecture**: Built on `httpx.AsyncClient` with non-blocking I/O.
- **Resilience Engine**:
  - Automatic retry for Meta error subcode `4279009` (Media not ready) with linear backoff.
  - Exponential backoff retry for transient Meta errors (`HTTP 500`, `429`, and error codes `1`, `2`, `4`, `17`, `341`).
  - Container status polling with configurable timeout and delay.
- **Carousel Publishing**: Bounded-concurrency item container creation (`asyncio.Semaphore`), automated multi-container status polling, per-item `alt_text`, and one-step publishing.
- **Rich Publishing Controls**: Strongly typed `PostOptions` supporting `topic_tag`, `reply_to_id`, `quote_post_id`, `reply_control`, `alt_text`, `link_attachment`, `poll_attachment`, `location_id`, `is_ghost_post`, `is_made_with_ai`, `enable_reply_approvals`, `allowlisted_country_codes`, and `auto_publish_text` single-step text publishing.
- **User Profiles & Quota Inspection**: Fetch authenticated/target user profiles (`client.users.get_me()` / `get()`) and check 24-hour publishing limits (`client.users.get_publishing_limit()`).
- **OAuth Token Management**: Exchange short-lived tokens for 60-day long-lived tokens and refresh existing tokens.
- **CLI Utility**: Built-in `threads-client` command for automated `.env` token renewal.
- **Safe Logging**: Automatic masking of access tokens in error logs to prevent secret leakage.
- **Strict Typing**: 100% type-annotated with Pydantic v2 models and strict mypy compliance.

## Installation

```bash
pip install threads-client
```

For the optional `threads-client` CLI (`token refresh` / `token exchange`):

```bash
pip install "threads-client[cli]"
```

Or using `uv`:

```bash
uv add threads-client
# With CLI support:
uv add "threads-client[cli]"
```

## Quickstart

### 1. Publishing Posts

```python
import asyncio
from threads_client import ThreadsClient
from threads_client.models import CarouselMediaItem, PollAttachment, PostOptions


async def main() -> None:
    async with ThreadsClient(user_id="YOUR_USER_ID", access_token="YOUR_ACCESS_TOKEN") as client:
        # 1. Text Post (single-step auto publish with poll & options)
        result = await client.posts.create(
            text="Hello Threads from Python!",
            options=PostOptions(
                topic_tag="Tech",
                reply_control="everyone",
                poll_attachment=PollAttachment(option_a="Python", option_b="Rust"),
            ),
            auto_publish_text=True,
        )
        print(f"Published post ID: {result.post_id}")

        # 2. Single Image Post with Alt Text
        image_result = await client.posts.create(
            text="Check out this chart!",
            image_url="https://example.com/chart.png",
            options=PostOptions(topic_tag="Baseball", alt_text="Season performance chart"),
        )
        print(f"Published image post ID: {image_result.post_id}")

        # 3. Multi-Media Carousel Post (2-20 items)
        carousel_result = await client.posts.create_carousel(
            text="Game Highlights",
            items=[
                CarouselMediaItem(media_type="IMAGE", url="https://example.com/card1.png", alt_text="Box score"),
                CarouselMediaItem(media_type="VIDEO", url="https://example.com/walkoff.mp4"),
            ],
            options=PostOptions(topic_tag="MLB"),
        )
        print(f"Published carousel ID: {carousel_result.post_id}")


asyncio.run(main())
```

### 2. Profiles, Quotas, Reading, and Deleting Posts

```python
async with ThreadsClient(user_id="YOUR_USER_ID", access_token="YOUR_ACCESS_TOKEN") as client:
    # 1. Inspect authenticated profile and 24-hour publishing quota
    me = await client.users.get_me()
    quota = await client.users.get_publishing_limit()
    print(f"@{me.username} — used {quota.quota_usage} posts")

    # 2. Fetch a single post
    single = await client.posts.get("POST_ID")
    print(f"[{single.id}] {single.text}")

    # 3. Automatic cursor pagination across posts (supports since / until / fields)
    async for post in client.posts.iter_posts(limit=25, since="2026-01-01"):
        print(f"[{post.id}] {post.text} ({post.timestamp})")

    # 4. Fetch a single page
    page = await client.posts.list(limit=10)
    for post in page.data:
        print(f"[{post.id}] {post.text}")

    # 5. Delete a post
    success = await client.posts.delete(post_id="POST_ID_TO_DELETE")
    print(f"Deleted: {success}")
```

### 3. CLI Token Management

Install with the `cli` extra (`pip install "threads-client[cli]"`) to keep long-lived 60-day tokens fresh automatically:

```bash
# Refresh long-lived token and update .env automatically
threads-client token refresh --env-file .env

# Exchange short-lived token (also supports THREADS_SHORT_TOKEN / THREADS_APP_SECRET env vars)
threads-client token exchange --short-token <SHORT_TOKEN> --app-secret <APP_SECRET> --env-file .env
```

## Error Handling

All SDK exceptions inherit from `ThreadsError`:

```python
from threads_client import ThreadsClient
from threads_client.exceptions import (
    ThreadsAPIError,
    ThreadsAuthenticationError,
    ThreadsMediaProcessingError,
    ThreadsRateLimitError,
    ThreadsTimeoutError,
    ThreadsValidationError,
)

try:
    async with ThreadsClient(...) as client:
        await client.posts.create(...)
except ThreadsAuthenticationError as err:
    print(f"Auth failed: {err}")
except ThreadsRateLimitError as err:
    print(f"Rate limited: {err}")
except ThreadsMediaProcessingError as err:
    print(f"Media container processing failed: {err}")
except ThreadsTimeoutError as err:
    print(f"Polling timed out: {err}")
except ThreadsAPIError as err:
    print(f"API returned status {err.status_code}, code {err.code}: {err.message}")
```

## Development & Testing

```bash
# Run test suite
make test

# Run lint, format, type, and dead code checks
make lint

# Or run individual tools via uv
uv run pytest tests/ -v
uv run ruff check threads_client tests
uv run mypy threads_client tests
uv run vulture threads_client tests
```

## License

MIT License
