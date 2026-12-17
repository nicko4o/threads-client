from __future__ import annotations

import json
from typing import Literal
from urllib.parse import urlsplit

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from threads_client.config import (
    COUNTRY_CODE_LENGTH,
    MAX_ALT_TEXT_LENGTH,
    MAX_POLL_OPTION_LENGTH,
    MAX_TOPIC_TAG_LENGTH,
    VALID_MEDIA_URL_SCHEMES,
)

MediaType = Literal["TEXT", "IMAGE", "VIDEO", "CAROUSEL"]
CarouselItemMediaType = Literal["IMAGE", "VIDEO"]
ContainerStatusState = Literal["EXPIRED", "ERROR", "FINISHED", "IN_PROGRESS", "PUBLISHED"]
ReplyControl = Literal[
    "everyone",
    "accounts_you_follow",
    "mentioned_only",
    "parent_post_author_only",
    "followers_only",
]


def is_valid_media_url(url: str) -> bool:
    """Return True if url is a well-formed http(s) URL with a non-empty host."""
    if not url or any(ch.isspace() for ch in url):
        return False
    parts = urlsplit(url)
    return parts.scheme.lower() in VALID_MEDIA_URL_SCHEMES and bool(parts.netloc)


def sanitize_topic_tag(tag: str | None) -> str | None:
    """Sanitize topic tag by stripping whitespace, hashtags, and prohibited characters."""
    if not tag:
        return None
    cleaned = tag.replace("#", "").replace(".", "").replace("&", "").strip()
    return cleaned[:MAX_TOPIC_TAG_LENGTH] if cleaned else None


def is_valid_alt_text(value: str) -> bool:
    """Return True if alt_text is within the Meta maximum length limit."""
    return len(value) <= MAX_ALT_TEXT_LENGTH


def _validate_alt_text(value: str | None) -> str | None:
    if value is not None and not is_valid_alt_text(value):
        raise ValueError(f"alt_text must be at most {MAX_ALT_TEXT_LENGTH} characters.")
    return value


class PollAttachment(BaseModel):
    """Interactive poll options attached to a text-only Threads post (2-4 options)."""

    option_a: str = Field(description="First poll option (1-25 characters)")
    option_b: str = Field(description="Second poll option (1-25 characters)")
    option_c: str | None = Field(default=None, description="Optional third poll option (1-25 characters)")
    option_d: str | None = Field(default=None, description="Optional fourth poll option (1-25 characters)")

    @field_validator("option_a", "option_b", "option_c", "option_d")
    @classmethod
    def _validate_option(cls, value: str | None) -> str | None:
        if value is None:
            return None
        stripped = value.strip()
        if not stripped:
            raise ValueError("Poll option cannot be empty or whitespace.")
        if len(stripped) > MAX_POLL_OPTION_LENGTH:
            raise ValueError(f"Poll option must be at most {MAX_POLL_OPTION_LENGTH} characters.")
        return stripped

    @model_validator(mode="after")
    def _validate_option_order(self) -> PollAttachment:
        if self.option_d is not None and self.option_c is None:
            raise ValueError("option_c must be provided when option_d is set.")
        return self

    def to_api_json(self) -> str:
        payload: dict[str, str] = {"option_a": self.option_a, "option_b": self.option_b}
        if self.option_c is not None:
            payload["option_c"] = self.option_c
        if self.option_d is not None:
            payload["option_d"] = self.option_d
        return json.dumps(payload, ensure_ascii=False)


