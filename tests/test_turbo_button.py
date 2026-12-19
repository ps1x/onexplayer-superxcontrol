#!/usr/bin/env python3

import importlib.util
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock


MODULE_PATH = Path(__file__).parents[1] / "contrib/power/oxp-turbo-tdp.py"
SPEC = importlib.util.spec_from_file_location("oxp_turbo_button", MODULE_PATH)
turbo = importlib.util.module_from_spec(SPEC)
assert SPEC.loader is not None
sys.modules[SPEC.name] = turbo
SPEC.loader.exec_module(turbo)


class ConfigTests(unittest.TestCase):
    def load(self, contents):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "turbo.conf"
            path.write_text(contents, encoding="utf-8")
            return turbo.load_config(path)

    def test_toggle_configuration(self):
        config = self.load(
            """
[general]
behavior = toggle
firmware_action = false
states = quiet, fast
initial_state = quiet

[state quiet]
power_profile = power-saver
tdp = 8, 12, 10
led = blue
command = logger quiet

[state fast]
power_profile = performance
tdp = 45, 45, 45
led = red
command = logger fast
"""
        )
        self.assertEqual(config.behavior, "toggle")
        self.assertFalse(config.firmware_action)
        self.assertEqual(config.states[0].tdp, (8, 12, 10))
        self.assertEqual(config.states[1].power_profile, "performance")

    def test_volume_brightness_without_states(self):
        config = self.load("[general]\nbehavior = volume-brightness\n")
        self.assertIsNone(config.states)
        self.assertEqual(turbo.config_from_dict(turbo.config_as_dict(config)), config)

    def test_volume_brightness_preserves_profiles(self):
        config = turbo.load_config(MODULE_PATH.with_name("oxp-turbo-button.conf"))
        payload = turbo.config_as_dict(config)
        payload["behavior"] = "volume-brightness"
        restored = self.load(turbo.render_config(turbo.config_from_dict(payload)))
        self.assertEqual(turbo.config_as_dict(restored), payload)

    def test_brightness_switch(self):
        with tempfile.TemporaryDirectory() as directory:
            attr = Path(directory) / "brightness"
            with mock.patch.object(turbo, "BRIGHTNESS_MODE", attr):
                turbo.set_brightness_mode(True)
                self.assertEqual(attr.read_text(), "1\n")
                turbo.set_brightness_mode(False)
                self.assertEqual(attr.read_text(), "0\n")

    def test_command_allows_percent_characters(self):
        config = self.load(
            """
[general]
behavior = command
firmware_action = false
command = date +%s
"""
        )
        self.assertEqual(config.command, "date +%s")
        self.assertIsNone(config.states)

    def test_rejects_out_of_range_tdp(self):
        with self.assertRaisesRegex(ValueError, "between 3 and 80 W"):
            self.load(
                """
[general]
behavior = toggle
states = low, high

[state low]
power_profile = power-saver
tdp = 2, 10, 10

[state high]
power_profile = performance
tdp = 80, 80, 81
"""
            )

    def test_json_round_trip_preserves_toggle_settings(self):
        original = turbo.config_from_dict(
            {
                "behavior": "toggle",
                "firmware_action": False,
                "command": "",
                "initial_state": "fast",
                "states": [
                    {
                        "name": "quiet",
                        "power_profile": "power-saver",
                        "tdp": None,
                        "led": "blue",
                        "command": "logger quiet",
                    },
                    {
                        "name": "fast",
                        "power_profile": "performance",
                        "tdp": [45, 50, 45],
                        "led": "red",
                        "command": "logger fast",
                    },
                ],
            }
        )
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "turbo.conf"
            path.write_text(turbo.render_config(original), encoding="utf-8")
            restored = turbo.load_config(path)
        self.assertEqual(turbo.config_as_dict(restored), turbo.config_as_dict(original))

    def test_json_rejects_multiline_root_command(self):
        payload = turbo.config_as_dict(turbo.load_config(
            Path(__file__).parents[1] / "contrib/power/oxp-turbo-button.conf"
        ))
        payload["states"][0]["command"] = "safe\ninjected = value"
        with self.assertRaisesRegex(ValueError, "must fit on one line"):
            turbo.config_from_dict(payload)


