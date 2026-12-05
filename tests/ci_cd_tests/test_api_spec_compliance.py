"""Tests that responses and requests follow the Škoda public API specification."""

from unittest.mock import AsyncMock, MagicMock

import aiohttp
from aiohttp import web
from pydantic import ValidationError
import pytest

from skoda_public_api.api_layer.const import TEST_BASE_URL
from skoda_public_api.api_layer.exceptions import (
    OpenApiError,
    OpenApiServerError,
    OpenApiUnsupportedError,
)
from skoda_public_api.api_layer.open_api_client import OpenAPIClient
from skoda_public_api.api_layer.rest_api import PostEndpointResult, SkodaRestAPI
from skoda_public_api.models.charging_profiles import ChargingProfile
from skoda_public_api.models.enums import (
    AuxiliaryHeatingState,
    ChargeMode,
    ChargingErrorReason,
    ChargingState,
    LockState,
    MovementState,
    PlugConnectionState,
    VehicleDependentParameterName,
    VehicleErrorState,
    VehicleOperationName,
)
from skoda_public_api.models.vehicle import VehicleResponse

VIN = "TMBJW0NZ8SC006012"
TEST_HOST = "public.test-api.connect.skoda-auto.cz"


def _response(vehicle: dict, errors: list | None = None) -> VehicleResponse:
    """Validate a raw API response the same way the REST layer does."""
    return VehicleResponse.model_validate(
        {"vehicle": {"vin": VIN, **vehicle}, "errors": errors or []}
    )


def test_auxiliary_heating_preheating_state() -> None:
    """PREHEATING is a documented auxiliary heating state and must not fail validation."""
    response = _response({"auxiliaryHeating": {"state": "PREHEATING"}})

    assert response.vehicle.auxiliary_heating.state is AuxiliaryHeatingState.PREHEATING


def test_unknown_enum_values_fall_back_to_unknown() -> None:
    """Values added to the API later must not fail validation of the whole response."""
    response = _response(
        {
            "charging": {
                "isVehicleInSavedLocation": False,
                "status": {"state": "WAITING_FOR_TIMER"},
            },
            "parkingPosition": {"state": "TOWED"},
            "odometer": {"mileageInKm": 80421},
        },
    )

    assert response.vehicle.charging.status.state is ChargingState.UNKNOWN
    assert response.vehicle.parking_position.state is MovementState.UNKNOWN
    assert response.vehicle.odometer.mileage_in_km == 80421


def test_unknown_fallback_only_for_strings() -> None:
    """Only unrecognized strings fall back to UNKNOWN, other types still fail validation."""
    with pytest.raises(ValidationError):
        _response(
            {
                "charging": {
                    "isVehicleInSavedLocation": False,
                    "status": {"state": 5},
                }
            }
        )


def test_error_without_description() -> None:
    """The error description is optional in the specification."""
    response = _response({}, errors=[{"type": "CHARGING_UNAVAILABLE"}])

    assert response.errors[0].type is VehicleErrorState.CHARGING_UNAVAILABLE
    assert response.errors[0].description is None


def test_fuel_status_numbers() -> None:
    """Fractional numbers are accepted, whole numbers stay int."""
    response = _response(
        {
            "fuelStatus": {
                "carType": "HYBRID",
                "totalRangeInKm": 197,
                "primaryEngineRange": {
                    "engineType": "GASOLINE",
                    "currentFuelLevelInPercent": 87.5,
                    "remainingRangeInKm": 170,
                },
                "secondaryEngineRange": {
                    "engineType": "ELECTRIC",
                    "currentSoCInPercent": 39,
                    "remainingRangeInKm": 27.4,
                },
            }
        }
    )
    fuel_status = response.vehicle.fuel_status

    assert fuel_status.total_range_in_km == 197
    assert isinstance(fuel_status.total_range_in_km, int)
    assert fuel_status.primary_engine_range.current_fuel_level_in_percent == 87.5
    assert fuel_status.secondary_engine_range.remaining_range_in_km == 27.4
    assert fuel_status.secondary_engine_range.current_soc_in_percent == 39


