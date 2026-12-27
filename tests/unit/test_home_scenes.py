"""Scene definitions, fixture validation, and atomic simulator execution."""

from __future__ import annotations

import unittest
from dataclasses import FrozenInstanceError
from unittest.mock import patch

from mavis.home import (
    DeviceAction,
    DeviceActionRules,
    DeviceCommand,
    DigitalHomeFixture,
    HomeSimulationError,
    HomeSimulator,
    InvalidActionParametersError,
    InvalidDeviceStateError,
    InvalidSceneError,
    Scene,
    SceneResult,
    UnknownDeviceError,
    UnknownSceneError,
    UnsupportedDeviceActionError,
    create_default_fixture,
)


def lamp_power(power: bool = True) -> DeviceCommand:
    return DeviceCommand("living-room-lamp", DeviceAction.SET_POWER, {"power": power})


class SceneDefinitionTests(unittest.TestCase):
    def setUp(self) -> None:
        self.fixture = create_default_fixture()

    def test_scene_normalises_identity_and_copies_commands(self) -> None:
        commands = [lamp_power()]
        scene = Scene(" MOVIE-TIME ", " Movie Time ", commands)
        commands.clear()

        self.assertEqual("movie-time", scene.scene_id)
        self.assertEqual("Movie Time", scene.name)
        self.assertEqual((lamp_power(),), scene.commands)
        with self.assertRaises(FrozenInstanceError):
            scene.name = "Changed"
        with self.assertRaises(TypeError):
            scene.commands[0].parameters["power"] = False

    def test_invalid_scene_shapes_are_rejected(self) -> None:
        cases = (
            ("invalid id", "Scene", (lamp_power(),)),
            (None, "Scene", (lamp_power(),)),
            ("scene", " ", (lamp_power(),)),
            ("scene", None, (lamp_power(),)),
            ("scene", "Scene", ()),
            ("scene", "Scene", None),
            ("scene", "Scene", "not commands"),
            ("scene", "Scene", (object(),)),
            ("scene", "Scene", (DeviceCommand("living-room-lamp", DeviceAction.READ_STATE),)),
        )
        for scene_id, name, commands in cases:
            with self.subTest(scene_id=scene_id, name=name, commands=commands):
                with self.assertRaises(InvalidSceneError):
                    Scene(scene_id, name, commands)

    def test_same_action_cannot_repeat_but_different_actions_can_share_a_device(self) -> None:
        with self.assertRaises(InvalidSceneError):
            Scene("conflict", "Conflict", (lamp_power(), lamp_power(False)))

        scene = Scene(
            "dim",
            "Dim",
            (
                lamp_power(),
                DeviceCommand("living-room-lamp", DeviceAction.SET_BRIGHTNESS, {"brightness": 35}),
            ),
        )
        scene.validate_for_home(self.fixture.home)
        self.assertEqual(2, len(scene.commands))

    def test_fixture_rejects_unknown_targets_unsupported_actions_and_bad_parameters(self) -> None:
        invalid_commands = (
            DeviceCommand("missing-device", DeviceAction.SET_POWER, {"power": True}),
            DeviceCommand("living-room-sensor", DeviceAction.SET_POWER, {"power": True}),
            DeviceCommand("living-room-lamp", DeviceAction.SET_BRIGHTNESS, {"brightness": 101}),
            DeviceCommand("entrance-door-lock", DeviceAction.SET_LOCK_STATE, {"locked": "yes"}),
        )
        for command in invalid_commands:
            with self.subTest(command=command):
                scene = Scene("invalid", "Invalid", (lamp_power(), command))
                with self.assertRaises(InvalidSceneError):
                    DigitalHomeFixture(self.fixture.home, self.fixture.initial_states, (scene,))

    def test_fixture_rejects_invalid_catalogs_and_duplicate_scene_ids(self) -> None:
        scene = Scene("sample", "Sample", (lamp_power(),))
        for scenes in (None, "scenes", (object(),), (scene, scene)):
            with self.subTest(scenes=scenes):
                with self.assertRaises(InvalidSceneError):
                    DigitalHomeFixture(self.fixture.home, self.fixture.initial_states, scenes)
        with self.assertRaises(InvalidSceneError):
            scene.validate_for_home(None)

    def test_fixture_catalog_is_copied_and_optional(self) -> None:
        scenes = [Scene("sample", "Sample", (lamp_power(),))]
        fixture = DigitalHomeFixture(self.fixture.home, self.fixture.initial_states, scenes)
        scenes.clear()

        self.assertEqual(1, len(fixture.scenes))
        self.assertEqual(fixture.scenes[0], fixture.scene_for(" SAMPLE "))
        self.assertIsNone(fixture.scene_for("absent"))
        self.assertEqual(
            (), DigitalHomeFixture(self.fixture.home, self.fixture.initial_states).scenes
        )

    def test_default_scene_catalog_is_fresh_and_deterministic(self) -> None:
        other = create_default_fixture()

        self.assertEqual(self.fixture.scenes, other.scenes)
        self.assertIsNot(self.fixture.scenes[0], other.scenes[0])
        self.assertEqual(("movie-time", "bedtime"), tuple(s.scene_id for s in other.scenes))
        for scene in other.scenes:
            self.assertGreater(len({c.device_id for c in scene.commands}), 1)


