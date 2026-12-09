# skoda-public-api

[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)
[![Python](https://img.shields.io/badge/python-3.11%2B-blue.svg)](pyproject.toml)
![PyPi](https://img.shields.io/pypi/v/skoda-public-api?label=latest%20pypi)
![Downloads PyPi](https://img.shields.io/pypi/dm/skoda-public-api)

Asynchronous Python library for the Škoda public API, developed by [Mobility Lab @ VSB](https://github.com/mobility-lab-vsb) — Technical University of Ostrava. It provides typed access to connected-vehicle data (status, odometer, charging, climate, fuel, parking position) and remote vehicle control (climate, charging, ventilation) for Škoda vehicles.

It is built on [`aiohttp`](https://docs.aiohttp.org/) and [`pydantic`](https://docs.pydantic.dev/), and ships both as a library and as a standalone CLI (`skodactl`).

This works with Škoda vehicles with a Škoda Connect account. Different models of vehicles result in different types of attributes provided by the server.

This version targets **API v1.3.0** of the [Škoda public API](https://public.api.connect.skoda-auto.cz/docs).

## Installation

```sh
pip install skoda-public-api
```

## As a library

```python
import asyncio

from aiohttp import ClientSession

from skoda_public_api.api_layer.open_api_client import OpenAPIClient


async def main() -> None:
    async with ClientSession() as session:
        client = OpenAPIClient(api_key="XXX", session=session)

        vehicle = await client.get_vehicle("TMBJX7NY4PM054321")
        print(vehicle.vehicle.name)

        charging = await client.get_charging("TMBJX7NY4PM054321")
        print(charging.status.battery.state_of_charge_in_percent)


asyncio.run(main())
```

Every response is a typed `pydantic` model — see [`src/skoda_public_api/models`](src/skoda_public_api/models) for the full data model, and [`src/skoda_public_api/api_layer/open_api_client.py`](src/skoda_public_api/api_layer/open_api_client.py) for the full list of available reads (vehicle status, odometer, charging, air conditioning, auxiliary heating, active ventilation, fuel status, parking position, charging profiles) and remote actions (start/stop charging, charging current, charge limit, charge mode, charging profiles, air conditioning, auxiliary heating, active ventilation).

A charging profile is always updated as a whole: take it from `get_charging_profiles()`, change the fields you need and send the complete profile back:

```python
profiles = await client.get_charging_profiles("TMBJX7NY4PM054321")
profile = profiles.profiles[0]
profile.settings.target_state_of_charge_in_percent = 80
await client.update_charging_profile("TMBJX7NY4PM054321", profile)
```

Which remote actions a vehicle actually supports is reported by the API: `VehicleResponse.supported_operations()` returns them, and `VehicleResponse.supported_capabilities()` tells which data the vehicle provides. Some request fields are vehicle-dependent and may only be sent when the vehicle supports them: `VehicleResponse.supported_parameters()` lists them per operation, e.g. `targetTemperature` and `startMode` of `startAuxiliaryHeating`. `VehicleResponse.requires_spin` tells whether any operation of the vehicle needs the user's S-PIN; `VehicleOperation.requires_spin` tells it per operation.

### Handling a failed request

When a request fails, the library raises an `OpenApiError` subclass containing response headers and problem details if available:

```python
import asyncio

from skoda_public_api.api_layer.exceptions import OpenApiRateLimitError

try:
    await client.start_charging("TMBJX7NY4PM054321")
except OpenApiRateLimitError as error:
    if error.problem_type == "rate-limit-exceeded":
        # The quota of the key is used up; wait for the window to replenish.
        await asyncio.sleep(error.retry_after or 3600)
    elif error.problem_type == "vehicle-not-accepting-requests":
        # The vehicle declined the operation, e.g. because its battery is too low.
        await asyncio.sleep(error.retry_after or 300)
    else:
        raise
```

## As CLI

The library ships with a command line interface called `skodactl`, which is useful for manually
testing the API endpoints. Install it together with the CLI dependencies:

```sh
pip install "skoda-public-api[cli]"
```

You authenticate with your API key, either via the `--api-key` option or the `SKODA_API_KEY`
environment variable, and address a vehicle by its VIN:

```sh
skodactl --api-key XXX get-vehicle TMBJX7NY4PM054321
```

By default, the CLI talks to the production endpoint. Point it at the public test endpoint with
`--endpoint test`, switch to YAML output with `--format yaml`, or log HTTP requests and responses
with `--trace`:

```sh
skodactl --api-key XXX --endpoint test get-vehicle-status TMBJX7NY4PM054321
SKODA_API_KEY=XXX skodactl --format yaml --trace get-charging TMBJX7NY4PM054321
```

Remote operations can be started as well:

```sh
skodactl --api-key XXX start-air-conditioning TMBJX7NY4PM054321 --temperature 21
skodactl --api-key XXX set-charge-limit TMBJX7NY4PM054321 80
skodactl --api-key XXX set-charge-mode TMBJX7NY4PM054321 TIMER
skodactl --api-key XXX set-charging-current TMBJX7NY4PM054321 10
skodactl --api-key XXX set-charging-current-reduced TMBJX7NY4PM054321 on
skodactl --api-key XXX update-charging-profile TMBJX7NY4PM054321 profile.json
```

Run `skodactl --help` for the full list of commands and options.

## Development

Development uses [uv](https://docs.astral.sh/uv/). Clone the repository, create the virtual environment
with the package in editable mode, the CLI extra, and the test and development dependencies from the
committed `uv.lock`, then install the git hooks and run the tests:

```sh
uv sync
uv run prek install
uv run pytest tests/ci_cd_tests/
```

Without uv, pip 25.1 or newer installs the same dependencies (resolved from `pyproject.toml`, not the lockfile)
into the active virtual environment:

```sh
pip install -e . --group dev
prek install
pytest tests/ci_cd_tests/
```

After changing dependencies in `pyproject.toml`, run `uv lock` and commit the updated `uv.lock`; CI installs
with `uv sync --locked` and fails when the lockfile is out of date.

Code is formatted and linted with [ruff](https://docs.astral.sh/ruff/), run through
[prek](https://github.com/j178/prek) (a drop-in replacement for `pre-commit`). The hooks run on every
commit; to check the whole repository, as CI does, run:

```sh
uv run prek run --all-files
```

## License

Distributed under the MIT License. See [`LICENSE`](LICENSE) for details.
