#!/usr/bin/env python3

import argparse
import importlib.machinery
import importlib.util
import json
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest import mock


LOADER = importlib.machinery.SourceFileLoader(
    "oxp_tdp", str(Path(__file__).parents[1] / "oxp-tdp")
)
SPEC = importlib.util.spec_from_loader(LOADER.name, LOADER)
tdp = importlib.util.module_from_spec(SPEC)
LOADER.exec_module(tdp)


class PersistenceTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.state = Path(directory.name) / "tdp.json"
        for patch in (
            mock.patch.object(tdp, "STATE_PATH", self.state),
            mock.patch.object(tdp, "LOCK_PATH", Path(directory.name) / "lock"),
            mock.patch.object(tdp, "power_source", return_value="ac"),
            mock.patch.object(tdp, "ryzenadj_path", return_value="/test/ryzenadj"),
            mock.patch.object(tdp, "emit"),
        ):
            patch.start()
            self.addCleanup(patch.stop)

    def args(self, watts=None, restore=False, dry_run=False, fast=None, slow=None):
        return argparse.Namespace(
            watts=watts, restore=restore, dry_run=dry_run, json=True,
            fast_limit=fast, slow_limit=slow,
        )

    def run_args(self, args):
        with mock.patch.object(tdp, "parse_args", return_value=args):
            tdp.main()

    @mock.patch.object(tdp.subprocess, "run")
    def test_manual_selection_round_trips_distinct_limits(self, run):
        self.run_args(self.args(8, fast=12, slow=10))
        self.assertEqual(json.loads(self.state.read_text()), {"limits": [8, 12, 10]})
        run.reset_mock()
        self.run_args(self.args(restore=True))
        run.assert_called_once_with([
            "/test/ryzenadj", "--stapm-limit", "8000", "--fast-limit", "12000",
            "--slow-limit", "10000",
        ], check=True, timeout=10)

    @mock.patch.object(tdp.subprocess, "run", side_effect=subprocess.CalledProcessError(1, "ryzenadj"))
    def test_failed_adjustment_keeps_previous_choice(self, run):
        self.state.write_text('{"limits": [12, 12, 12]}\n')
        with self.assertRaises(subprocess.CalledProcessError):
            self.run_args(self.args(45))
        self.assertEqual(json.loads(self.state.read_text())["limits"], [12, 12, 12])

    @mock.patch.object(tdp.subprocess, "run")
    def test_battery_restore_clamps_without_forgetting_ac_choice(self, run):
        self.state.write_text('{"limits": [90, 120, 100]}\n')
        with mock.patch.object(tdp, "power_source", return_value="battery"):
            self.run_args(self.args(restore=True))
        self.assertEqual(run.call_args.args[0][2::2], ["80000", "80000", "80000"])
        self.assertEqual(json.loads(self.state.read_text())["limits"], [90, 120, 100])

    @mock.patch.object(tdp.subprocess, "run")
    def test_explicit_battery_selection_still_rejects_high_limit(self, run):
        with mock.patch.object(tdp, "power_source", return_value="battery"):
            with self.assertRaisesRegex(ValueError, "battery mode limit"):
                self.run_args(self.args(12, fast=90))
        run.assert_not_called()
        self.assertFalse(self.state.exists())

    @mock.patch.object(tdp.subprocess, "run")
    def test_missing_saved_limits_does_not_touch_hardware(self, run):
        self.run_args(self.args(restore=True))
        run.assert_not_called()
        tdp.ryzenadj_path.assert_not_called()

    @mock.patch.object(tdp.subprocess, "run")
    def test_corrupt_saved_limits_are_rejected(self, run):
        for limits in ([12, True, 12], [12, 12], [12, 121, 12], "12"):
            with self.subTest(limits=limits):
                self.state.write_text(json.dumps({"limits": limits}))
                with self.assertRaises(ValueError):
                    self.run_args(self.args(restore=True))
        run.assert_not_called()

    @mock.patch.object(tdp.subprocess, "run")
    def test_dry_run_needs_no_writable_lock_and_does_not_save(self, run):
        with mock.patch.object(tdp, "LOCK_PATH", Path("/does-not-exist/lock")):
            self.run_args(self.args(12, dry_run=True))
        run.assert_not_called()
        self.assertFalse(self.state.exists())


if __name__ == "__main__":
    unittest.main()