def test_plug_state() -> None:
    """Plug connection and lock state are parsed from the charging status."""
    response = _response(
        {
            "charging": {
                "isVehicleInSavedLocation": True,
                "status": {
                    "state": "CONNECT_CABLE",
                    "plugConnectionState": "DISCONNECTED",
                    "plugLockState": "UNLOCKED",
                },
            }
        }
    )
    status = response.vehicle.charging.status

    assert status.plug_connection_state is PlugConnectionState.DISCONNECTED
    assert status.plug_lock_state is LockState.UNLOCKED


def test_charging_error_with_reason() -> None:
    """CHARGING_ERROR comes with the cause of the error."""
    response = _response(
        {
            "charging": {
                "isVehicleInSavedLocation": True,
                "status": {
                    "state": "CHARGING_ERROR",
                    "chargingErrorReason": "NO_GRID_VOLTAGE",
                    "plugConnectionState": "CONNECTED",
                },
            }
        }
    )
    status = response.vehicle.charging.status

    assert status.state is ChargingState.CHARGING_ERROR
    assert status.charging_error_reason is ChargingErrorReason.NO_GRID_VOLTAGE


def test_unknown_charging_error_reason() -> None:
    """Error reasons added to the API later fall back to UNKNOWN."""
    response = _response(
        {
            "charging": {
                "isVehicleInSavedLocation": True,
                "status": {
                    "state": "CHARGING_ERROR",
                    "chargingErrorReason": "SOME_FUTURE_REASON",
                },
            }
        }
    )

    assert (
        response.vehicle.charging.status.charging_error_reason
        is ChargingErrorReason.UNKNOWN
    )


def test_charging_without_error_reason() -> None:
    """The error reason is absent unless the vehicle reports a charging error."""
    response = _response(
        {
            "charging": {
                "isVehicleInSavedLocation": True,
                "status": {"state": "CHARGING"},
            }
        }
    )

    assert response.vehicle.charging.status.charging_error_reason is None


def test_odometer_without_timestamp() -> None:
    """The odometer timestamp is optional in the specification."""
    response = _response({"odometer": {"mileageInKm": 80421}})

    assert response.vehicle.odometer.car_captured_timestamp is None


def test_supported_operations() -> None:
    """Known operations are returned, operations added to the API later are left out."""
    response = _response(
        {
            "operations": [
                {"name": "startCharging"},
                {"name": "stopCharging"},
                {"name": "startAirConditioning"},
                {"name": "someFutureOperation"},
            ]
        }
    )

    assert response.supported_operations() == {
        VehicleOperationName.START_CHARGING,
        VehicleOperationName.STOP_CHARGING,
        VehicleOperationName.START_AIR_CONDITIONING,
    }


def test_supported_operations_unknown_without_list() -> None:
    """Without an operations list the supported operations are unknown, not empty."""
    response = _response({}, errors=[{"type": "OPERATIONS_UNAVAILABLE"}])

    assert response.supported_operations() is None


def test_supported_parameters() -> None:
    """Known vehicle-dependent parameters of an operation are returned."""
    response = _response(
        {
            "operations": [
                {
                    "name": "startAuxiliaryHeating",
                    "vehicleDependentParameters": [
                        {"name": "targetTemperature"},
                        {"name": "startMode"},
                        {"name": "someFutureParameter"},
                    ],
                },
                {"name": "startCharging", "vehicleDependentParameters": []},
            ]
        }
    )

    assert response.supported_parameters(
        VehicleOperationName.START_AUXILIARY_HEATING
    ) == {
        VehicleDependentParameterName.TARGET_TEMPERATURE,
        VehicleDependentParameterName.START_MODE,
    }
    assert response.supported_parameters(VehicleOperationName.START_CHARGING) == set()


