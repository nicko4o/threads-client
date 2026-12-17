from __future__ import annotations

import json
from typing import Literal
from urllib.parse import urlsplit

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from threads_client.config import (
    COUNTRY_CODE_LENGTH,
    MAX_ALT_TEXT_LENGTH,
    MAX_POLL_OPTION_LENGTH,
    MAX_TEXT_ATTACHMENT_LENGTH,
    MAX_TEXT_SPOILER_ENTITIES,
    MAX_TOPIC_TAG_LENGTH,
    VALID_MEDIA_URL_SCHEMES,
)

MediaType = Literal["TEXT", "IMAGE", "VIDEO", "CAROUSEL"]
CarouselItemMediaType = Literal["IMAGE", "VIDEO"]
ContainerStatusState = Literal["EXPIRED", "ERROR", "FINISHED", "IN_PROGRESS", "PUBLISHED"]
ApprovalStatus = Literal["pending", "ignored"]
DemographicsBreakdown = Literal["country", "city", "age", "gender"]
TextEntityType = Literal["SPOILER"]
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


class TextEntity(BaseModel):
    """Text entity range applied to post text (e.g., spoiler mask)."""

    entity_type: TextEntityType = Field(default="SPOILER", description="Entity type (currently SPOILER)")
    offset: int = Field(ge=0, description="Zero-based character offset in post text")
    length: int = Field(ge=1, description="Character length of the entity range")

    def to_api_dict(self) -> dict[str, str | int]:
        return {
            "entity_type": self.entity_type,
            "offset": self.offset,
            "length": self.length,
        }


class TextAttachment(BaseModel):
    """Long-form text attachment for text-only Threads posts (up to 10,000 characters)."""

    plaintext: str = Field(description="Plaintext body of the text attachment (1-10,000 characters)")
    link_attachment_url: str | None = Field(default=None, description="Optional link URL within the text attachment")

    @field_validator("plaintext")
    @classmethod
    def _validate_plaintext(cls, value: str) -> str:
        stripped = value.strip()
        if not stripped:
            raise ValueError("plaintext cannot be empty or whitespace.")
        if len(value) > MAX_TEXT_ATTACHMENT_LENGTH:
            raise ValueError(f"plaintext must be at most {MAX_TEXT_ATTACHMENT_LENGTH} characters.")
        return value

    @field_validator("link_attachment_url")
    @classmethod
    def _validate_link_url(cls, value: str | None) -> str | None:
        if value is not None and not is_valid_media_url(value):
            raise ValueError(f"Invalid link_attachment_url (must be a valid http:// or https:// URL): {value!r}")
        return value

    def to_api_json(self) -> str:
        payload: dict[str, str] = {"plaintext": self.plaintext}
        if self.link_attachment_url is not None:
            payload["link_attachment_url"] = self.link_attachment_url
        return json.dumps(payload, ensure_ascii=False)


class GifAttachment(BaseModel):
    """GIF attachment for text-only Threads posts."""

    gif_id: str = Field(description="GIF identifier from the selected provider")
    provider: str = Field(description="GIF provider name (e.g., TENOR, GIPHY)")

    @field_validator("gif_id")
    @classmethod
    def _validate_gif_id(cls, value: str) -> str:
        stripped = value.strip()
        if not stripped:
            raise ValueError("gif_id cannot be empty or whitespace.")
        return stripped

    @field_validator("provider")
    @classmethod
    def _validate_provider(cls, value: str) -> str:
        stripped = value.strip().upper()
        if not stripped:
            raise ValueError("provider cannot be empty or whitespace.")
        return stripped

    def to_api_json(self) -> str:
        return json.dumps({"gif_id": self.gif_id, "provider": self.provider}, ensure_ascii=False)


