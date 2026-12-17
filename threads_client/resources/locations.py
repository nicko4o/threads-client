from __future__ import annotations

from collections.abc import Sequence

from pydantic import ValidationError

from threads_client.config import (
    DEFAULT_LOCATION_FIELDS,
    MAX_LATITUDE,
    MAX_LONGITUDE,
    MIN_LATITUDE,
    MIN_LONGITUDE,
)
from threads_client.exceptions import ThreadsAPIError, ThreadsValidationError
from threads_client.models import ThreadsLocation
from threads_client.resources.base import BaseResource
from threads_client.transport import ParamPrimitive

__all__ = ["LocationsResource"]


def _validate_coordinates(latitude: float | None, longitude: float | None) -> None:
    if (latitude is None) != (longitude is None):
        raise ThreadsValidationError("latitude and longitude must be provided together.")
    if isinstance(latitude, bool) or isinstance(longitude, bool):
        raise ThreadsValidationError("latitude and longitude must be numeric values, not bool.")
    if latitude is not None and not (MIN_LATITUDE <= latitude <= MAX_LATITUDE):
        raise ThreadsValidationError(f"latitude must be between {MIN_LATITUDE} and {MAX_LATITUDE}.")
    if longitude is not None and not (MIN_LONGITUDE <= longitude <= MAX_LONGITUDE):
        raise ThreadsValidationError(f"longitude must be between {MIN_LONGITUDE} and {MAX_LONGITUDE}.")


class LocationsResource(BaseResource):
    """Resource managing Threads location search for location tagging."""

    async def search(
        self,
        *,
        query: str | None = None,
        latitude: float | None = None,
        longitude: float | None = None,
        fields: Sequence[str] | None = None,
    ) -> list[ThreadsLocation]:
        _validate_coordinates(latitude, longitude)
        cleaned_query: str | None = None
        if query is not None:
            cleaned_query = query.strip()
            if not cleaned_query:
                raise ThreadsValidationError("query cannot be empty or whitespace.")
        if cleaned_query is None and latitude is None:
            raise ThreadsValidationError("At least one of query or (latitude, longitude) must be provided.")

        token = self._require_access_token()
        url = self._resolve_url("location_search")
        params: dict[str, ParamPrimitive] = {
            "fields": self._format_fields(fields, DEFAULT_LOCATION_FIELDS),
            "access_token": token,
        }
        if cleaned_query is not None:
            params["q"] = cleaned_query
        if latitude is not None and longitude is not None:
            params["latitude"] = latitude
            params["longitude"] = longitude

        payload = await self._transport.request_json(
            "GET",
            url,
            params=params,
            extra_secrets=self._get_extra_secrets(),
        )
        raw_items = payload.get("data")
        if not isinstance(raw_items, list):
            raise ThreadsAPIError(f"Invalid location search response: {payload}")
        try:
            return [ThreadsLocation.model_validate(item) for item in raw_items]
        except ValidationError as exc:
            raise ThreadsAPIError(f"Invalid location search response: {exc}") from exc
