from __future__ import annotations

import asyncio
import logging
from collections.abc import AsyncIterator, Sequence
from typing import cast

from pydantic import ValidationError

from threads_client.config import (
    DEFAULT_CAROUSEL_CONCURRENCY_LIMIT,
    DEFAULT_GHOST_POST_FIELDS,
    DEFAULT_PAGE_SIZE,
    DEFAULT_POLL_DELAY_SECONDS,
    DEFAULT_POLL_MAX_ATTEMPTS,
    DEFAULT_POST_FIELDS,
    DEFAULT_PUBLISH_MAX_RETRIES,
    DEFAULT_REQUEST_MAX_RETRIES,
    MAX_ALT_TEXT_LENGTH,
    MAX_CAROUSEL_ITEMS,
    MIN_CAROUSEL_ITEMS,
    VALID_CONTAINER_STATUS_STATES,
)
from threads_client.exceptions import (
    ThreadsAPIError,
    ThreadsMediaProcessingError,
    ThreadsTimeoutError,
    ThreadsValidationError,
)
from threads_client.models import (
    CarouselMediaItem,
    ContainerStatus,
    ContainerStatusState,
    MediaType,
    PostCreateResult,
    PostOptions,
    ThreadsPost,
    ThreadsPostPage,
    is_valid_alt_text,
    is_valid_media_url,
    sanitize_topic_tag,
)
from threads_client.resources.base import PostPageResource
from threads_client.transport import QueryParamsMapping

__all__ = ["PostsResource", "sanitize_topic_tag"]

logger = logging.getLogger(__name__)


def _validate_media_url(url: str, field_name: str) -> None:
    if not is_valid_media_url(url):
        raise ThreadsValidationError(f"Invalid {field_name} (must be a valid http:// or https:// URL): {url!r}")


def _validate_poll_params(max_attempts: int, delay: float) -> None:
    if max_attempts < 1:
        raise ThreadsValidationError("max_attempts must be at least 1.")
    if delay < 0:
        raise ThreadsValidationError("delay must be non-negative.")


def _validate_carousel_count(count: int, label: str) -> None:
    if count < MIN_CAROUSEL_ITEMS or count > MAX_CAROUSEL_ITEMS:
        raise ThreadsValidationError(
            f"Carousel {label} must contain between {MIN_CAROUSEL_ITEMS} and {MAX_CAROUSEL_ITEMS} items."
        )


def _validate_post_options(options: PostOptions | None, *, media_type: MediaType) -> None:
    if options is None:
        return
    if media_type != "TEXT":
        text_only_checks: tuple[tuple[str, bool], ...] = (
            ("poll_attachment", options.poll_attachment is not None),
            ("link_attachment", options.link_attachment is not None),
            ("text_attachment", options.text_attachment is not None),
            ("gif_attachment", options.gif_attachment is not None),
            ("is_ghost_post", options.is_ghost_post),
        )
        for field_name, is_set in text_only_checks:
            if is_set:
                raise ThreadsValidationError(f"{field_name} is only supported for TEXT posts.")
    if media_type == "TEXT":
        if options.alt_text is not None:
            raise ThreadsValidationError("alt_text is only supported for IMAGE or VIDEO posts.")
        if options.is_spoiler_media:
            raise ThreadsValidationError("is_spoiler_media is only supported for IMAGE, VIDEO, or CAROUSEL posts.")
    if media_type == "CAROUSEL" and options.alt_text is not None:
        raise ThreadsValidationError("alt_text on carousel posts must be set on individual CarouselMediaItem items.")


def _validate_item_alt_text(alt_text: str | None) -> None:
    if alt_text is not None and not is_valid_alt_text(alt_text):
        raise ThreadsValidationError(f"alt_text must be at most {MAX_ALT_TEXT_LENGTH} characters.")


