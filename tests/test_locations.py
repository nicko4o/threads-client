from __future__ import annotations

import pytest
import respx

from threads_client import ThreadsClient
from threads_client.exceptions import ThreadsAPIError, ThreadsAuthenticationError, ThreadsValidationError


@respx.mock
async def test_search_locations_by_query_and_coordinates(base_url: str, access_token: str) -> None:
    route = respx.get(f"{base_url}/location_search").respond(
        200,
        json={
            "data": [
                {
                    "id": "loc_101",
                    "name": "Taipei 101",
                    "city": "Taipei",
                    "country": "TW",
                    "latitude": 25.033964,
                    "longitude": 121.564468,
                    "postal_code": "110",
                }
            ]
        },
    )

    async with ThreadsClient(access_token=access_token) as client:
        results = await client.locations.search(query="Taipei 101")
        assert len(results) == 1
        assert results[0].id == "loc_101"
        assert results[0].name == "Taipei 101"
        assert results[0].country == "TW"

        await client.locations.search(
            query="Taipei",
            latitude=25.033964,
            longitude=121.564468,
            fields=("id", "name"),
        )
        await client.locations.search(latitude=25.033964, longitude=121.564468)

    assert route.calls[0].request.url.params["q"] == "Taipei 101"
    second_params = route.calls[1].request.url.params
    assert second_params["q"] == "Taipei"
    assert second_params["latitude"] == "25.033964"
    assert second_params["longitude"] == "121.564468"
    assert second_params["fields"] == "id,name"
    third_params = route.calls[2].request.url.params
    assert "q" not in third_params
    assert third_params["latitude"] == "25.033964"
    assert third_params["longitude"] == "121.564468"


@respx.mock
async def test_search_locations_validation_and_errors(base_url: str, access_token: str) -> None:
    async with ThreadsClient() as unauth_client:
        with pytest.raises(ThreadsAuthenticationError, match="Access token is required"):
            await unauth_client.locations.search(query="Taipei")

    async with ThreadsClient(access_token=access_token) as client:
        with pytest.raises(ThreadsValidationError, match="At least one of query"):
            await client.locations.search()
        with pytest.raises(ThreadsValidationError, match="query cannot be empty"):
            await client.locations.search(query="   ")
        with pytest.raises(ThreadsValidationError, match="must be provided together"):
            await client.locations.search(latitude=25.0)
        with pytest.raises(ThreadsValidationError, match="must be provided together"):
            await client.locations.search(longitude=121.0)
        with pytest.raises(ThreadsValidationError, match="must be numeric values, not bool"):
            await client.locations.search(latitude=True, longitude=121.0)
        with pytest.raises(ThreadsValidationError, match="latitude must be between"):
            await client.locations.search(latitude=95.0, longitude=121.0)
        with pytest.raises(ThreadsValidationError, match="longitude must be between"):
            await client.locations.search(latitude=25.0, longitude=200.0)

    respx.get(f"{base_url}/location_search").respond(200, json={"data": "bad"})
    async with ThreadsClient(access_token=access_token) as client:
        with pytest.raises(ThreadsAPIError, match="Invalid location search response"):
            await client.locations.search(query="Taipei")

    respx.get(f"{base_url}/location_search").respond(200, json={"data": [{"name": "missing_id"}]})
    async with ThreadsClient(access_token=access_token) as client:
        with pytest.raises(ThreadsAPIError, match="Invalid location search response"):
            await client.locations.search(query="Taipei")
