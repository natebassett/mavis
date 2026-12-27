"""Capability adapter for bounded actions against the in-memory home."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from mavis.capabilities import (
    Capability,
    CapabilityContractError,
    CapabilityPreview,
    CapabilityRequest,
    CapabilityResult,
    CapabilityStatus,
    PlannedStep,
    Source,
)
from mavis.home.errors import (
    DeviceUnavailableError,
    HomeSimulationError,
    InvalidActionParametersError,
    InvalidSceneError,
    UnknownDeviceError,
    UnknownHomeActionError,
    UnknownSceneError,
    UnsupportedDeviceActionError,
)
from mavis.home.models import DeviceAction
from mavis.home.rules import DeviceActionRules, DeviceCommand
from mavis.home.scenes import Scene
from mavis.home.simulator import DeviceActionResult, HomeSimulator
from mavis.home.wording import describe_change, describe_command, describe_no_change, describe_state
from mavis.validation import normalise_identifier

_ERROR_RESULTS = {
    UnknownHomeActionError: (CapabilityStatus.UNSUPPORTED, "action_unsupported"),
    UnsupportedDeviceActionError: (CapabilityStatus.UNSUPPORTED, "unsupported_device_action"),
    InvalidActionParametersError: (CapabilityStatus.REJECTED, "invalid_action_parameters"),
    UnknownDeviceError: (CapabilityStatus.REJECTED, "unknown_device"),
    UnknownSceneError: (CapabilityStatus.REJECTED, "unknown_scene"),
    InvalidSceneError: (CapabilityStatus.REJECTED, "invalid_scene"),
    DeviceUnavailableError: (CapabilityStatus.FAILED, "device_unavailable"),
}


class HomeCapability(Capability):
    """Translate capability requests into simulated home actions."""

    def __init__(self, simulator: HomeSimulator, saved_scene: Callable[[str], Scene] | None = None):
        """Control a home.

        Args:
            simulator: The home.
            saved_scene: Finds a taught routine by scene ID, or raises like
                ``HomeSimulator.scene_for``. Without it, there are none.
        """
        if not isinstance(simulator, HomeSimulator):
            raise CapabilityContractError("HomeCapability requires a HomeSimulator.")

        self._simulator = simulator
        self._saved_scene = saved_scene or simulator.scene_for

    @property
    def name(self) -> str:
        """Return the stable capability identifier used by the registry."""
        return "home"

    def preview(self, request: CapabilityRequest) -> CapabilityPreview:
        """List every device command the request would run."""

        def list_steps(target: DeviceCommand | Scene) -> CapabilityPreview:
            if isinstance(target, Scene):
                outcomes = self._simulator.preview_scene(target).results
            else:
                outcomes = (self._simulator.preview_action(target),)
            steps = tuple(self._planned_step(outcome) for outcome in outcomes)
            return CapabilityPreview(request.request_id, steps)

        outcome = self._attempt(request, list_steps)
        if isinstance(outcome, CapabilityPreview):
            return outcome
        return CapabilityPreview(request.request_id, refusal=outcome)

    def execute(self, request: CapabilityRequest) -> CapabilityResult:
        """Execute a device action or named scene, preserving correlation."""

        def run(target: DeviceCommand | Scene) -> CapabilityResult:
            if isinstance(target, Scene):
                return self._apply_scene(request, target)
            return self._run_command(request, target)

        return self._attempt(request, run)

    def _attempt[T](
        self, request: CapabilityRequest, act: Callable[[DeviceCommand | Scene], T]
    ) -> T | CapabilityResult:
        """Act on what the request names, turning expected home errors into results."""
        if not isinstance(request, CapabilityRequest):
            raise CapabilityContractError("The home capability requires a CapabilityRequest.")

        if request.capability != self.name:
            raise CapabilityContractError(
                "The home capability requires a request targeting 'home'."
            )

        try:
            return act(self._target_of(request))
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
                "The simulated home could not complete the requested action.",
                error_code="home_simulation_failed",
            )

    def _target_of(self, request: CapabilityRequest) -> DeviceCommand | Scene:
        """Read the device command or scene a request names."""
        if request.action == "apply-scene":
            # Callers name a scene; they cannot supply or change its commands.
            if set(request.parameters) != {"scene_id"}:
                raise InvalidActionParametersError(
                    "apply-scene expects exactly one parameter: scene_id."
                )
            scene_id = normalise_identifier(
                request.parameters["scene_id"], "scene_id", InvalidActionParametersError
            )
            # Only Mavis's own code can say that a request is a routine. A language model that
            # names one is therefore looking among the built-in scenes, and finds nothing.
            is_routine = request.source is Source.ROUTINE
            return (self._saved_scene if is_routine else self._simulator.scene_for)(scene_id)

        try:
            action = DeviceAction(request.action)
        except ValueError as error:
            raise UnknownHomeActionError(
                f"The home does not support action '{request.action}'."
            ) from error

        parameters = dict(request.parameters)
        return DeviceCommand(parameters.pop("device_id", None), action, parameters)

    def _planned_step(self, outcome: DeviceActionResult) -> PlannedStep:
        command, transition = outcome.command, outcome.transition
        device = self._simulator.device_for(command.device_id)
        changed_fields = () if transition is None else transition.changed_fields
        return PlannedStep(
            action=command.action.value,
            target=command.device_id,
            summary=describe_command(device, command),
            risk=DeviceActionRules.risk_of(device, command),
            read_only=command.action is DeviceAction.READ_STATE,
            parameters=command.parameters,
            changes={key: outcome.state.values[key] for key in changed_fields},
        )

    def _run_command(self, request: CapabilityRequest, command: DeviceCommand) -> CapabilityResult:
        outcome = self._simulator.perform_action(command)
        device, state = self._simulator.device_for(command.device_id), outcome.state.values
        if outcome.changed:
            message = describe_change(device, command, state)
        elif command.action is DeviceAction.READ_STATE:
            message = describe_state(device, state)
        else:
            message = describe_no_change(device, command)
        return CapabilityResult.succeeded(request, message, self._device_result_data(outcome))

    def _apply_scene(self, request: CapabilityRequest, scene: Scene) -> CapabilityResult:
        outcome = self._simulator.perform_scene(scene)
        names = [self._simulator.device_for(item).name for item in outcome.changed_device_ids]
        message = (
            f"{scene.name} is set. Changed: {', '.join(names)}."
            if names
            else f"{scene.name} is already set."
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