def test_supported_parameters_unknown() -> None:
    """Without the information the supported parameters are unknown, not empty."""
    response = _response({"operations": [{"name": "startAuxiliaryHeating"}]})

    assert (
        response.supported_parameters(VehicleOperationName.START_AUXILIARY_HEATING)
        is None
    )
    assert response.supported_parameters(VehicleOperationName.STOP_CHARGING) is None
    assert (
        _response({}).supported_parameters(VehicleOperationName.START_CHARGING) is None
    )


def test_requires_spin() -> None:
    """The S-PIN is needed when any operation of the vehicle requires it."""
    response = _response(
        {
            "operations": [
                {
                    "name": "startAuxiliaryHeating",
                    "vehicleDependentParameters": [],
                    "requiresSpin": True,
                },
                {
                    "name": "startCharging",
                    "vehicleDependentParameters": [],
                    "requiresSpin": False,
                },
            ]
        }
    )

    assert response.requires_spin is True
    assert response.vehicle.operations[0].requires_spin is True
    assert response.vehicle.operations[1].requires_spin is False


@pytest.mark.parametrize(
    "vehicle",
    [
        pytest.param(
            {
                "operations": [
                    {
                        "name": "startCharging",
                        "vehicleDependentParameters": [],
                        "requiresSpin": False,
                    }
                ]
            },
            id="no_operation_requires_it",
        ),
        pytest.param(
            {"operations": [{"name": "startAuxiliaryHeating"}]},
            id="not_reported",
        ),
        pytest.param({}, id="no_operations"),
    ],
)
def test_requires_spin_false(vehicle: dict) -> None:
    """Without an operation that needs the S-PIN, it is not needed."""
    assert _response(vehicle).requires_spin is False


@pytest.mark.asyncio
async def test_start_auxiliary_heating_without_optional_fields() -> None:
    """Vehicle-dependent fields are not sent unless given."""
    client = OpenAPIClient(api_key="fake", session=MagicMock())
    client.rest_api = AsyncMock(spec=SkodaRestAPI)

    await client.start_auxiliary_heating(VIN, "1234")

    config = client.rest_api.start_auxiliary_heating.await_args.args[1]
    assert config.model_dump(by_alias=True, exclude_none=True) == {
        "spin": "1234",
        "durationInSeconds": 120,
    }


@pytest.mark.asyncio
async def test_start_auxiliary_heating_with_optional_fields() -> None:
    """Given vehicle-dependent fields are sent."""
    client = OpenAPIClient(api_key="fake", session=MagicMock())
    client.rest_api = AsyncMock(spec=SkodaRestAPI)

    await client.start_auxiliary_heating(
        VIN, "1234", start_mode="VENTILATION", target_temperature=22.0
    )

    config = client.rest_api.start_auxiliary_heating.await_args.args[1]
    assert config.model_dump(by_alias=True, exclude_none=True) == {
        "spin": "1234",
        "durationInSeconds": 120,
        "startMode": "VENTILATION",
        "targetTemperature": {"value": 22.0, "unit": "CELSIUS"},
    }


@pytest.mark.asyncio
async def test_start_air_conditioning_without_temperature() -> None:
    """Without a temperature, no target temperature is sent and the vehicle keeps its own."""
    client = OpenAPIClient(api_key="fake", session=MagicMock())
    client.rest_api = AsyncMock(spec=SkodaRestAPI)

    await client.start_air_conditioning(VIN)

    config = client.rest_api.start_air_conditioning.await_args.args[1]
    assert config.model_dump(by_alias=True, exclude_none=True) == {
        "airConditioningWithoutExternalPower": True
    }


@pytest.mark.asyncio
async def test_start_air_conditioning_with_temperature() -> None:
    """A given temperature is sent as the target temperature."""
    client = OpenAPIClient(api_key="fake", session=MagicMock())
    client.rest_api = AsyncMock(spec=SkodaRestAPI)

    await client.start_air_conditioning(VIN, 21.5)

    config = client.rest_api.start_air_conditioning.await_args.args[1]
    assert config.model_dump(by_alias=True, exclude_none=True)["targetTemperature"] == {
        "value": 21.5,
        "unit": "CELSIUS",
    }


