from __future__ import annotations

from typing import Literal
from urllib.parse import urlsplit

from pydantic import BaseModel, ConfigDict, Field, field_validator

from threads_client.config import VALID_MEDIA_URL_SCHEMES

MediaType = Literal["TEXT", "IMAGE", "VIDEO", "CAROUSEL"]
CarouselItemMediaType = Literal["IMAGE", "VIDEO"]
ContainerStatusState = Literal["EXPIRED", "ERROR", "FINISHED", "IN_PROGRESS", "PUBLISHED"]


def is_valid_media_url(url: str) -> bool:
    """Return True if url is a well-formed http(s) URL with a non-empty host."""
    if not url or any(ch.isspace() for ch in url):
        return False
    parts = urlsplit(url)
    return parts.scheme.lower() in VALID_MEDIA_URL_SCHEMES and bool(parts.netloc)


class CarouselMediaItem(BaseModel):
    media_type: CarouselItemMediaType = Field(description="Media type for carousel item: IMAGE or VIDEO")
    url: str = Field(description="Publicly accessible URL of the media asset")

    @field_validator("url")
    @classmethod
    def _validate_url(cls, value: str) -> str:
        if not is_valid_media_url(value):
            raise ValueError(f"Invalid media URL (must be a valid http:// or https:// URL): {value!r}")
        return value


class ContainerStatus(BaseModel):
    id: str
    status: ContainerStatusState
    error_message: str | None = None


class PostCreateResult(BaseModel):
    post_id: str = Field(description="Published Threads post ID")
    container_id: str = Field(description="Underlying creation container ID")


class ThreadsPost(BaseModel):
    id: str
    text: str | None = None
    timestamp: str | None = None
    media_type: str | None = None
    permalink: str | None = None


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


class TokenInfo(BaseModel):
    model_config = ConfigDict(hide_input_in_errors=True)

    access_token: str = Field(description="OAuth access token", repr=False)
    token_type: str = Field(default="bearer", description="Token type, usually bearer")
    expires_in: int | None = Field(default=None, description="Expiration in seconds")
