"""Tests for the CLI."""

import json
from unittest.mock import AsyncMock

from asyncclick.testing import CliRunner
from pydantic import ValidationError
import pytest

from skoda_public_api.api_layer.exceptions import OpenApiAuthenticationError
from skoda_public_api.api_layer.open_api_client import OpenAPIClient
from skoda_public_api.api_layer.rest_api import PostEndpointResult
from skoda_public_api.cli import cli
from skoda_public_api.cli.operations import (
    start_air_conditioning,
    start_auxiliary_heating,
)
from skoda_public_api.cli.utils import print_json, print_yaml
from skoda_public_api.models.enums import ChargeMode
from skoda_public_api.models.vehicle import Odometer

VIN = "DMBGF9NY3NF032963"

GET_COMMANDS = [
    ("get-vehicle-status", "get_vehicle_status"),
    ("get-air-conditioning", "get_air_conditioning"),
    ("get-parking-position", "get_parking_positions"),
    ("get-auxiliary-heating", "get_auxiliary_heating"),
    ("get-odometer", "get_odometer"),
    ("get-charging", "get_charging"),
    ("get-active-ventilation", "get_active_ventilation"),
    ("get-charging-profiles", "get_charging_profiles"),
    ("get-fuel-status", "get_fuel_status"),
]

SIMPLE_OPERATIONS = [
    ("stop-air-conditioning", "stop_air_conditioning"),
    ("stop-auxiliary-heating", "stop_auxiliary_heating"),
    ("start-active-ventilation", "start_active_ventilation"),
    ("stop-active-ventilation", "stop_active_ventilation"),
    ("start-charging", "start_charging"),
    ("stop-charging", "stop_charging"),
]


@pytest.mark.asyncio
async def test_cli_without_api_key_is_a_usage_error() -> None:
    """Invoking without --api-key (and without SKODA_API_KEY) fails before any network access."""
    runner = CliRunner()
    result = await runner.invoke(
        cli,
        ["--endpoint", "test", "get-vehicle", VIN],
        env={},
    )
    assert result.exit_code != 0
    assert "--api-key" in result.output


@pytest.mark.asyncio
async def test_cli_get_vehicle_test_endpoint(aresponses) -> None:
    """Full CLI invocation for get-vehicle against the test endpoint.

    The HTTP layer is mocked with aresponses: no real outgoing request is made.
    """
    aresponses.add(
        "public.test-api.connect.skoda-auto.cz",
        f"/api/v1/vehicles/{VIN}",
        "GET",
        aresponses.Response(
            text=json.dumps({"vehicle": {"vin": VIN}}),
            status=200,
            content_type="application/json",
        ),
    )
    runner = CliRunner()
    result = await runner.invoke(
        cli,
        ["--api-key", "dummy", "--endpoint", "test", "get-vehicle", VIN],
        env={},
    )
    assert result.exit_code == 0, result.output
    assert VIN in result.output


@pytest.mark.asyncio
async def test_cli_api_key_from_environment(aresponses) -> None:
    """The API key can also be provided via the SKODA_API_KEY environment variable."""
    aresponses.add(
        "public.test-api.connect.skoda-auto.cz",
        f"/api/v1/vehicles/{VIN}",
        "GET",
        aresponses.Response(
            text=json.dumps({"vehicle": {"vin": VIN}}),
            status=200,
            content_type="application/json",
        ),
    )
    runner = CliRunner()
    result = await runner.invoke(
        cli,
        ["--endpoint", "test", "get-vehicle", VIN],
        env={"SKODA_API_KEY": "dummy"},
    )
    assert result.exit_code == 0, result.output
    assert VIN in result.output


@pytest.mark.asyncio
@pytest.mark.parametrize(("command", "method"), GET_COMMANDS)
async def test_get_commands_call_client(command: str, method: str) -> None:
    """Every GET command calls the matching client method with the VIN."""
    mock = AsyncMock(spec=OpenAPIClient)
    getattr(mock, method).return_value = None
    runner = CliRunner()
    result = await runner.invoke(
        cli.commands[command],
        [VIN],
        obj={"client": mock, "print": print_json},
    )
    assert result.exit_code == 0, result.output
    assert '"status": "ok"' in result.output
    getattr(mock, method).assert_awaited_once_with(VIN)


