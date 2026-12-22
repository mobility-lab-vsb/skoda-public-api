"""Error messages must not contain the VIN or values from the API response.

Applications log these messages, and users paste their logs into public
bug reports.
"""

from unittest.mock import AsyncMock, MagicMock, patch

import aiohttp
import pytest

from skoda_public_api.api_layer.const import TEST_BASE_URL
from skoda_public_api.api_layer.exceptions import (
    OpenApiError,
    OpenApiResponseValidationError,
    OpenApiTimeoutError,
)
from skoda_public_api.api_layer.open_api_client import OpenAPIClient
from skoda_public_api.api_layer.rest_api import SkodaRestAPI

VIN = "TMBZZZ0FAKE000042"
MASKED_VIN = "***0042"
TEST_HOST = "public.test-api.connect.skoda-auto.cz"
VEHICLE_URL = f"{TEST_BASE_URL}/api/v1/vehicles/{VIN}"


@pytest.mark.asyncio
async def test_non_json_response_masks_the_vin(aresponses) -> None:
    """A response that is not JSON, like a maintenance page, names the URL without the VIN."""
    aresponses.add(
        TEST_HOST,
        f"/api/v1/vehicles/{VIN}",
        "GET",
        aresponses.Response(text="<html>Maintenance</html>", content_type="text/html"),
    )

    async with aiohttp.ClientSession() as session:
        client = OpenAPIClient(api_key="fake", session=session, base_url=TEST_BASE_URL)
        with pytest.raises(OpenApiError) as exc_info:
            await client.get_vehicle(VIN)

    assert VIN not in str(exc_info.value)
    assert MASKED_VIN in str(exc_info.value)


@pytest.mark.asyncio
async def test_get_timeout_masks_the_vin() -> None:
    """The timeout message of aiohttp contains the URL, which must not reveal the VIN."""
    session = MagicMock()
    session.get = MagicMock(
        side_effect=TimeoutError(f"Connection timeout to host {VEHICLE_URL}")
    )
    api = SkodaRestAPI(api_key="fake", session=session)

    with pytest.raises(OpenApiTimeoutError) as exc_info:
        await api._make_get_request(f"/api/v1/vehicles/{VIN}")

    assert VIN not in str(exc_info.value)
    assert MASKED_VIN in str(exc_info.value)


@pytest.mark.asyncio
async def test_command_timeout_masks_the_vin() -> None:
    """A command that times out does not reveal the VIN either."""
    session = MagicMock()
    session.request = MagicMock(
        side_effect=TimeoutError(
            f"Connection timeout to host {VEHICLE_URL}/charging/start"
        )
    )
    api = SkodaRestAPI(api_key="fake", session=session)

    with pytest.raises(OpenApiTimeoutError) as exc_info:
        await api._make_command_request(
            "POST", f"/api/v1/vehicles/{VIN}/charging/start"
        )

    assert VIN not in str(exc_info.value)
    assert MASKED_VIN in str(exc_info.value)


@pytest.mark.asyncio
async def test_command_connection_error_masks_the_vin() -> None:
    """Other client errors carry the URL too and are masked the same way."""
    session = MagicMock()
    session.request = MagicMock(
        side_effect=aiohttp.ClientConnectionError(
            f"Cannot connect to host {VEHICLE_URL}/charging/start"
        )
    )
    api = SkodaRestAPI(api_key="fake", session=session)

    with pytest.raises(OpenApiError) as exc_info:
        await api._make_command_request(
            "POST", f"/api/v1/vehicles/{VIN}/charging/start"
        )

    assert VIN not in str(exc_info.value)
    assert MASKED_VIN in str(exc_info.value)


@pytest.mark.asyncio
async def test_validation_error_leaves_out_the_response_values() -> None:
    """A response that fails validation names the field, not the data around it."""
    api = SkodaRestAPI(api_key="fake", session=AsyncMock())
    bad_json = {"vehicle": {"name": "My Superb", "licensePlate": "1AB2345"}}

    with patch.object(api, "_make_get_request", AsyncMock(return_value=(bad_json, {}))):
        with pytest.raises(OpenApiResponseValidationError) as exc_info:
            await api.get_vehicle(VIN)

    message = str(exc_info.value)
    assert "1 validation error(s): vehicle.vin: Field required" in message
    assert "1AB2345" not in message
    assert "My Superb" not in message
    assert "errors.pydantic.dev" not in message
