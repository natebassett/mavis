"""Capability adapter for bounded actions against the in-memory home."""

from __future__ import annotations

from app.capabilities import (
    Capability,
    CapabilityContractError,
    CapabilityRequest,
    CapabilityResult,
)
from app.home.errors import (
    HomeSimulationError,
    InvalidActionParametersError,
    UnknownDeviceError,
    UnsupportedDeviceActionError,
)
from app.home.models import DeviceAction
from app.home.rules import DeviceCommand
from app.home.simulator import HomeSimulator


class HomeCapability(Capability):
    """Translate capability requests into validated simulated device commands.

    Application composition supplies the simulator and registers this adapter
    under ``home``. It neither registers itself nor decides user permissions;
    the action lifecycle and safety policy will wrap execution in later work.
    """

    def __init__(self, simulator: HomeSimulator):
        if not isinstance(simulator, HomeSimulator):
            raise CapabilityContractError(
                "HomeCapability requires a HomeSimulator."
            )

        self._simulator = simulator

    @property
    def name(self) -> str:
        """Return the stable capability identifier used by the registry."""
        return "home"

    def execute(self, request: CapabilityRequest) -> CapabilityResult:
        """Execute one device action and preserve its request correlation."""
        if not isinstance(request, CapabilityRequest):
            raise CapabilityContractError(
                "Home capability execution requires a CapabilityRequest."
            )

        if request.capability != self.name:
            raise CapabilityContractError(
                "Home capability execution requires a request targeting 'home'."
            )

        try:
            action = DeviceAction(request.action)
        except ValueError:
            return CapabilityResult.unsupported(
                request,
                f"Simulated home does not support action '{request.action}'.",
            )

        parameters = dict(request.parameters)
        device_id = parameters.pop("device_id", None)

        try:
            command = DeviceCommand(device_id, action, parameters)
            outcome = self._simulator.perform_action(command)
        except UnsupportedDeviceActionError as error:
            return CapabilityResult.unsupported(
                request, str(error), error_code="unsupported_device_action"
            )
        except InvalidActionParametersError as error:
            return CapabilityResult.rejected(
                request, str(error), error_code="invalid_action_parameters"
            )
        except UnknownDeviceError as error:
            return CapabilityResult.rejected(
                request, str(error), error_code="unknown_device"
            )
        except HomeSimulationError:
            return CapabilityResult.failed(
                request,
                "Simulated home could not complete the device action.",
                error_code="home_simulation_failed",
            )

        transition = outcome.transition
        if action is DeviceAction.READ_STATE:
            message = f"Read simulated state for device '{command.device_id}'."
        elif outcome.changed:
            message = (
                f"Simulated action '{action.value}' completed for device "
                f"'{command.device_id}'."
            )
        else:
            message = (
                f"Simulated device '{command.device_id}' already has the "
                "requested state."
            )

        return CapabilityResult.succeeded(
            request,
            message,
            data={
                "simulated": True,
                "device_id": command.device_id,
                "state": dict(outcome.state.values),
                "changed": outcome.changed,
                "changed_fields": (
                    () if transition is None else transition.changed_fields
                ),
                "previous_state": (
                    None if transition is None else dict(transition.previous_state.values)
                ),
            },
        )