@pytest.mark.asyncio
async def test_get_vehicle_without_include() -> None:
    mock = AsyncMock(spec=OpenAPIClient)
    mock.get_vehicle.return_value = None
    runner = CliRunner()
    result = await runner.invoke(
        cli.commands["get-vehicle"],
        [VIN],
        obj={"client": mock, "print": print_json},
    )
    assert result.exit_code == 0, result.output
    mock.get_vehicle.assert_awaited_once_with(VIN, None)


@pytest.mark.asyncio
async def test_get_vehicle_with_include() -> None:
    mock = AsyncMock(spec=OpenAPIClient)
    mock.get_vehicle.return_value = None
    runner = CliRunner()
    result = await runner.invoke(
        cli.commands["get-vehicle"],
        [VIN, "--include", "status", "--include", "charging"],
        obj={"client": mock, "print": print_json},
    )
    assert result.exit_code == 0, result.output
    mock.get_vehicle.assert_awaited_once_with(VIN, ["status", "charging"])


@pytest.mark.asyncio
async def test_get_command_prints_model_as_camel_case_json() -> None:
    mock = AsyncMock(spec=OpenAPIClient)
    mock.get_odometer.return_value = Odometer(
        mileage_in_km=12345,
        car_captured_timestamp=None,
    )
    runner = CliRunner()
    result = await runner.invoke(
        cli.commands["get-odometer"],
        [VIN],
        obj={"client": mock, "print": print_json},
    )
    assert result.exit_code == 0, result.output
    assert '"mileageInKm": 12345' in result.output


@pytest.mark.asyncio
@pytest.mark.parametrize(("command", "method"), SIMPLE_OPERATIONS)
async def test_simple_operations_call_client(command: str, method: str) -> None:
    """Every simple POST command calls the matching client method and prints the result."""
    mock = AsyncMock(spec=OpenAPIClient)
    getattr(mock, method).return_value = PostEndpointResult(
        url=f"/api/v1/vehicles/{VIN}",
        status=200,
        headers={},
    )
    runner = CliRunner()
    result = await runner.invoke(
        cli.commands[command],
        [VIN],
        obj={"client": mock, "print": print_json},
    )
    assert result.exit_code == 0, result.output
    assert '"status": 200' in result.output
    getattr(mock, method).assert_awaited_once_with(VIN)


@pytest.mark.asyncio
async def test_start_air_conditioning_defaults() -> None:
    mock = AsyncMock(spec=OpenAPIClient)
    mock.start_air_conditioning.return_value = PostEndpointResult(
        url=f"/api/v1/vehicles/{VIN}/air-conditioning/start",
        status=200,
        headers={},
    )
    runner = CliRunner()
    result = await runner.invoke(
        start_air_conditioning,
        [VIN, "--temperature", "21"],
        obj={"client": mock, "print": print_json},
    )
    assert result.exit_code == 0, result.output
    mock.start_air_conditioning.assert_awaited_once_with(VIN, 21.0, "CELSIUS", True)


@pytest.mark.asyncio
async def test_start_air_conditioning_without_temperature() -> None:
    mock = AsyncMock(spec=OpenAPIClient)
    mock.start_air_conditioning.return_value = PostEndpointResult(
        url=f"/api/v1/vehicles/{VIN}/air-conditioning/start",
        status=202,
        headers={},
    )
    runner = CliRunner()
    result = await runner.invoke(
        start_air_conditioning,
        [VIN],
        obj={"client": mock, "print": print_json},
    )
    assert result.exit_code == 0, result.output
    mock.start_air_conditioning.assert_awaited_once_with(VIN, None, "CELSIUS", True)


@pytest.mark.asyncio
async def test_set_charge_limit() -> None:
    mock = AsyncMock(spec=OpenAPIClient)
    mock.set_charge_limit.return_value = PostEndpointResult(
        url=f"/api/v1/vehicles/{VIN}/charging/limit",
        status=202,
        headers={},
    )
    runner = CliRunner()
    result = await runner.invoke(
        cli.commands["set-charge-limit"],
        [VIN, "80"],
        obj={"client": mock, "print": print_json},
    )
    assert result.exit_code == 0, result.output
    mock.set_charge_limit.assert_awaited_once_with(VIN, 80)