class SceneSimulatorTests(unittest.TestCase):
    def setUp(self) -> None:
        self.fixture = create_default_fixture()
        self.simulator = HomeSimulator(self.fixture)

    def test_scene_lookup_normalises_identity_and_raises_typed_errors(self) -> None:
        self.assertEqual("movie-time", self.simulator.scene_for(" MOVIE-TIME ").scene_id)
        for scene_id in ("absent", "invalid id", None):
            with self.subTest(scene_id=scene_id):
                with self.assertRaises(UnknownSceneError):
                    self.simulator.scene_for(scene_id)

    def test_scene_prepares_ordered_changes_using_staged_state(self) -> None:
        self.simulator.perform_action(
            DeviceCommand("kitchen-main-light", DeviceAction.SET_POWER, {"power": True})
        )
        before = self.simulator.snapshot()
        scene = self.simulator.scene_for("movie-time")

        result = self.simulator.perform_scene(scene)

        self.assertTrue(result.changed)
        self.assertEqual(scene.commands, tuple(r.command for r in result.results))
        self.assertEqual(("living-room-lamp", "kitchen-main-light"), result.changed_device_ids)
        power_result, brightness_result, kitchen_result = result.results
        self.assertEqual({"power": True, "brightness": 0}, dict(power_result.state.values))
        self.assertEqual(power_result.state, brightness_result.transition.previous_state)
        self.assertEqual({"power": True, "brightness": 35}, dict(brightness_result.state.values))
        self.assertFalse(kitchen_result.state.values["power"])
        for device_id in ("living-room-sensor", "bedroom-light", "entrance-door-lock"):
            self.assertEqual(before[device_id], self.simulator.state_for(device_id))

    def test_repeating_scene_is_a_successful_no_op(self) -> None:
        scene = self.simulator.scene_for("movie-time")
        self.simulator.perform_scene(scene)
        before = self.simulator.snapshot()

        result = self.simulator.perform_scene(scene)

        self.assertFalse(result.changed)
        self.assertEqual((), result.changed_device_ids)
        self.assertTrue(all(not r.changed for r in result.results))
        self.assertEqual(before, self.simulator.snapshot())

    def test_invalid_later_commands_leave_all_live_state_unchanged(self) -> None:
        cases = (
            (DeviceCommand("missing", DeviceAction.SET_POWER, {"power": True}), UnknownDeviceError),
            (
                DeviceCommand("living-room-sensor", DeviceAction.SET_POWER, {"power": True}),
                UnsupportedDeviceActionError,
            ),
            (
                DeviceCommand("living-room-lamp", DeviceAction.SET_BRIGHTNESS, {"brightness": 101}),
                InvalidActionParametersError,
            ),
        )
        before = self.simulator.snapshot()
        for command, error_type in cases:
            with self.subTest(command=command):
                scene = Scene("late-error", "Late Error", (lamp_power(), command))
                with self.assertRaises(error_type):
                    self.simulator.perform_scene(scene)
                self.assertEqual(before, self.simulator.snapshot())

    def test_runtime_failure_after_first_prepared_command_does_not_commit(self) -> None:
        before = self.simulator.snapshot()
        scene = self.simulator.scene_for("movie-time")
        original = DeviceActionRules.state_changes_for
        prepared = []

        def fail_later(device, command):
            prepared.append(command)
            if len(prepared) == 2:
                raise HomeSimulationError("simulated preparation failure")
            return original(device, command)

        with patch.object(DeviceActionRules, "state_changes_for", side_effect=fail_later):
            with self.assertRaises(HomeSimulationError):
                self.simulator.perform_scene(scene)

        self.assertEqual(list(scene.commands[:2]), prepared)
        self.assertEqual(before, self.simulator.snapshot())

    def test_invalid_prepared_state_is_rejected_before_any_commit(self) -> None:
        before = self.simulator.snapshot()
        scene = self.simulator.scene_for("movie-time")
        with patch.object(
            DeviceActionRules,
            "state_changes_for",
            side_effect=[{"power": True}, {"brightness": 101}],
        ):
            with self.assertRaises(InvalidDeviceStateError):
                self.simulator.perform_scene(scene)
        self.assertEqual(before, self.simulator.snapshot())

    def test_unexpected_preparation_and_result_errors_do_not_commit(self) -> None:
        before = self.simulator.snapshot()
        scene = self.simulator.scene_for("movie-time")
        with patch.object(
            DeviceActionRules,
            "state_changes_for",
            side_effect=[{"power": True}, RuntimeError("programming error")],
        ):
            with self.assertRaises(RuntimeError):
                self.simulator.perform_scene(scene)
        self.assertEqual(before, self.simulator.snapshot())

        with patch("mavis.home.simulator.SceneResult", side_effect=InvalidSceneError("bad result")):
            with self.assertRaises(InvalidSceneError):
                self.simulator.perform_scene(scene)
        self.assertEqual(before, self.simulator.snapshot())

    def test_scene_changes_do_not_mutate_fixture_other_instance_or_old_result(self) -> None:
        other = HomeSimulator(self.fixture)
        result = self.simulator.perform_scene(self.simulator.scene_for("movie-time"))
        self.simulator.perform_action(lamp_power(False))

        self.assertTrue(result.results[0].state.values["power"])
        self.assertFalse(self.fixture.state_for("living-room-lamp").values["power"])
        self.assertFalse(other.state_for("living-room-lamp").values["power"])
        with self.assertRaises(TypeError):
            result.results[0].state.values["power"] = False

    def test_scene_results_require_all_outcomes_in_order_and_are_immutable(self) -> None:
        result = self.simulator.perform_scene(self.simulator.scene_for("movie-time"))
        for outcomes in (
            None,
            (object(),),
            (),
            result.results[:-1],
            tuple(reversed(result.results)),
        ):
            with self.subTest(outcomes=outcomes):
                with self.assertRaises(InvalidSceneError):
                    SceneResult(result.scene, outcomes)
        with self.assertRaises(InvalidSceneError):
            SceneResult(None, result.results)

        outcomes = list(result.results)
        copied = SceneResult(result.scene, outcomes)
        outcomes.clear()
        self.assertEqual(result.results, copied.results)
        with self.assertRaises(FrozenInstanceError):
            copied.results = ()

    def test_simulator_rejects_untyped_scene_without_changing_state(self) -> None:
        before = self.simulator.snapshot()
        with self.assertRaises(InvalidSceneError):
            self.simulator.perform_scene({"scene_id": "movie-time"})
        self.assertEqual(before, self.simulator.snapshot())


if __name__ == "__main__":
    unittest.main()
