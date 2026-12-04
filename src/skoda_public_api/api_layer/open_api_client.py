from collections.abc import Awaitable
from typing import Any

from aiohttp import ClientSession

from ..models.active_ventilation import ActiveVentilation
from ..models.air_conditioning import AirConditioning
from ..models.auxiliary_heating import AuxiliaryHeating
from ..models.charging import Charging
from ..models.charging_profiles import ChargingProfile, ChargingProfiles
from ..models.configurations import (
    CHARGING_CURRENTS_AMPERE,
    ChargeModeConfiguration,
    ChargingCurrentConfiguration,
    ChargingLimitConfiguration,
    ConfigurationTargetTemperature,
    StartAirConditioningConfiguration,
    StartAuxiliaryHeatingConfiguration,
)
from ..models.driving_range import FuelStatus
from ..models.enums import ChargeMode, MaxChargeCurrentAcState
from ..models.parking_position import ParkingPosition
from ..models.vehicle import Odometer, VehicleResponse
from ..models.vehicle_status import VehicleStatus
from .const import BETA_URL
from .rest_api import PostEndpointResult, SkodaRestAPI


class OpenAPIClient:
    """Client for interacting with rest API and used in HomeAssistant."""

    def __init__(
        self, api_key: str, session: ClientSession, base_url: str = BETA_URL
    ) -> None:
        self.rest_api = SkodaRestAPI(
            api_key=api_key, session=session, base_url=base_url
        )
        self.last_headers: dict[str, Any] = {}

    @property
    def api_key_expires_at(self) -> str | None:
        """Return the expiration timestamp of the API key."""
        return self.last_headers.get("x-api-key-expires-at")

    @property
    def rate_limit_remaining(self) -> int | None:
        """Return remaining requests quota."""
        val = self.last_headers.get("ratelimit-remaining")
        return int(val) if val is not None else None

    @property
    def rate_limit_reset(self) -> int | None:
        """Return the time when the rate limit will be reset."""
        val = self.last_headers.get("ratelimit-reset")
        return int(val) if val is not None else None

    async def get_vehicle(
        self, vin: str, include: list[str] | None = None
    ) -> VehicleResponse:
        """Get the actual vehicle data and return the parsed Pydantic model."""
        endpoint_result = await self.rest_api.get_vehicle(vin, include=include)
        self.last_headers = endpoint_result.headers
        return endpoint_result.result

    async def get_vehicle_status(self, vin: str) -> VehicleStatus | None:
        endpoint_result = await self.rest_api.get_vehicle_status(vin)
        self.last_headers = endpoint_result.headers
        return endpoint_result.result

    async def get_air_conditioning(self, vin: str) -> AirConditioning:
        """Get the actual vehicle status and return the parsed Pydantic model."""
        endpoint_result = await self.rest_api.get_air_conditioning(vin)
        self.last_headers = endpoint_result.headers
        return endpoint_result.result

    async def get_parking_positions(self, vin: str) -> ParkingPosition:
        """Get the actual vehicle status and return the parsed Pydantic model."""
        endpoint_result = await self.rest_api.get_parking_positions(vin)
        self.last_headers = endpoint_result.headers
        return endpoint_result.result

    async def get_auxiliary_heating(self, vin: str) -> AuxiliaryHeating:
        """Get the actual vehicle status and return the parsed Pydantic model."""
        endpoint_result = await self.rest_api.get_auxiliary_heating(vin)
        self.last_headers = endpoint_result.headers
        return endpoint_result.result

    async def get_odometer(self, vin: str) -> Odometer:
        """Get the actual vehicle status and return the parsed Pydantic model."""
        endpoint_result = await self.rest_api.get_odometer(vin)
        self.last_headers = endpoint_result.headers
        return endpoint_result.result

    async def get_charging(self, vin: str) -> Charging:
        """Get the actual vehicle status and return the parsed Pydantic model."""
        endpoint_result = await self.rest_api.get_charging(vin)
        self.last_headers = endpoint_result.headers
        return endpoint_result.result

    async def get_active_ventilation(self, vin: str) -> ActiveVentilation:
        """Get the actual active ventilation and return the parsed Pydantic model."""
        endpoint_result = await self.rest_api.get_active_ventilation(vin)
        self.last_headers = endpoint_result.headers
        return endpoint_result.result

    async def get_fuel_status(self, vin: str) -> FuelStatus:
        """Get the actual fuel status and return the parsed Pydantic model."""
        endpoint_result = await self.rest_api.get_fuel_status(vin)
        self.last_headers = endpoint_result.headers
        return endpoint_result.result

    async def get_charging_profiles(self, vin: str) -> ChargingProfiles:
        """Get the actual charging profiles and return the parsed Pydantic model."""
        endpoint_result = await self.rest_api.get_charging_profiles(vin)
        self.last_headers = endpoint_result.headers
        return endpoint_result.result

    async def _send_command(
        self, command: Awaitable[PostEndpointResult]
    ) -> PostEndpointResult:
        """Send a command and keep its response headers, like the GET methods do."""
        result = await command
        self.last_headers = result.headers
        return result

    async def start_air_conditioning(
        self,
        vin: str,
        temperature: float | None = None,
        unit: str = "CELSIUS",
        without_external_power: bool = True,
    ) -> PostEndpointResult:
        """Starts the air conditioning for the vehicle with the given VIN.

        Without a temperature, the vehicle uses its last set target temperature.
        """
        temp_obj = None
        if temperature is not None:
            temp_obj = ConfigurationTargetTemperature(
                value=temperature,
                unit=unit,
            )

        config = StartAirConditioningConfiguration(
            target_temperature=temp_obj,
            air_conditioning_without_external_power=without_external_power,
        )
        return await self._send_command(
            self.rest_api.start_air_conditioning(vin, config)
        )

    async def stop_air_conditioning(self, vin: str) -> PostEndpointResult:
        """Stops the air_conditioning of the vehicle and return None if it was succesfull else catch an exception in HomeAssistant"""
        return await self._send_command(self.rest_api.stop_air_conditioning(vin))

    async def start_auxiliary_heating(
        self,
        vin: str,
        spin: str,
        duration_in_seconds: int = 120,
        start_mode: str | None = None,
        target_temperature: float | None = None,
        unit: str = "CELSIUS",
    ) -> PostEndpointResult:
        """Starts the auxiliary heating for the vehicle with the given VIN.

        ``start_mode`` and ``target_temperature`` are vehicle-dependent: pass them
        only when ``VehicleResponse.supported_parameters()`` lists them for
        ``startAuxiliaryHeating``. Left out, the vehicle uses its own settings.
        """
        temp_obj = None
        if target_temperature is not None:
            temp_obj = ConfigurationTargetTemperature(
                value=target_temperature,
                unit=unit,
            )

        config = StartAuxiliaryHeatingConfiguration(
            spin=spin,
            duration_in_seconds=duration_in_seconds,
            start_mode=start_mode,
            target_temperature=temp_obj,
        )
        return await self._send_command(
            self.rest_api.start_auxiliary_heating(vin, config)
        )

    async def stop_auxiliary_heating(self, vin: str) -> PostEndpointResult:
        """Stops the auxiliary_heating of the vehicle and return None if it was succesfull else catch an exception in HomeAssistant"""
        return await self._send_command(self.rest_api.stop_auxiliary_heating(vin))

    async def start_active_ventilation(self, vin: str) -> PostEndpointResult:
        """Starts the active_ventilation for the vehicle with the given VIN."""
        return await self._send_command(self.rest_api.start_active_ventilation(vin))

    async def stop_active_ventilation(self, vin: str) -> PostEndpointResult:
        """Stops the active_ventilation of the vehicle and return None if it was succesfull else catch an exception in HomeAssistant"""
        return await self._send_command(self.rest_api.stop_active_ventilation(vin))

    async def start_charging(self, vin: str) -> PostEndpointResult:
        """Starts the charging process for the vehicle with the given VIN."""
        return await self._send_command(self.rest_api.start_charging(vin))

    async def stop_charging(self, vin: str) -> PostEndpointResult:
        """Stops the charging process for the vehicle with the given VIN."""
        return await self._send_command(self.rest_api.stop_charging(vin))

    async def connect(self):
        """TODO: Implementation of connect mechanism."""
        pass

    async def disconnect(self) -> None:
        """TODO: Implementation of disconnect mechanism."""
        pass

    async def verify_spin(self, spin: str) -> bool:
        """TODO: Implementation of SPIN verification."""
        pass

    """
    ======= NOT IMPLEMENTED FUNCTIONS - CAN BE USED SOMETIME IN THE FUTURE =======
    """

    async def refresh_auxiliary_heating(self, vin: str) -> None:
        """Refreshes the auxiliary heating status of the vehicle with the given VIN."""
        pass

    async def set_seats_heating(self, vin: str) -> None:
        """Configures the seats heating settings for the vehicle with the given VIN."""
        pass

    async def start_window_heating(self, vin: str) -> None:
        """Starts the electric window heating for the vehicle with the given VIN."""
        pass

    async def stop_window_heating(self, vin: str) -> None:
        """Stops the window heating of the vehicle and return None if it was succesfull else catch an exception in HomeAssistant."""
        pass

    async def set_windows_heating(self, vin: str) -> None:
        """Configures the front and rear windows heating settings for the vehicle with the given VIN."""
        pass

    async def set_auto_unlock_plug(self, vin: str) -> None:
        """Sets the automatic unlocking behavior of the charging plug (e.g., PERMANENT or OFF) for the vehicle with the given VIN."""
        pass

    async def set_charge_limit(self, vin: str, limit: int) -> PostEndpointResult:
        """Sets the maximum charging limit in percent for the vehicle with the given VIN.

        Vehicles typically accept values between 50 and 100 in steps of 10.
        """
        config = ChargingLimitConfiguration(target_state_of_charge_in_percent=limit)
        return await self._send_command(self.rest_api.set_charging_limit(vin, config))

    async def set_charging_current(self, vin: str, ampere: int) -> PostEndpointResult:
        """Sets the maximum charging current in ampere (5, 10, 13 or 32) for the vehicle with the given VIN.

        Only for vehicles that list ``maxChargingCurrentAmpere`` in the
        ``vehicleDependentParameters`` of their ``setChargingCurrent`` operation;
        the others take ``set_charging_current_reduced()``.
        """
        if ampere not in CHARGING_CURRENTS_AMPERE:
            raise ValueError(
                f"Charging current must be one of {CHARGING_CURRENTS_AMPERE}, got {ampere}"
            )
        config = ChargingCurrentConfiguration(max_charging_current_ampere=ampere)
        return await self._send_command(self.rest_api.set_charging_current(vin, config))

    async def set_charging_current_reduced(
        self, vin: str, reduced: bool
    ) -> PostEndpointResult:
        """Sets the charging current to REDUCED (True) or MAXIMUM (False) for the vehicle with the given VIN.

        Only for vehicles that list ``chargingCurrent`` in the
        ``vehicleDependentParameters`` of their ``setChargingCurrent`` operation;
        the others take ``set_charging_current()``.
        """
        config = ChargingCurrentConfiguration(
            charging_current=MaxChargeCurrentAcState.REDUCED
            if reduced
            else MaxChargeCurrentAcState.MAXIMUM
        )
        return await self._send_command(self.rest_api.set_charging_current(vin, config))

    async def set_charge_mode(self, vin: str, mode: ChargeMode) -> PostEndpointResult:
        """Sets the charge mode for the vehicle with the given VIN.

        The modes a vehicle offers are reported in
        ``Charging.settings.available_charge_modes``.
        """
        if mode is ChargeMode.UNKNOWN:
            raise ValueError(f"Unknown charge mode: {mode}")
        config = ChargeModeConfiguration(charge_mode=mode)
        return await self._send_command(self.rest_api.set_charge_mode(vin, config))

    async def update_charging_profile(
        self, vin: str, profile: ChargingProfile
    ) -> PostEndpointResult:
        """Updates a charging profile of the vehicle with the given VIN.

        The vehicle applies the profile as a whole, so pass the complete profile
        as returned by ``get_charging_profiles()`` with the desired fields
        changed, e.g. ``profile.settings.target_state_of_charge_in_percent = 80``.
        """
        return await self._send_command(
            self.rest_api.update_charging_profile(vin, profile)
        )

    async def set_target_temperature(self, vin: str, temperature: float) -> None:
        """Sets the target temperature for AC or auxiliary heating for the vehicle with the given VIN."""
        pass

    # TODO: Add more methods for other endpoints as needed