@pytest.mark.asyncio
async def test_set_charge_limit(aresponses) -> None:
    """The charge limit is sent as a PUT with the target state of charge."""
    received: dict = {}

    async def handler(request: web.Request) -> web.Response:
        received.update(await request.json())
        return aresponses.Response(status=202)

    aresponses.add(TEST_HOST, f"/api/v1/vehicles/{VIN}/charging/limit", "PUT", handler)

    async with aiohttp.ClientSession() as session:
        client = OpenAPIClient(api_key="fake", session=session, base_url=TEST_BASE_URL)
        result = await client.set_charge_limit(VIN, 80)

    assert isinstance(result, PostEndpointResult)
    assert result.status == 202
    assert received == {"targetStateOfChargeInPercent": 80}


@pytest.mark.asyncio
async def test_set_charge_limit_rejected(aresponses) -> None:
    """A rejected charge limit surfaces as the matching OpenApiError."""
    aresponses.add(
        TEST_HOST,
        f"/api/v1/vehicles/{VIN}/charging/limit",
        "PUT",
        aresponses.Response(status=422),
    )

    async with aiohttp.ClientSession() as session:
        client = OpenAPIClient(api_key="fake", session=session, base_url=TEST_BASE_URL)
        with pytest.raises(OpenApiUnsupportedError):
            await client.set_charge_limit(VIN, 80)


@pytest.mark.asyncio
async def test_set_charge_mode(aresponses) -> None:
    """The charge mode is sent as a PUT."""
    received: dict = {}

    async def handler(request: web.Request) -> web.Response:
        received.update(await request.json())
        return aresponses.Response(status=202)

    aresponses.add(TEST_HOST, f"/api/v1/vehicles/{VIN}/charging/mode", "PUT", handler)

    async with aiohttp.ClientSession() as session:
        client = OpenAPIClient(api_key="fake", session=session, base_url=TEST_BASE_URL)
        result = await client.set_charge_mode(VIN, ChargeMode.TIMER)

    assert result.status == 202
    assert received == {"chargeMode": "TIMER"}


@pytest.mark.asyncio
async def test_set_charge_mode_unknown() -> None:
    """An unknown charge mode is rejected before anything is sent."""
    client = OpenAPIClient(api_key="fake", session=MagicMock())
    client.rest_api = AsyncMock(spec=SkodaRestAPI)

    with pytest.raises(ValueError):
        await client.set_charge_mode(VIN, ChargeMode.UNKNOWN)

    client.rest_api.set_charge_mode.assert_not_awaited()


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("command", "arg", "body"),
    [
        pytest.param(
            "set_charging_current", 13, {"maxChargingCurrentAmpere": 13}, id="ampere"
        ),
        pytest.param(
            "set_charging_current_reduced",
            True,
            {"chargingCurrent": "REDUCED"},
            id="reduced",
        ),
        pytest.param(
            "set_charging_current_reduced",
            False,
            {"chargingCurrent": "MAXIMUM"},
            id="maximum",
        ),
    ],
)
async def test_set_charging_current(aresponses, command: str, arg, body: dict) -> None:
    """The charging current is sent as a PUT with exactly one of its two fields."""
    received: dict = {}

    async def handler(request: web.Request) -> web.Response:
        received.update(await request.json())
        return aresponses.Response(status=202)

    aresponses.add(
        TEST_HOST, f"/api/v1/vehicles/{VIN}/charging/current", "PUT", handler
    )

    async with aiohttp.ClientSession() as session:
        client = OpenAPIClient(api_key="fake", session=session, base_url=TEST_BASE_URL)
        result = await getattr(client, command)(VIN, arg)

    assert result.status == 202
    assert received == body


@pytest.mark.asyncio
@pytest.mark.parametrize("ampere", [0, 6, 16, 33])
async def test_set_charging_current_not_allowed(ampere: int) -> None:
    """An ampere value the API does not accept is rejected before anything is sent."""
    client = OpenAPIClient(api_key="fake", session=MagicMock())
    client.rest_api = AsyncMock(spec=SkodaRestAPI)

    with pytest.raises(ValueError):
        await client.set_charging_current(VIN, ampere)

    client.rest_api.set_charging_current.assert_not_awaited()


