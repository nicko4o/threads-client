from __future__ import annotations

from collections.abc import AsyncIterator, Sequence

from threads_client.config import DEFAULT_PAGE_SIZE, DEFAULT_REPLY_FIELDS, VALID_APPROVAL_STATUSES
from threads_client.exceptions import ThreadsValidationError
from threads_client.models import ApprovalStatus, ThreadsPost, ThreadsPostPage
from threads_client.resources.base import PostPageResource
from threads_client.transport import ParamPrimitive

__all__ = ["RepliesResource"]


class RepliesResource(PostPageResource):
    """Resource managing Threads replies, conversations, moderation, and reply approvals."""

    async def list(
        self,
        post_id: str,
        *,
        fields: Sequence[str] | None = None,
        reverse: bool | None = None,
        before: str | None = None,
        after: str | None = None,
    ) -> ThreadsPostPage:
        return await self._list_post_edge(
            post_id,
            edge="replies",
            fields=fields,
            reverse=reverse,
            before=before,
            after=after,
            error_context="replies page",
        )

    async def iter_replies(
        self,
        post_id: str,
        *,
        fields: Sequence[str] | None = None,
        reverse: bool | None = None,
    ) -> AsyncIterator[ThreadsPost]:
        async for reply in self._iter_post_pages(
            lambda cursor: self.list(post_id, fields=fields, reverse=reverse, after=cursor)
        ):
            yield reply

    async def list_conversation(
        self,
        post_id: str,
        *,
        fields: Sequence[str] | None = None,
        reverse: bool | None = None,
        before: str | None = None,
        after: str | None = None,
    ) -> ThreadsPostPage:
        return await self._list_post_edge(
            post_id,
            edge="conversation",
            fields=fields,
            reverse=reverse,
            before=before,
            after=after,
            error_context="conversation page",
        )

    async def iter_conversation(
        self,
        post_id: str,
        *,
        fields: Sequence[str] | None = None,
        reverse: bool | None = None,
    ) -> AsyncIterator[ThreadsPost]:
        async for reply in self._iter_post_pages(
            lambda cursor: self.list_conversation(post_id, fields=fields, reverse=reverse, after=cursor)
        ):
            yield reply

    async def list_user_replies(
        self,
        *,
        user_id: str | None = None,
        limit: int = DEFAULT_PAGE_SIZE,
        since: str | int | None = None,
        until: str | int | None = None,
        before: str | None = None,
        after: str | None = None,
        fields: Sequence[str] | None = None,
    ) -> ThreadsPostPage:
        return await self._list_user_edge(
            edge="replies",
            default_fields=DEFAULT_REPLY_FIELDS,
            error_context="user replies page",
            user_id=user_id,
            limit=limit,
            after=after,
            before=before,
            since=since,
            until=until,
            fields=fields,
        )

    async def iter_user_replies(
        self,
        *,
        user_id: str | None = None,
        limit: int = DEFAULT_PAGE_SIZE,
        since: str | int | None = None,
        until: str | int | None = None,
        fields: Sequence[str] | None = None,
    ) -> AsyncIterator[ThreadsPost]:
        async for reply in self._iter_post_pages(
            lambda cursor: self.list_user_replies(
                user_id=user_id,
                limit=limit,
                since=since,
                until=until,
                after=cursor,
                fields=fields,
            )
        ):
            yield reply

    async def list_pending(
        self,
        post_id: str,
        *,
        approval_status: ApprovalStatus | None = None,
        fields: Sequence[str] | None = None,
        reverse: bool | None = None,
        before: str | None = None,
        after: str | None = None,
    ) -> ThreadsPostPage:
        extra: dict[str, ParamPrimitive] = {}
        if approval_status is not None:
            if approval_status not in VALID_APPROVAL_STATUSES:
                raise ThreadsValidationError(
                    f"Invalid approval_status {approval_status!r}; expected one of {sorted(VALID_APPROVAL_STATUSES)}."
                )
            extra["approval_status"] = approval_status
        return await self._list_post_edge(
            post_id,
            edge="pending_replies",
            fields=fields,
            reverse=reverse,
            before=before,
            after=after,
            extra_params=extra,
            error_context="pending replies page",
        )

    async def iter_pending(
        self,
        post_id: str,
        *,
        approval_status: ApprovalStatus | None = None,
        fields: Sequence[str] | None = None,
        reverse: bool | None = None,
    ) -> AsyncIterator[ThreadsPost]:
        async for reply in self._iter_post_pages(
            lambda cursor: self.list_pending(
                post_id,
                approval_status=approval_status,
                fields=fields,
                reverse=reverse,
                after=cursor,
            )
        ):
            yield reply

    async def hide(self, reply_id: str) -> bool:
        return await self._manage_reply_action(reply_id, edge="manage_reply", param_key="hide", flag=True)

    async def unhide(self, reply_id: str) -> bool:
        return await self._manage_reply_action(reply_id, edge="manage_reply", param_key="hide", flag=False)

    async def approve(self, reply_id: str) -> bool:
        return await self._manage_reply_action(reply_id, edge="manage_pending_reply", param_key="approve", flag=True)

    async def ignore(self, reply_id: str) -> bool:
        return await self._manage_reply_action(reply_id, edge="manage_pending_reply", param_key="approve", flag=False)

    async def _list_post_edge(
        self,
        post_id: str,
        *,
        edge: str,
        fields: Sequence[str] | None,
        reverse: bool | None,
        before: str | None,
        after: str | None,
        error_context: str,
        extra_params: dict[str, ParamPrimitive] | None = None,
    ) -> ThreadsPostPage:
        self._validate_cursors(after=after, before=before)
        token = self._require_access_token()
        safe_post_id = self._validate_path_segment(post_id, "post_id")
        params: dict[str, ParamPrimitive] = {
            "fields": self._format_fields(fields, DEFAULT_REPLY_FIELDS),
            "access_token": token,
        }
        if reverse is not None:
            params["reverse"] = "true" if reverse else "false"
        if after is not None:
            params["after"] = after
        if before is not None:
            params["before"] = before
        if extra_params:
            params.update(extra_params)
        return await self._fetch_post_page(f"{safe_post_id}/{edge}", params, error_context=error_context)

    async def _manage_reply_action(
        self,
        reply_id: str,
        *,
        edge: str,
        param_key: str,
        flag: bool,
    ) -> bool:
        token = self._require_access_token()
        safe_reply_id = self._validate_path_segment(reply_id, "reply_id")
        url = self._resolve_url(f"{safe_reply_id}/{edge}")
        data: dict[str, object] = {
            param_key: "true" if flag else "false",
            "access_token": token,
        }
        payload = await self._transport.request_json(
            "POST",
            url,
            data=data,
            extra_secrets=self._get_extra_secrets(),
        )
        return bool(payload.get("success", False))