class PostOptions(BaseModel):
    """Optional metadata and publishing controls for Threads posts."""

    topic_tag: str | None = Field(default=None, description="Topic tag attached to the post")
    reply_to_id: str | None = Field(default=None, description="Target post ID when creating a reply")
    quote_post_id: str | None = Field(default=None, description="Target post ID when quoting another post")
    reply_control: ReplyControl | None = Field(default=None, description="Who is allowed to reply")
    alt_text: str | None = Field(default=None, description="Accessibility alt text for single image/video")
    link_attachment: str | None = Field(default=None, description="Attached preview URL for text-only posts")
    poll_attachment: PollAttachment | None = Field(default=None, description="Poll options for text-only posts")
    text_attachment: TextAttachment | None = Field(default=None, description="Long-form text attachment for text posts")
    gif_attachment: GifAttachment | None = Field(default=None, description="GIF attachment for text-only posts")
    text_entities: tuple[TextEntity, ...] | None = Field(
        default=None,
        description="Text spoiler entity ranges (1-10 entities)",
    )
    is_spoiler_media: bool = Field(default=False, description="Mark image/video/carousel media as spoiler")
    location_id: str | None = Field(default=None, description="Location ID tagged to the post")
    is_ghost_post: bool = Field(default=False, description="Publish as a 24-hour expiring text-only ghost post")
    is_made_with_ai: bool = Field(default=False, description="Label content as AI-generated")
    enable_reply_approvals: bool = Field(default=False, description="Require manual approval for replies")
    crossreshare_to_ig: bool = Field(default=False, description="Cross-share post as an Instagram Story")
    crossreshare_to_ig_dark_mode: bool = Field(
        default=False,
        description="Render cross-shared Instagram Story in dark mode (requires crossreshare_to_ig=True)",
    )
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

    @field_validator("text_entities")
    @classmethod
    def _check_text_entities(cls, value: tuple[TextEntity, ...] | None) -> tuple[TextEntity, ...] | None:
        if value is None:
            return None
        if not value:
            raise ValueError("text_entities cannot be empty when provided.")
        if len(value) > MAX_TEXT_SPOILER_ENTITIES:
            raise ValueError(f"text_entities supports at most {MAX_TEXT_SPOILER_ENTITIES} entities per post.")
        return value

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

    @model_validator(mode="after")
    def _check_cross_field_constraints(self) -> PostOptions:
        if self.crossreshare_to_ig_dark_mode and not self.crossreshare_to_ig:
            raise ValueError("crossreshare_to_ig_dark_mode requires crossreshare_to_ig=True.")
        if self.text_attachment is not None and self.poll_attachment is not None:
            raise ValueError("text_attachment cannot be combined with poll_attachment.")
        if self.is_ghost_post:
            self._validate_ghost_post_constraints()
        return self

    def _validate_ghost_post_constraints(self) -> None:
        disallowed: tuple[tuple[str, bool], ...] = (
            ("reply_to_id", self.reply_to_id is not None),
            ("enable_reply_approvals", self.enable_reply_approvals),
            ("poll_attachment", self.poll_attachment is not None),
            ("text_attachment", self.text_attachment is not None),
            ("gif_attachment", self.gif_attachment is not None),
            ("link_attachment", self.link_attachment is not None),
            ("is_spoiler_media", self.is_spoiler_media),
        )
        for field_name, is_set in disallowed:
            if is_set:
                raise ValueError(f"{field_name} cannot be used with is_ghost_post=True.")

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
        if self.text_attachment is not None:
            payload["text_attachment"] = self.text_attachment.to_api_json()
        if self.gif_attachment is not None:
            payload["gif_attachment"] = self.gif_attachment.to_api_json()
        if self.text_entities is not None:
            payload["text_entities"] = json.dumps([e.to_api_dict() for e in self.text_entities])
        bool_flags: tuple[tuple[str, bool], ...] = (
            ("is_spoiler_media", self.is_spoiler_media),
            ("is_ghost_post", self.is_ghost_post),
            ("is_made_with_ai", self.is_made_with_ai),
            ("enable_reply_approvals", self.enable_reply_approvals),
            ("crossreshare_to_ig", self.crossreshare_to_ig),
            ("crossreshare_to_ig_dark_mode", self.crossreshare_to_ig_dark_mode),
        )
        for key, enabled in bool_flags:
            if enabled:
                payload[key] = "true"
        if self.allowlisted_country_codes is not None:
            payload["allowlisted_country_codes"] = json.dumps(list(self.allowlisted_country_codes))
        return payload


class CarouselMediaItem(BaseModel):
    media_type: CarouselItemMediaType = Field(description="Media type for carousel item: IMAGE or VIDEO")
    url: str = Field(description="Publicly accessible URL of the media asset")
    alt_text: str | None = Field(default=None, description="Accessibility alt text for this carousel item")
    is_spoiler_media: bool = Field(default=False, description="Mark this carousel item media as spoiler")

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


class ThreadsObjectRef(BaseModel):
    id: str


ThreadsPostChild = ThreadsObjectRef


class ThreadsPostChildren(BaseModel):
    data: list[ThreadsPostChild] = Field(default_factory=list)


class ThreadsPollAttachment(BaseModel):
    model_config = ConfigDict(extra="allow")

    option_a: str | None = None
    option_b: str | None = None
    option_c: str | None = None
    option_d: str | None = None
    option_a_votes_percentage: float | None = None
    option_b_votes_percentage: float | None = None
    option_c_votes_percentage: float | None = None
    option_d_votes_percentage: float | None = None
    total_votes: int | None = None
    expiration_timestamp: int | None = None


class ThreadsGifAttachment(BaseModel):
    model_config = ConfigDict(extra="allow")

    gif_id: str | None = None
    provider: str | None = None


class ThreadsTextAttachment(BaseModel):
    model_config = ConfigDict(extra="allow")

    plaintext: str | None = None
    link_attachment_url: str | None = None


