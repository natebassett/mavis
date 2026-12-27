"""Capability adapter for bounded actions against the in-memory home."""

from __future__ import annotations

from typing import Any

from mavis.capabilities import (
    Capability,
    CapabilityContractError,
    CapabilityRequest,
    CapabilityResult,
    CapabilityStatus,
)
from mavis.home.errors import (
    HomeSimulationError,
    InvalidActionParametersError,
    InvalidSceneError,
    UnknownDeviceError,
    UnknownSceneError,
    UnsupportedDeviceActionError,
)
from mavis.home.models import DeviceAction
from mavis.home.rules import DeviceCommand
from mavis.home.simulator import DeviceActionResult, HomeSimulator
from mavis.validation import normalise_identifier

_ERROR_RESULTS = {
    UnsupportedDeviceActionError: (CapabilityStatus.UNSUPPORTED, "unsupported_device_action"),
    InvalidActionParametersError: (CapabilityStatus.REJECTED, "invalid_action_parameters"),
    UnknownDeviceError: (CapabilityStatus.REJECTED, "unknown_device"),
    UnknownSceneError: (CapabilityStatus.REJECTED, "unknown_scene"),
    InvalidSceneError: (CapabilityStatus.REJECTED, "invalid_scene"),
}


class HomeCapability(Capability):
    """Translate capability requests into simulated home actions."""

    def __init__(self, simulator: HomeSimulator):
        if not isinstance(simulator, HomeSimulator):
            raise CapabilityContractError("HomeCapability requires a HomeSimulator.")

        self._simulator = simulator

    @property
    def name(self) -> str:
        """Return the stable capability identifier used by the registry."""
        return "home"

    def execute(self, request: CapabilityRequest) -> CapabilityResult:
        """Execute a device action or named scene, preserving correlation."""
        if not isinstance(request, CapabilityRequest):
            raise CapabilityContractError("Home capability execution requires a CapabilityRequest.")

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
        except HomeSimulationError as error:
            for error_type, (status, code) in _ERROR_RESULTS.items():
                if isinstance(error, error_type):
                    return CapabilityResult(
                        request.request_id,
                        request.capability,
                        request.action,
                        status,
                        str(error),
                        error_code=code,
                    )
            return CapabilityResult.failed(
                request,
                "Simulated home could not complete the requested action.",
                error_code="home_simulation_failed",
            )

        if action is DeviceAction.READ_STATE:
            message = f"Read simulated state for device '{command.device_id}'."
        elif outcome.changed:
            message = (
                f"Simulated action '{action.value}' completed for device '{command.device_id}'."
            )
        else:
            message = f"Simulated device '{command.device_id}' already has the requested state."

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

        scene_id = normalise_identifier(
            request.parameters["scene_id"], "scene_id", InvalidActionParametersError
        )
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
        """Build the payload for one device outcome."""
        transition = outcome.transition
        return {
            "simulated": True,
            "device_id": outcome.command.device_id,
            "state": outcome.state.values,
            "changed": outcome.changed,
            "changed_fields": (() if transition is None else transition.changed_fields),
            "previous_state": (None if transition is None else transition.previous_state.values),
        }
