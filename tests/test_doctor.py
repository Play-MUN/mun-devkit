# Copyright 2026 Iván Moreno Mendoza
# SPDX-License-Identifier: Apache-2.0

"""`mdk doctor` tells apart the three states of the container runtime: not
installed, installed and not running, and running without the SDK
environment built. Each has a different next step.

The runtime is a stand-in here: a `docker` first on PATH that answers as
the real one does in each state."""

import contextlib
import io
import os
import shutil
import subprocess  # nosec B404: runs mdk as a developer would
import sys
from unittest import mock

from support import MUN_OS, ROOT, Scratch

from mdk import cli, container, osrepo, pack
from mdk.errors import MdkError

# What MUN OS's card tool raises for a program it does not find; its sentence is the tool's own.
CARD_ERROR = osrepo.mun_card(MUN_OS).errors.CardError("tool_missing", "the card tool's own sentence")

STOPPED = """#!/bin/sh
echo "failed to connect to the docker API at unix:///var/run/docker.sock; check if the path is correct and if the daemon is running" >&2
exit 1
"""
RUNNING_WITHOUT_IMAGE = """#!/bin/sh
[ "$1" = info ] && { echo 29.0.0; exit 0; }
echo "Error response from daemon: No such image" >&2
exit 1
"""
RUNNING_WITH_IMAGE = "#!/bin/sh\nexit 0\n"


class Doctor(Scratch):
    def runtime(self, script: str) -> dict:
        """An environment whose `docker` is `script`."""
        (self.scratch / "bin").mkdir(exist_ok=True)
        program = self.scratch / "bin" / "docker"
        program.write_text(script, encoding="utf-8")
        program.chmod(0o755)
        return dict(os.environ, PATH=f"{self.scratch / 'bin'}{os.pathsep}{os.environ['PATH']}")

    def doctor(self, environment: dict) -> str:
        done = subprocess.run(  # nosec B603: this Python and this repository's mdk, no shell, with arguments the test wrote
            [sys.executable, str(ROOT / "mdk"), "doctor"], capture_output=True, text=True, env=environment)
        return next((line for line in done.stdout.splitlines() if "SDK environment" in line or "runtime" in line),
                    done.stdout + done.stderr)

    def test_a_runtime_that_is_not_running_is_said_to_be_stopped_not_unbuilt(self):
        line = self.doctor(self.runtime(STOPPED))
        self.assertTrue(line.startswith("stopped"), line)
        self.assertIn("not running", line)
        self.assertNotIn("env build", line)

    def test_a_running_runtime_without_the_environment_asks_for_the_build(self):
        line = self.doctor(self.runtime(RUNNING_WITHOUT_IMAGE))
        self.assertTrue(line.startswith("not built"), line)
        self.assertIn("mdk env build", line)

    def test_a_running_runtime_with_the_environment_is_ok(self):
        self.assertTrue(self.doctor(self.runtime(RUNNING_WITH_IMAGE)).startswith("ok"))

    def test_no_runtime_at_all_is_absent(self):
        # A PATH with nothing on it: this Python is started by its own path,
        # and doctor reports whatever else it then lacks without stopping.
        empty = self.scratch / "empty"
        empty.mkdir()
        line = self.doctor(dict(os.environ, PATH=str(empty)))
        self.assertTrue(line.startswith("absent"), line)

    def test_what_needs_the_environment_says_why_it_cannot_run(self):
        with mock.patch.dict(os.environ, self.runtime(STOPPED)):
            with self.assertRaises(MdkError) as raised:
                container.require_image()
        self.assertEqual(raised.exception.code, "E-ENV-RUNTIME")
        with mock.patch.dict(os.environ, self.runtime(RUNNING_WITHOUT_IMAGE)):
            with self.assertRaises(MdkError) as raised:
                container.require_image()
        self.assertEqual(raised.exception.code, "E-ENV")

    def test_an_engine_s_build_says_which_of_them_it_is_before_it_fetches_anything(self):
        for engine in ("godot", "godot3"):
            for state, script, code in (("stopped", STOPPED, "E-ENV-RUNTIME"), ("not built", RUNNING_WITHOUT_IMAGE, "E-ENV")):
                with self.subTest(engine=engine, runtime=state):
                    done = subprocess.run(  # nosec B603: sh by the full path which() found, and this repository's recipe
                        [shutil.which("sh") or "/bin/sh", str(ROOT / "engines" / engine / "template" / "build.sh")],
                        capture_output=True, text=True, env=self.runtime(script), timeout=60)
                    self.assertEqual((done.returncode, done.stdout), (1, ""), done.stderr)
                    self.assertTrue(done.stderr.startswith(f"{code}  "), done.stderr)
                    self.assertEqual("mdk env build" in done.stderr, code == "E-ENV", done.stderr)

    def test_doctor_and_pack_notice_each_missing_disk_tool(self):
        image = osrepo.mun_card(MUN_OS).image
        for program in ("mke2fs", "debugfs", "dumpe2fs", "e2fsck"):
            def find(name, missing=program):
                if name == missing:
                    raise CARD_ERROR
                return name

            with self.subTest(missing=program), mock.patch.object(image, "find_tool", find), \
                    mock.patch.object(image, "tool_version", return_value="test"), \
                    contextlib.redirect_stdout(io.StringIO()) as said:
                status = cli.main(["doctor", "--mun-os", str(MUN_OS)])
                self.assertEqual(status, 1, said.getvalue())
                self.assertIn(program + " was not found", said.getvalue())
                with self.assertRaises(MdkError) as raised:
                    pack.require_tools(MUN_OS)
                self.assertEqual(raised.exception.code, "E-PACK-TOOLS")
                self.assertIn(program, raised.exception.message)

    def test_missing_disk_tools_are_said_in_mdk_s_own_words(self):
        missing = mock.patch.object(osrepo.mun_card(MUN_OS).image, "find_tool", side_effect=CARD_ERROR)
        with missing, contextlib.redirect_stdout(io.StringIO()) as said:
            status = cli.main(["doctor", "--mun-os", str(MUN_OS)])
        line = next(line for line in said.getvalue().splitlines() if "e2fsprogs" in line)
        self.assertEqual(status, 1)
        self.assertTrue(line.startswith("MISSING"), line)
        self.assertIn("apt install e2fsprogs", line)
        self.assertNotIn(str(CARD_ERROR), line)


if __name__ == "__main__":
    import unittest
    unittest.main()