class ActionTests(unittest.TestCase):
    def test_daemon_without_input_exits_promptly_on_sigterm(self):
        # Exercise real signal delivery: an interrupted time.sleep(60) resumes
        # sleeping on Python, exceeding Fedora's service stop timeout.
        script = f'''
import importlib.util
import os
import signal
import sys
import threading
from pathlib import Path
from types import SimpleNamespace
spec = importlib.util.spec_from_file_location("turbo", {str(MODULE_PATH)!r})
turbo = importlib.util.module_from_spec(spec)
sys.modules[spec.name] = turbo
spec.loader.exec_module(turbo)
turbo.parse_args = lambda: SimpleNamespace(
    write_config_json=None, config=None, check_config=False, print_config_json=False)
turbo.load_config = lambda path: turbo.ButtonConfig("command", True, "true", None, None)
turbo.wait_for_firmware_attr = lambda: Path("unused")
turbo.set_firmware_action = lambda *args: None
def no_input():
    raise FileNotFoundError()
turbo.find_input_device = no_input
turbo.notify_ready = lambda: threading.Timer(
    0.05, lambda: os.kill(os.getpid(), signal.SIGTERM)).start()
turbo.main()
'''
        result = subprocess.run(
            [sys.executable, "-c", script], capture_output=True, text=True, timeout=2
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("no userspace button events", result.stdout)

    def test_invalid_saved_state_uses_configured_initial_state(self):
        states = (
            turbo.ToggleState("low", "power-saver", (8, 10, 8), "unchanged", ""),
            turbo.ToggleState("high", "performance", (45, 45, 45), "unchanged", ""),
        )
        with tempfile.TemporaryDirectory() as directory:
            state_file = Path(directory) / "state"
            state_file.write_text("removed-state\n", encoding="utf-8")
            with mock.patch.object(turbo, "STATE_FILE", state_file):
                selected = turbo.read_state(states, "high")
        self.assertEqual(selected.name, "high")

    @mock.patch.object(turbo, "run_command")
    @mock.patch.object(turbo, "apply_limits")
    @mock.patch.object(turbo.subprocess, "run")
    def test_apply_state_runs_profile_tdp_led_and_command(
        self, subprocess_run, apply_limits, run_command
    ):
        state = turbo.ToggleState("fast", "performance", (45, 50, 45), "red", "notify")
        turbo.apply_state(state)

        subprocess_run.assert_has_calls(
            [
                mock.call(
                    [str(turbo.CPU_PROFILE_HELPER), "set", "performance"], check=True
                ),
                mock.call([str(turbo.RGB_HELPER), "red"], check=True),
            ]
        )
        apply_limits.assert_called_once_with((45, 50, 45))
        run_command.assert_called_once_with("notify", state)

    @mock.patch.object(turbo.subprocess, "run")
    def test_unchanged_state_skips_helpers(self, subprocess_run):
        state = turbo.ToggleState("custom", "unchanged", None, "unchanged", "")
        turbo.apply_state(state)
        subprocess_run.assert_not_called()

    @mock.patch.object(turbo, "run_command")
    @mock.patch.object(turbo, "apply_limits")
    @mock.patch.object(turbo.subprocess, "run")
    def test_boot_preserves_newer_manual_cpu_and_tdp_choices(
        self, subprocess_run, apply_limits, run_command
    ):
        state = turbo.ToggleState("fast", "performance", (45, 50, 45), "red", "notify")
        with tempfile.TemporaryDirectory() as directory:
            cpu = Path(directory) / "cpu"
            tdp = Path(directory) / "tdp"
            cpu.write_text("ultra\n")
            tdp.write_text('{"limits": [12, 12, 12]}\n')
            with mock.patch.object(turbo, "CPU_STATE_FILE", cpu), mock.patch.object(
                turbo, "TDP_STATE_FILE", tdp
            ):
                turbo.apply_state(state, run_state_command=False, restore_saved=True)
        subprocess_run.assert_has_calls([
            mock.call([str(turbo.TDP_HELPER), "--restore"], check=True),
            mock.call([str(turbo.RGB_HELPER), "red"], check=True),
        ])
        self.assertEqual(subprocess_run.call_count, 2)
        apply_limits.assert_not_called()
        run_command.assert_not_called()

    @mock.patch.object(turbo, "apply_limits")
    @mock.patch.object(turbo.subprocess, "run")
    def test_first_boot_without_manual_choices_applies_turbo_defaults(
        self, subprocess_run, apply_limits
    ):
        state = turbo.ToggleState("fast", "performance", (45, 50, 45), "unchanged", "")
        with tempfile.TemporaryDirectory() as directory:
            with mock.patch.object(turbo, "CPU_STATE_FILE", Path(directory) / "cpu"), mock.patch.object(
                turbo, "TDP_STATE_FILE", Path(directory) / "tdp"
            ):
                turbo.apply_state(state, run_state_command=False, restore_saved=True)
        subprocess_run.assert_called_once_with(
            [str(turbo.CPU_PROFILE_HELPER), "set", "performance"], check=True
        )
        apply_limits.assert_called_once_with((45, 50, 45))

    @mock.patch.object(turbo.subprocess, "run")
    def test_button_uses_persistent_tdp_helper_with_distinct_limits(self, subprocess_run):
        turbo.apply_limits((8, 12, 10))
        self.assertEqual(subprocess_run.call_args.args[0], [
            str(turbo.TDP_HELPER), "8", "--fast-limit", "12", "--slow-limit", "10",
        ])


if __name__ == "__main__":
    unittest.main()
