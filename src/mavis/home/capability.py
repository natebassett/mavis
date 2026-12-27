"""Capability adapter for bounded actions against the in-memory home."""

from __future__ import annotations

from typing import Any

from mavis.capabilities import (
    Capability,
    CapabilityContractError,
    CapabilityRequest,
    CapabilityResult,
)
from mavis.home.errors import (
    HomeSimulationError,
    InvalidActionParametersError,
    InvalidHomeModelError,
    InvalidSceneError,
    UnknownDeviceError,
    UnknownSceneError,
    UnsupportedDeviceActionError,
)
from mavis.home.models import DeviceAction, _normalise_identifier
from mavis.home.rules import DeviceCommand
from mavis.home.simulator import DeviceActionResult, HomeSimulator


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
        """Execute a device action or named scene, preserving correlation."""
        if not isinstance(request, CapabilityRequest):
            raise CapabilityContractError(
                "Home capability execution requires a CapabilityRequest."
            )

        if request.capability != self.name:
            raise CapabilityContractError(
                "Home capability execution requires a request targeting 'home'."
            )

        try:
            if request.action == "apply-scene":
                return self._execute_scene(request)

            try:
                action = DeviceAction(request.action)
            except ValueError:
                return CapabilityResult.unsupported(
                    request,
                    f"Simulated home does not support action '{request.action}'.",
                )

            parameters = dict(request.parameters)
            device_id = parameters.pop("device_id", None)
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
        except UnknownSceneError as error:
            return CapabilityResult.rejected(
                request, str(error), error_code="unknown_scene"
            )
        except InvalidSceneError as error:
            return CapabilityResult.rejected(
                request, str(error), error_code="invalid_scene"
            )
        except HomeSimulationError:
            return CapabilityResult.failed(
                request,
                "Simulated home could not complete the requested action.",
                error_code="home_simulation_failed",
            )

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
            data=self._device_result_data(outcome),
        )

    def _execute_scene(self, request: CapabilityRequest) -> CapabilityResult:
        """Apply a named fixture scene; callers cannot override its commands."""
        if set(request.parameters) != {"scene_id"}:
            raise InvalidActionParametersError(
                "apply-scene expects exactly one parameter: scene_id."
            )

        try:
            scene_id = _normalise_identifier(
                request.parameters["scene_id"], "scene_id"
            )
        except InvalidHomeModelError as error:
            raise InvalidActionParametersError(str(error)) from error

        scene = self._simulator.scene_for(scene_id)
        outcome = self._simulator.perform_scene(scene)
        message = (
            f"Applied simulated scene '{scene.scene_id}'."
            if outcome.changed
            else f"Simulated scene '{scene.scene_id}' is already in the requested state."
        )
        return CapabilityResult.succeeded(
            request,
            message,
            data={
                "simulated": True,
                "scene_id": scene.scene_id,
                "changed": outcome.changed,
                "changed_device_ids": outcome.changed_device_ids,
                "results": tuple(
                    {
                        "action": result.command.action.value,
                        **self._device_result_data(result),
                    }
                    for result in outcome.results
                ),
            },
        )

    @staticmethod
    def _device_result_data(outcome: DeviceActionResult) -> dict[str, Any]:
        """Copy one device outcome into a serialisable capability payload."""
        transition = outcome.transition
        return {
            "simulated": True,
            "device_id": outcome.command.device_id,
            "state": dict(outcome.state.values),
            "changed": outcome.changed,
            "changed_fields": (
                () if transition is None else transition.changed_fields
            ),
            "previous_state": (
                None if transition is None else dict(transition.previous_state.values)
            ),
        }