class PostsResource(PostPageResource):
    """Resource managing Threads posts publishing, lifecycle polling, and retrieval."""

    async def create(
        self,
        text: str,
        *,
        image_url: str | None = None,
        video_url: str | None = None,
        options: PostOptions | None = None,
        auto_publish_text: bool = False,
        poll_max_attempts: int = DEFAULT_POLL_MAX_ATTEMPTS,
        poll_delay: float = DEFAULT_POLL_DELAY_SECONDS,
    ) -> PostCreateResult:
        if not auto_publish_text:
            _validate_poll_params(poll_max_attempts, poll_delay)

        container_id = await self.create_container(
            text=text,
            image_url=image_url,
            video_url=video_url,
            options=options,
            auto_publish_text=auto_publish_text,
        )
        if auto_publish_text:
            return PostCreateResult(post_id=container_id, container_id=container_id)

        await self.poll_container_status(container_id, max_attempts=poll_max_attempts, delay=poll_delay)
        post_id = await self.publish_container(container_id)
        return PostCreateResult(post_id=post_id, container_id=container_id)

    async def create_carousel(
        self,
        text: str,
        *,
        items: Sequence[CarouselMediaItem],
        options: PostOptions | None = None,
        concurrency_limit: int = DEFAULT_CAROUSEL_CONCURRENCY_LIMIT,
        poll_max_attempts: int = DEFAULT_POLL_MAX_ATTEMPTS,
        poll_delay: float = DEFAULT_POLL_DELAY_SECONDS,
    ) -> PostCreateResult:
        _validate_carousel_count(len(items), "items")
        _validate_post_options(options, media_type="CAROUSEL")
        _validate_poll_params(poll_max_attempts, poll_delay)
        if concurrency_limit < 1:
            raise ThreadsValidationError("concurrency_limit must be at least 1.")

        sem = asyncio.Semaphore(concurrency_limit)

        async def _upload_item(item: CarouselMediaItem) -> str:
            async with sem:
                img = item.url if item.media_type == "IMAGE" else None
                vid = item.url if item.media_type == "VIDEO" else None
                return await self.create_carousel_item_container(
                    item.media_type,
                    image_url=img,
                    video_url=vid,
                    alt_text=item.alt_text,
                    is_spoiler_media=item.is_spoiler_media,
                )

        async def _poll_item(container_id: str) -> ContainerStatus:
            async with sem:
                return await self.poll_container_status(
                    container_id,
                    max_attempts=poll_max_attempts,
                    delay=poll_delay,
                )

        child_ids = list(await asyncio.gather(*(_upload_item(it) for it in items)))
        await asyncio.gather(*(_poll_item(cid) for cid in child_ids))

        parent_id = await self.create_carousel_container(text=text, children=child_ids, options=options)
        await self.poll_container_status(parent_id, max_attempts=poll_max_attempts, delay=poll_delay)
        post_id = await self.publish_container(parent_id)
        return PostCreateResult(post_id=post_id, container_id=parent_id)

    async def create_container(
        self,
        text: str,
        *,
        image_url: str | None = None,
        video_url: str | None = None,
        options: PostOptions | None = None,
        auto_publish_text: bool = False,
    ) -> str:
        if image_url and video_url:
            raise ThreadsValidationError("Cannot specify both image_url and video_url.")
        if image_url is not None:
            _validate_media_url(image_url, "image_url")
        if video_url is not None:
            _validate_media_url(video_url, "video_url")

        media_type: MediaType = "VIDEO" if video_url else ("IMAGE" if image_url else "TEXT")
        if auto_publish_text and media_type != "TEXT":
            raise ThreadsValidationError("auto_publish_text is only supported for TEXT posts.")
        _validate_post_options(options, media_type=media_type)

        user_id = self._validate_path_segment(self._user_id, "user_id")
        data: dict[str, object] = {"media_type": media_type, "text": text}
        if video_url:
            data["video_url"] = video_url
        elif image_url:
            data["image_url"] = image_url
        if options is not None:
            data.update(options.to_payload())
        if auto_publish_text:
            data["auto_publish_text"] = "true"

        return await self._post_for_id(f"{user_id}/threads", data, error_context="container ID")

    async def create_carousel_item_container(
        self,
        media_type: str,
        *,
        image_url: str | None = None,
        video_url: str | None = None,
        alt_text: str | None = None,
        is_spoiler_media: bool = False,
    ) -> str:
        _validate_item_alt_text(alt_text)
        user_id = self._validate_path_segment(self._user_id, "user_id")
        data: dict[str, object] = {"media_type": media_type, "is_carousel_item": "true"}
        if media_type == "VIDEO" and video_url:
            _validate_media_url(video_url, "video_url")
            data["video_url"] = video_url
        elif media_type == "IMAGE" and image_url:
            _validate_media_url(image_url, "image_url")
            data["image_url"] = image_url
        else:
            raise ThreadsValidationError(f"Invalid media payload for {media_type}")
        if alt_text is not None:
            data["alt_text"] = alt_text
        if is_spoiler_media:
            data["is_spoiler_media"] = "true"

        return await self._post_for_id(f"{user_id}/threads", data, error_context="item container ID")

    async def create_carousel_container(
        self,
        text: str,
        children: Sequence[str],
        *,
        options: PostOptions | None = None,
        max_retries: int = DEFAULT_REQUEST_MAX_RETRIES,
    ) -> str:
        _validate_carousel_count(len(children), "children")
        _validate_post_options(options, media_type="CAROUSEL")
        user_id = self._validate_path_segment(self._user_id, "user_id")
        data: dict[str, object] = {
            "media_type": "CAROUSEL",
            "children": ",".join(children),
            "text": text,
        }
        if options is not None:
            data.update(options.to_payload())

        return await self._post_for_id(
            f"{user_id}/threads",
            data,
            error_context="carousel container ID",
            max_retries=max_retries,
        )

    async def get_container_status(self, container_id: str) -> ContainerStatus:
        token = self._require_access_token()
        safe_id = self._validate_path_segment(container_id, "container_id")
        url = self._resolve_url(safe_id)
        params: QueryParamsMapping = {"fields": "status,error_message", "access_token": token}
        data = await self._transport.request_json(
            "GET",
            url,
            params=params,
            extra_secrets=self._get_extra_secrets(),
        )
        status_val = data.get("status")
        if not status_val or not isinstance(status_val, str):
            raise ThreadsAPIError(f"No status returned for container {safe_id}: {data}")

        if status_val not in VALID_CONTAINER_STATUS_STATES:
            raise ThreadsAPIError(f"Unexpected container status {status_val!r} for container {safe_id}")

        err_msg = str(data["error_message"]) if data.get("error_message") else None
        return ContainerStatus(
            id=str(data.get("id") or safe_id),
            status=cast(ContainerStatusState, status_val),
            error_message=err_msg,
        )

    async def poll_container_status(
        self,
        container_id: str,
        *,
        max_attempts: int = DEFAULT_POLL_MAX_ATTEMPTS,
        delay: float = DEFAULT_POLL_DELAY_SECONDS,
    ) -> ContainerStatus:
        _validate_poll_params(max_attempts, delay)

        for attempt in range(max_attempts):
            try:
                container_status = await self.get_container_status(container_id)
            except ThreadsAPIError as error:
                if not error.is_transient or attempt >= max_attempts - 1:
                    raise
                logger.warning(
                    "Transient error polling container %s: %s (attempt %s/%s)",
                    container_id,
                    error,
                    attempt + 1,
                    max_attempts,
                )
                await asyncio.sleep(delay)
                continue

            status = container_status.status
            if status in ("FINISHED", "PUBLISHED"):
                return container_status
            if status == "EXPIRED":
                raise ThreadsMediaProcessingError(f"Container {container_id} expired before processing completed.")
            if status == "ERROR":
                err_msg = container_status.error_message or "Container processing failed"
                raise ThreadsMediaProcessingError(f"Container processing failed: {err_msg}")

            logger.info("Container %s status: %s (%s/%s)", container_id, status, attempt + 1, max_attempts)
            if attempt < max_attempts - 1:
                await asyncio.sleep(delay)

        raise ThreadsTimeoutError(f"Container {container_id} did not finish processing in time.")

    async def publish_container(
        self,
        container_id: str,
        *,
        max_retries: int = DEFAULT_PUBLISH_MAX_RETRIES,
    ) -> str:
        user_id = self._validate_path_segment(self._user_id, "user_id")
        safe_container_id = self._validate_path_segment(container_id, "container_id")
        return await self._post_for_id(
            f"{user_id}/threads_publish",
            {"creation_id": safe_container_id},
            error_context="publish ID",
            max_retries=max_retries,
        )

    async def get(
        self,
        post_id: str,
        *,
        fields: Sequence[str] | None = None,
    ) -> ThreadsPost:
        token = self._require_access_token()
        safe_post_id = self._validate_path_segment(post_id, "post_id")
        url = self._resolve_url(safe_post_id)
        params: QueryParamsMapping = {
            "fields": self._format_fields(fields, DEFAULT_POST_FIELDS),
            "access_token": token,
        }
        payload = await self._transport.request_json(
            "GET",
            url,
            params=params,
            extra_secrets=self._get_extra_secrets(),
        )
        try:
            return ThreadsPost.model_validate(payload)
        except ValidationError as exc:
            raise ThreadsAPIError(f"Invalid post response: {exc}") from exc

    async def delete(self, post_id: str) -> bool:
        token = self._require_access_token()
        safe_post_id = self._validate_path_segment(post_id, "post_id")
        url = self._resolve_url(safe_post_id)
        params: QueryParamsMapping = {"access_token": token}
        data = await self._transport.request_json(
            "DELETE",
            url,
            params=params,
            extra_secrets=self._get_extra_secrets(),
        )
        return bool(data.get("success", False))

    async def repost(self, post_id: str) -> str:
        safe_post_id = self._validate_path_segment(post_id, "post_id")
        return await self._post_for_id(f"{safe_post_id}/repost", {}, error_context="repost ID")

    async def list(
        self,
        *,
        user_id: str | None = None,
        limit: int = DEFAULT_PAGE_SIZE,
        after: str | None = None,
        before: str | None = None,
        since: str | int | None = None,
        until: str | int | None = None,
        fields: Sequence[str] | None = None,
    ) -> ThreadsPostPage:
        return await self._list_user_edge(
            edge="threads",
            default_fields=DEFAULT_POST_FIELDS,
            error_context="posts page",
            user_id=user_id,
            limit=limit,
            after=after,
            before=before,
            since=since,
            until=until,
            fields=fields,
        )

    async def iter_posts(
        self,
        *,
        user_id: str | None = None,
        limit: int = DEFAULT_PAGE_SIZE,
        since: str | int | None = None,
        until: str | int | None = None,
        fields: Sequence[str] | None = None,
    ) -> AsyncIterator[ThreadsPost]:
        async for post in self._iter_post_pages(
            lambda cursor: self.list(
                user_id=user_id,
                limit=limit,
                after=cursor,
                since=since,
                until=until,
                fields=fields,
            )
        ):
            yield post

    async def list_ghost_posts(
        self,
        *,
        user_id: str | None = None,
        limit: int = DEFAULT_PAGE_SIZE,
        after: str | None = None,
        before: str | None = None,
        since: str | int | None = None,
        until: str | int | None = None,
        fields: Sequence[str] | None = None,
    ) -> ThreadsPostPage:
        return await self._list_user_edge(
            edge="ghost_posts",
            default_fields=DEFAULT_GHOST_POST_FIELDS,
            error_context="ghost posts page",
            user_id=user_id,
            limit=limit,
            after=after,
            before=before,
            since=since,
            until=until,
            fields=fields,
        )

    async def iter_ghost_posts(
        self,
        *,
        user_id: str | None = None,
        limit: int = DEFAULT_PAGE_SIZE,
        since: str | int | None = None,
        until: str | int | None = None,
        fields: Sequence[str] | None = None,
    ) -> AsyncIterator[ThreadsPost]:
        async for post in self._iter_post_pages(
            lambda cursor: self.list_ghost_posts(
                user_id=user_id,
                limit=limit,
                after=cursor,
                since=since,
                until=until,
                fields=fields,
            )
        ):
            yield post

    async def list_mentions(
        self,
        *,
        user_id: str | None = None,
        limit: int = DEFAULT_PAGE_SIZE,
        after: str | None = None,
        before: str | None = None,
        since: str | int | None = None,
        until: str | int | None = None,
        fields: Sequence[str] | None = None,
    ) -> ThreadsPostPage:
        return await self._list_user_edge(
            edge="mentions",
            default_fields=DEFAULT_POST_FIELDS,
            error_context="mentions page",
            user_id=user_id,
            limit=limit,
            after=after,
            before=before,
            since=since,
            until=until,
            fields=fields,
        )

    async def iter_mentions(
        self,
        *,
        user_id: str | None = None,
        limit: int = DEFAULT_PAGE_SIZE,
        since: str | int | None = None,
        until: str | int | None = None,
        fields: Sequence[str] | None = None,
    ) -> AsyncIterator[ThreadsPost]:
        async for post in self._iter_post_pages(
            lambda cursor: self.list_mentions(
                user_id=user_id,
                limit=limit,
                after=cursor,
                since=since,
                until=until,
                fields=fields,
            )
        ):
            yield post

    async def _post_for_id(
        self,
        path: str,
        payload: dict[str, object],
        *,
        error_context: str,
        max_retries: int = DEFAULT_REQUEST_MAX_RETRIES,
    ) -> str:
        token = self._require_access_token()
        url = self._resolve_url(path)
        data = {**payload, "access_token": token}
        body = await self._transport.request_json(
            "POST",
            url,
            data=data,
            max_retries=max_retries,
            extra_secrets=self._get_extra_secrets(),
        )
        item_id = body.get("id")
        if not item_id:
            raise ThreadsAPIError(f"No {error_context} returned: {body}")
        return str(item_id)