@pytest.mark.asyncio
async def test_set_charge_limit_out_of_range() -> None:
    mock = AsyncMock(spec=OpenAPIClient)
    runner = CliRunner()
    result = await runner.invoke(
        cli.commands["set-charge-limit"],
        [VIN, "150"],
        obj={"client": mock, "print": print_json},
    )
    assert result.exit_code != 0
    mock.set_charge_limit.assert_not_awaited()


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("command", "arg", "method", "expected"),
    [
        ("set-charging-current", "10", "set_charging_current", 10),
        ("set-charging-current-reduced", "on", "set_charging_current_reduced", True),
        ("set-charging-current-reduced", "off", "set_charging_current_reduced", False),
    ],
)
async def test_set_charging_current(
    command: str, arg: str, method: str, expected
) -> None:
    mock = AsyncMock(spec=OpenAPIClient)
    getattr(mock, method).return_value = PostEndpointResult(
        url=f"/api/v1/vehicles/{VIN}/charging/current",
        status=202,
        headers={},
    )
    runner = CliRunner()
    result = await runner.invoke(
        cli.commands[command],
        [VIN, arg],
        obj={"client": mock, "print": print_json},
    )
    assert result.exit_code == 0, result.output
    getattr(mock, method).assert_awaited_once_with(VIN, expected)


@pytest.mark.asyncio
async def test_set_charging_current_not_allowed() -> None:
    mock = AsyncMock(spec=OpenAPIClient)
    runner = CliRunner()
    result = await runner.invoke(
        cli.commands["set-charging-current"],
        [VIN, "16"],
        obj={"client": mock, "print": print_json},
    )
    assert result.exit_code != 0
    mock.set_charging_current.assert_not_awaited()


@pytest.mark.asyncio
async def test_set_charge_mode() -> None:
    mock = AsyncMock(spec=OpenAPIClient)
    mock.set_charge_mode.return_value = PostEndpointResult(
        url=f"/api/v1/vehicles/{VIN}/charging/mode",
        status=202,
        headers={},
    )
    runner = CliRunner()
    result = await runner.invoke(
        cli.commands["set-charge-mode"],
        [VIN, "TIMER"],
        obj={"client": mock, "print": print_json},
    )
    assert result.exit_code == 0, result.output
    mock.set_charge_mode.assert_awaited_once_with(VIN, ChargeMode.TIMER)


@pytest.mark.asyncio
@pytest.mark.parametrize("mode", ["UNKNOWN", "SOME_FUTURE_MODE"])
async def test_set_charge_mode_invalid(mode: str) -> None:
    mock = AsyncMock(spec=OpenAPIClient)
    runner = CliRunner()
    result = await runner.invoke(
        cli.commands["set-charge-mode"],
        [VIN, mode],
        obj={"client": mock, "print": print_json},
    )
    assert result.exit_code != 0
    mock.set_charge_mode.assert_not_awaited()


@pytest.mark.asyncio
async def test_update_charging_profile() -> None:
    mock = AsyncMock(spec=OpenAPIClient)
    mock.update_charging_profile.return_value = PostEndpointResult(
        url=f"/api/v1/vehicles/{VIN}/charging-profiles/7",
        status=202,
        headers={},
    )
    profile = {
        "id": 7,
        "name": "Work",
        "settings": {"targetStateOfChargeInPercent": 80},
        "preferredChargingTimes": [],
        "timers": [],
    }
    runner = CliRunner()
    result = await runner.invoke(
        cli.commands["update-charging-profile"],
        [VIN, "-"],
        input=json.dumps(profile),
        obj={"client": mock, "print": print_json},
    )
    assert result.exit_code == 0, result.output
    mock.update_charging_profile.assert_awaited_once()
    vin, sent_profile = mock.update_charging_profile.await_args.args
    assert vin == VIN
    assert sent_profile.id == 7
    assert sent_profile.settings.target_state_of_charge_in_percent == 80


@pytest.mark.asyncio
async def test_update_charging_profile_invalid_file() -> None:
    mock = AsyncMock(spec=OpenAPIClient)
    runner = CliRunner()
    result = await runner.invoke(
        cli.commands["update-charging-profile"],
        [VIN, "-"],
        input=json.dumps({"name": "Work"}),
        obj={"client": mock, "print": print_json},
    )
    assert result.exit_code != 0
    mock.update_charging_profile.assert_not_awaited()