CHARGING_PROFILE = {
    "id": 123456,
    "name": "Home",
    "settings": {
        "maxChargingCurrent": "MAXIMUM",
        "minBatteryStateOfCharge": {
            "enabled": True,
            "minimumBatteryStateOfChargeInPercent": 20,
        },
        "targetStateOfChargeInPercent": 80,
        "autoUnlockPlugWhenCharged": "PERMANENT",
    },
    "preferredChargingTimes": [
        {"id": 1, "enabled": True, "startTime": "22:00", "endTime": "06:00"}
    ],
    "timers": [
        {
            "id": 1,
            "enabled": True,
            "time": "07:00",
            "type": "RECURRING",
            "recurringOn": ["MONDAY", "FRIDAY"],
        }
    ],
}


@pytest.mark.asyncio
async def test_update_charging_profile(aresponses) -> None:
    """The complete profile is sent back with the changed field, to the URL of its id."""
    received: dict = {}

    async def handler(request: web.Request) -> web.Response:
        received.update(await request.json())
        return aresponses.Response(status=202)

    aresponses.add(
        TEST_HOST, f"/api/v1/vehicles/{VIN}/charging-profiles/123456", "PUT", handler
    )
    profile = ChargingProfile.model_validate(CHARGING_PROFILE)
    profile.settings.target_state_of_charge_in_percent = 90

    async with aiohttp.ClientSession() as session:
        client = OpenAPIClient(api_key="fake", session=session, base_url=TEST_BASE_URL)
        result = await client.update_charging_profile(VIN, profile)

    assert result.status == 202
    expected = {
        **CHARGING_PROFILE,
        "settings": {
            **CHARGING_PROFILE["settings"],
            "targetStateOfChargeInPercent": 90,
        },
    }
    assert received == expected


@pytest.mark.asyncio
async def test_update_charging_profile_without_timers(aresponses) -> None:
    """The API requires the timers list, so a profile without timers sends an empty one."""
    received: dict = {}

    async def handler(request: web.Request) -> web.Response:
        received.update(await request.json())
        return aresponses.Response(status=202)

    aresponses.add(
        TEST_HOST, f"/api/v1/vehicles/{VIN}/charging-profiles/7", "PUT", handler
    )
    profile = ChargingProfile.model_validate(
        {"id": 7, "name": "Work", "settings": {}, "preferredChargingTimes": []}
    )

    async with aiohttp.ClientSession() as session:
        client = OpenAPIClient(api_key="fake", session=session, base_url=TEST_BASE_URL)
        await client.update_charging_profile(VIN, profile)

    assert received == {
        "id": 7,
        "name": "Work",
        "settings": {},
        "preferredChargingTimes": [],
        "timers": [],
    }


@pytest.mark.parametrize("timers", [None, []], ids=["null", "empty"])
def test_charging_profile_without_timers(timers: list | None) -> None:
    """A profile reported with no timers has an empty list, never None."""
    profile = ChargingProfile.model_validate(
        {
            "id": 7,
            "name": "Work",
            "settings": {},
            "preferredChargingTimes": [],
            "timers": timers,
        }
    )

    assert profile.timers == []


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("status", "error"),
    [(409, OpenApiError), (502, OpenApiServerError)],
)
async def test_unexpected_status_raises(aresponses, status: int, error: type) -> None:
    """Status codes not listed in the specification are not treated as success."""
    aresponses.add(
        TEST_HOST,
        f"/api/v1/vehicles/{VIN}/charging/start",
        "POST",
        aresponses.Response(status=status),
    )

    async with aiohttp.ClientSession() as session:
        client = OpenAPIClient(api_key="fake", session=session, base_url=TEST_BASE_URL)
        with pytest.raises(error) as exc_info:
            await client.start_charging(VIN)

    assert exc_info.value.status_code == status