class ThreadsPost(BaseModel):
    model_config = ConfigDict(extra="allow")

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
    quoted_post: ThreadsObjectRef | None = None
    reposted_post: ThreadsObjectRef | None = None
    root_post: ThreadsObjectRef | None = None
    replied_to: ThreadsObjectRef | None = None
    is_reply: bool | None = None
    has_replies: bool | None = None
    hide_status: str | None = None
    reply_audience: str | None = None
    topic_tag: str | None = None
    alt_text: str | None = None
    link_attachment_url: str | None = None
    poll_attachment: ThreadsPollAttachment | None = None
    gif_attachment: ThreadsGifAttachment | None = None
    text_attachment: ThreadsTextAttachment | None = None
    ghost_post_status: str | None = None
    ghost_post_expiration_timestamp: str | None = None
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
    model_config = ConfigDict(extra="allow")

    quota_usage: int = 0
    config: QuotaConfig | None = None
    reply_quota_usage: int = 0
    reply_config: QuotaConfig | None = None
    delete_quota_usage: int | None = None
    delete_config: QuotaConfig | None = None
    location_search_quota_usage: int | None = None
    location_search_config: QuotaConfig | None = None


class ThreadsLocation(BaseModel):
    model_config = ConfigDict(extra="allow")

    id: str
    name: str | None = None
    address: str | None = None
    city: str | None = None
    country: str | None = None
    latitude: float | None = None
    longitude: float | None = None
    postal_code: str | None = None


class TokenInfo(BaseModel):
    model_config = ConfigDict(hide_input_in_errors=True)

    access_token: str = Field(description="OAuth access token", repr=False)
    token_type: str = Field(default="bearer", description="Token type, usually bearer")
    expires_in: int | None = Field(default=None, description="Expiration in seconds")


def _coerce_id_str(value: object) -> object:
    if isinstance(value, bool):
        raise ValueError("Identifier must be a string or integer, not bool.")
    if isinstance(value, int):
        return str(value)
    if isinstance(value, str):
        stripped = value.strip()
        if not stripped:
            raise ValueError("Identifier cannot be empty or whitespace.")
        return stripped
    return value


class ShortLivedTokenInfo(BaseModel):
    """Short-lived OAuth token returned by POST /oauth/access_token."""

    model_config = ConfigDict(hide_input_in_errors=True)

    access_token: str = Field(description="Short-lived OAuth access token", repr=False)
    user_id: str = Field(description="Threads user ID associated with the token")

    @field_validator("user_id", mode="before")
    @classmethod
    def _normalize_user_id(cls, value: object) -> object:
        return _coerce_id_str(value)


class TokenDebugGranularScope(BaseModel):
    model_config = ConfigDict(extra="allow")

    scope: str
    target_ids: list[str] | None = None


class TokenDebugInfo(BaseModel):
    """Metadata returned by GET /debug_token."""

    model_config = ConfigDict(extra="allow")

    app_id: str | None = None
    type: str | None = None
    application: str | None = None
    data_access_expires_at: int | None = None
    expires_at: int | None = None
    is_valid: bool
    issued_at: int | None = None
    scopes: list[str] = Field(default_factory=list)
    granular_scopes: list[TokenDebugGranularScope] | None = None
    user_id: str | None = None

    @field_validator("app_id", "user_id", mode="before")
    @classmethod
    def _normalize_optional_id(cls, value: object) -> object:
        if value is None:
            return None
        return _coerce_id_str(value)


class InsightValue(BaseModel):
    model_config = ConfigDict(extra="allow")

    value: int | float
    end_time: str | None = None


class InsightBreakdownResult(BaseModel):
    model_config = ConfigDict(extra="allow")

    dimension_values: list[str] = Field(default_factory=list)
    value: int | float


class InsightBreakdown(BaseModel):
    model_config = ConfigDict(extra="allow")

    dimension_keys: list[str] = Field(default_factory=list)
    results: list[InsightBreakdownResult] = Field(default_factory=list)


class InsightTotalValue(BaseModel):
    model_config = ConfigDict(extra="allow")

    value: int | float | None = None
    breakdowns: list[InsightBreakdown] | None = None


class InsightMetric(BaseModel):
    """Single metric entry returned by Threads media or user insights endpoints."""

    model_config = ConfigDict(extra="allow")

    name: str
    period: str | None = None
    title: str | None = None
    description: str | None = None
    id: str | None = None
    values: list[InsightValue] | None = None
    total_value: InsightTotalValue | None = None

    @property
    def value(self) -> int | float | None:
        """Return total_value.value when present, otherwise the latest values entry."""
        if self.total_value is not None and self.total_value.value is not None:
            return self.total_value.value
        if self.values:
            return self.values[-1].value
        return None