@pytest.mark.asyncio
async def test_start_air_conditioning_with_options() -> None:
    mock = AsyncMock(spec=OpenAPIClient)
    mock.start_air_conditioning.return_value = PostEndpointResult(
        url=f"/api/v1/vehicles/{VIN}/air-conditioning/start",
        status=200,
        headers={},
    )
    runner = CliRunner()
    result = await runner.invoke(
        start_air_conditioning,
        [VIN, "--temperature", "21.5", "--unit", "FAHRENHEIT", "--with-external-power"],
        obj={"client": mock, "print": print_json},
    )
    assert result.exit_code == 0, result.output
    mock.start_air_conditioning.assert_awaited_once_with(VIN, 21.5, "FAHRENHEIT", False)


@pytest.mark.asyncio
async def test_start_auxiliary_heating_defaults() -> None:
    mock = AsyncMock(spec=OpenAPIClient)
    mock.start_auxiliary_heating.return_value = PostEndpointResult(
        url=f"/api/v1/vehicles/{VIN}/auxiliary-heating/start",
        status=200,
        headers={},
    )
    runner = CliRunner()
    result = await runner.invoke(
        start_auxiliary_heating,
        [VIN, "--spin", "1234"],
        obj={"client": mock, "print": print_json},
    )
    assert result.exit_code == 0, result.output
    mock.start_auxiliary_heating.assert_awaited_once_with(
        VIN, "1234", 120, None, None, "CELSIUS"
    )


@pytest.mark.asyncio
async def test_start_auxiliary_heating_with_options() -> None:
    mock = AsyncMock(spec=OpenAPIClient)
    mock.start_auxiliary_heating.return_value = PostEndpointResult(
        url=f"/api/v1/vehicles/{VIN}/auxiliary-heating/start",
        status=200,
        headers={},
    )
    runner = CliRunner()
    result = await runner.invoke(
        start_auxiliary_heating,
        [
            VIN,
            "--spin",
            "1234",
            "--duration",
            "60",
            "--start-mode",
            "VENTILATION",
            "--temperature",
            "21.5",
            "--unit",
            "FAHRENHEIT",
        ],
        obj={"client": mock, "print": print_json},
    )
    assert result.exit_code == 0, result.output
    mock.start_auxiliary_heating.assert_awaited_once_with(
        VIN, "1234", 60, "VENTILATION", 21.5, "FAHRENHEIT"
    )


@pytest.mark.asyncio
async def test_handle_request_prints_error_and_continues() -> None:
    """OpenApiError is printed as an error object and does not fail the command."""
    mock = AsyncMock(spec=OpenAPIClient)
    mock.get_vehicle_status.side_effect = OpenApiAuthenticationError()
    runner = CliRunner()
    result = await runner.invoke(
        cli.commands["get-vehicle-status"],
        [VIN],
        obj={"client": mock, "print": print_json},
    )
    assert result.exit_code == 0, result.output
    assert '"error": "OpenApiAuthenticationError"' in result.output
    assert '"status_code": 401' in result.output


@pytest.mark.asyncio
async def test_handle_request_prints_validation_error() -> None:
    """A pydantic ValidationError is printed as an error object instead of crashing."""
    mock = AsyncMock(spec=OpenAPIClient)
    mock.get_vehicle_status.side_effect = ValidationError.from_exception_data(
        "VehicleResponse",
        [
            {
                "type": "enum",
                "loc": ("errors", 0, "type"),
                "input": "FUEL_STATUS_DISABLED",
                "msg": "Input should be 'FOO' or 'BAR'",
                "ctx": {"expected": "'FOO' or 'BAR'"},
            }
        ],
    )
    runner = CliRunner()
    result = await runner.invoke(
        cli.commands["get-vehicle-status"],
        [VIN],
        obj={"client": mock, "print": print_json},
    )
    assert result.exit_code == 0, result.output
    assert '"error": "ValidationError"' in result.output
    assert '"status_code": null' in result.output


@pytest.mark.asyncio
async def test_yaml_output() -> None:
    mock = AsyncMock(spec=OpenAPIClient)
    mock.stop_charging.return_value = PostEndpointResult(
        url=f"/api/v1/vehicles/{VIN}/charging/stop",
        status=200,
        headers={},
    )
    runner = CliRunner()
    result = await runner.invoke(
        cli.commands["stop-charging"],
        [VIN],
        obj={"client": mock, "print": print_yaml},
    )
    assert result.exit_code == 0, result.output
    assert "status: 200" in result.output
