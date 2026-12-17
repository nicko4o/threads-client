from __future__ import annotations

from collections.abc import Sequence

from pydantic import ValidationError

from threads_client.config import (
    DEFAULT_MEDIA_INSIGHT_METRICS,
    DEFAULT_USER_INSIGHT_METRICS,
    FOLLOWER_DEMOGRAPHICS_METRIC,
    VALID_DEMOGRAPHICS_BREAKDOWNS,
)
from threads_client.exceptions import ThreadsAPIError, ThreadsValidationError
from threads_client.models import DemographicsBreakdown, InsightMetric
from threads_client.resources.base import BaseResource
from threads_client.transport import ParamPrimitive, QueryParamsMapping


def _format_metrics(metrics: Sequence[str] | None, default: tuple[str, ...]) -> list[str]:
    if isinstance(metrics, str):
        raise ThreadsValidationError("metrics must be a sequence of metric names, not a str.")
    selected = default if metrics is None else metrics
    cleaned = [m.strip() for m in selected if m and m.strip()]
    if not cleaned:
        raise ThreadsValidationError("metrics must contain at least one non-empty metric name.")
    return cleaned


def _validate_time_bound(value: str | int | None, field_name: str) -> str | int | None:
    if value is None:
        return None
    if isinstance(value, bool):
        raise ThreadsValidationError(f"{field_name} must be a Unix timestamp (int) or date string, not bool.")
    if isinstance(value, str):
        stripped = value.strip()
        if not stripped:
            raise ThreadsValidationError(f"{field_name} cannot be empty or whitespace.")
        return stripped
    return value


def _validate_time_range(since: str | int | None, until: str | int | None) -> tuple[str | int | None, str | int | None]:
    norm_since = _validate_time_bound(since, "since")
    norm_until = _validate_time_bound(until, "until")
    if isinstance(norm_since, int) and isinstance(norm_until, int) and norm_since > norm_until:
        raise ThreadsValidationError("since must be less than or equal to until.")
    return norm_since, norm_until


def _validate_breakdown(
    breakdown: DemographicsBreakdown | None,
    metrics: list[str],
    *,
    since: str | int | None,
    until: str | int | None,
) -> None:
    if breakdown is None:
        return
    if breakdown not in VALID_DEMOGRAPHICS_BREAKDOWNS:
        raise ThreadsValidationError(
            f"Invalid breakdown {breakdown!r}: must be one of {sorted(VALID_DEMOGRAPHICS_BREAKDOWNS)}."
        )
    if FOLLOWER_DEMOGRAPHICS_METRIC not in metrics:
        raise ThreadsValidationError(f"breakdown requires {FOLLOWER_DEMOGRAPHICS_METRIC!r} to be included in metrics.")
    if since is not None or until is not None:
        raise ThreadsValidationError("breakdown cannot be combined with since or until.")


def _parse_metrics(payload: dict[str, object], *, error_context: str) -> list[InsightMetric]:
    data = payload.get("data")
    if not isinstance(data, list):
        raise ThreadsAPIError(f"Invalid {error_context} response: {payload}")
    try:
        return [InsightMetric.model_validate(item) for item in data]
    except ValidationError as exc:
        raise ThreadsAPIError(f"Invalid {error_context} response: {exc}") from exc


class InsightsResource(BaseResource):
    """Resource managing Threads media and user-level insights metrics."""

    async def get_media(
        self,
        media_id: str,
        *,
        metrics: Sequence[str] | None = None,
    ) -> list[InsightMetric]:
        token = self._require_access_token()
        safe_id = self._validate_path_segment(media_id, "media_id")
        selected = _format_metrics(metrics, DEFAULT_MEDIA_INSIGHT_METRICS)
        url = self._resolve_url(f"{safe_id}/insights")
        params: QueryParamsMapping = {
            "metric": ",".join(selected),
            "access_token": token,
        }
        payload = await self._transport.request_json(
            "GET",
            url,
            params=params,
            extra_secrets=self._get_extra_secrets(),
        )
        return _parse_metrics(payload, error_context="media insights")

    async def get_user(
        self,
        user_id: str | None = None,
        *,
        metrics: Sequence[str] | None = None,
        since: str | int | None = None,
        until: str | int | None = None,
        breakdown: DemographicsBreakdown | None = None,
    ) -> list[InsightMetric]:
        token = self._require_access_token()
        target_uid = self._resolve_user_id(user_id)
        selected = _format_metrics(metrics, DEFAULT_USER_INSIGHT_METRICS)
        norm_since, norm_until = _validate_time_range(since, until)
        _validate_breakdown(breakdown, selected, since=norm_since, until=norm_until)

        url = self._resolve_url(f"{target_uid}/threads_insights")
        params: dict[str, ParamPrimitive] = {
            "metric": ",".join(selected),
            "access_token": token,
        }
        for key, value in (("since", norm_since), ("until", norm_until), ("breakdown", breakdown)):
            if value is not None:
                params[key] = value
        payload = await self._transport.request_json(
            "GET",
            url,
            params=params,
            extra_secrets=self._get_extra_secrets(),
        )
        return _parse_metrics(payload, error_context="user insights")