class PostOptions(BaseModel):
    """Optional metadata and publishing controls for Threads posts."""

    topic_tag: str | None = Field(default=None, description="Topic tag attached to the post")
    reply_to_id: str | None = Field(default=None, description="Target post ID when creating a reply")
    quote_post_id: str | None = Field(default=None, description="Target post ID when quoting another post")
    reply_control: ReplyControl | None = Field(default=None, description="Who is allowed to reply")
    alt_text: str | None = Field(default=None, description="Accessibility alt text for single image/video")
    link_attachment: str | None = Field(default=None, description="Attached preview URL for text-only posts")
    poll_attachment: PollAttachment | None = Field(default=None, description="Poll options for text-only posts")
    location_id: str | None = Field(default=None, description="Location ID tagged to the post")
    is_ghost_post: bool = Field(default=False, description="Publish as a 24-hour expiring text-only ghost post")
    is_made_with_ai: bool = Field(default=False, description="Label content as AI-generated")
    enable_reply_approvals: bool = Field(default=False, description="Require manual approval for replies")
    allowlisted_country_codes: tuple[str, ...] | None = Field(
        default=None,
        description="ISO 3166-1 alpha-2 country codes allowed to view the post",
    )

    @field_validator("alt_text")
    @classmethod
    def _check_alt_text(cls, value: str | None) -> str | None:
        return _validate_alt_text(value)

    @field_validator("link_attachment")
    @classmethod
    def _check_link_attachment(cls, value: str | None) -> str | None:
        if value is not None and not is_valid_media_url(value):
            raise ValueError(f"Invalid link_attachment (must be a valid http:// or https:// URL): {value!r}")
        return value

    @field_validator("reply_to_id", "quote_post_id", "location_id")
    @classmethod
    def _check_non_blank_id(cls, value: str | None) -> str | None:
        if value is None:
            return None
        stripped = value.strip()
        if not stripped:
            raise ValueError("Identifier cannot be empty or whitespace.")
        return stripped

    @field_validator("allowlisted_country_codes")
    @classmethod
    def _check_country_codes(cls, value: tuple[str, ...] | None) -> tuple[str, ...] | None:
        if value is None:
            return None
        if not value:
            raise ValueError("allowlisted_country_codes cannot be empty when provided.")
        normalized: list[str] = []
        for code in value:
            upper = code.strip().upper()
            if len(upper) != COUNTRY_CODE_LENGTH or not upper.isascii() or not upper.isalpha():
                raise ValueError(f"Invalid ISO 3166-1 alpha-2 country code: {code!r}")
            normalized.append(upper)
        return tuple(normalized)

    def to_payload(self) -> dict[str, str]:
        payload: dict[str, str] = {}
        tag = sanitize_topic_tag(self.topic_tag)
        if tag:
            payload["topic_tag"] = tag
        str_fields: tuple[tuple[str, str | None], ...] = (
            ("reply_to_id", self.reply_to_id),
            ("quote_post_id", self.quote_post_id),
            ("reply_control", self.reply_control),
            ("alt_text", self.alt_text),
            ("link_attachment", self.link_attachment),
            ("location_id", self.location_id),
        )
        for key, val in str_fields:
            if val is not None:
                payload[key] = val
        if self.poll_attachment is not None:
            payload["poll_attachment"] = self.poll_attachment.to_api_json()
        if self.is_ghost_post:
            payload["is_ghost_post"] = "true"
        if self.is_made_with_ai:
            payload["is_made_with_ai"] = "true"
        if self.enable_reply_approvals:
            payload["enable_reply_approvals"] = "true"
        if self.allowlisted_country_codes is not None:
            payload["allowlisted_country_codes"] = json.dumps(list(self.allowlisted_country_codes))
        return payload


class CarouselMediaItem(BaseModel):
    media_type: CarouselItemMediaType = Field(description="Media type for carousel item: IMAGE or VIDEO")
    url: str = Field(description="Publicly accessible URL of the media asset")
    alt_text: str | None = Field(default=None, description="Accessibility alt text for this carousel item")

    @field_validator("url")
    @classmethod
    def _validate_url(cls, value: str) -> str:
        if not is_valid_media_url(value):
            raise ValueError(f"Invalid media URL (must be a valid http:// or https:// URL): {value!r}")
        return value

    @field_validator("alt_text")
    @classmethod
    def _check_alt_text(cls, value: str | None) -> str | None:
        return _validate_alt_text(value)


class ContainerStatus(BaseModel):
    id: str
    status: ContainerStatusState
    error_message: str | None = None


class PostCreateResult(BaseModel):
    post_id: str = Field(description="Published Threads post ID")
    container_id: str = Field(description="Underlying creation container ID")


class ThreadsPostChild(BaseModel):
    id: str


class ThreadsPostChildren(BaseModel):
    data: list[ThreadsPostChild] = Field(default_factory=list)


class ThreadsPost(BaseModel):
    id: str
    text: str | None = None
    timestamp: str | None = None
    media_type: str | None = None
    permalink: str | None = None
    media_url: str | None = None
    shortcode: str | None = None
    thumbnail_url: str | None = None
    username: str | None = None
    is_quote_post: bool | None = None
    topic_tag: str | None = None
    alt_text: str | None = None
    children: ThreadsPostChildren | None = None


class ThreadsPagingCursors(BaseModel):
    model_config = ConfigDict(extra="allow")

    before: str | None = Field(default=None, description="Cursor pointer for preceding page")
    after: str | None = Field(default=None, description="Cursor pointer for subsequent page")


class ThreadsPaging(BaseModel):
    model_config = ConfigDict(extra="allow")

    cursors: ThreadsPagingCursors | None = Field(default=None, description="Paging cursors")
    next: str | None = Field(default=None, description="Graph API endpoint URL for subsequent page")
    previous: str | None = Field(default=None, description="Graph API endpoint URL for preceding page")


class ThreadsPostPage(BaseModel):
    data: list[ThreadsPost] = Field(default_factory=list)
    paging: ThreadsPaging | None = None


class ThreadsUser(BaseModel):
    id: str
    username: str | None = None
    name: str | None = None
    threads_profile_picture_url: str | None = None
    threads_biography: str | None = None
    is_verified: bool | None = None


class QuotaConfig(BaseModel):
    quota_total: int
    quota_duration: int


class PublishingLimit(BaseModel):
    quota_usage: int = 0
    config: QuotaConfig | None = None
    reply_quota_usage: int = 0
    reply_config: QuotaConfig | None = None


class TokenInfo(BaseModel):
    model_config = ConfigDict(hide_input_in_errors=True)

    access_token: str = Field(description="OAuth access token", repr=False)
    token_type: str = Field(default="bearer", description="Token type, usually bearer")
    expires_in: int | None = Field(default=None, description="Expiration in seconds")
