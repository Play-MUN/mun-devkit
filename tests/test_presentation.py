# Copyright 2026 Iván Moreno Mendoza
# SPDX-License-Identifier: Apache-2.0

"""A game's first picture and the reason a console would give for the end of
its session (mdk/presentation.py, mdk/sim.py).

The rules are MUN OS's (docs/runtime.md, *First picture* and *Session
results*). What is expected of a report and of the wait is written out below
from that document, and where the MUN OS the tests run against has the
launcher's own code for them, the same cases are put to it and both have to
agree. In the sessions the processes are real and the display server is a
stand-in: the game itself writes the report, so that when its picture was
presented, and when the news of it comes, are the test's to choose. The real
display server with a module built into it is in test_vulkan.py."""

import importlib
import json
import sys
import time
import unittest
from pathlib import Path
from unittest import mock

from support import MUN_OS, Scratch
from test_sim_display import HONOURS, SERVER, Standing

from mdk import display, osrepo, presentation, sim
from mdk.errors import MdkError

LAUNCHER = MUN_OS / "services" / "mun-launchd"
SESSION = "s0123456789"
GOOD = {
    "format": 1,
    "session": SESSION,
    "clock": "monotonic",
    "presented_ns": 5_000_000_000,
    "error_ns": 2_000,
    "published_ns": 5_016_000_000,
    "width": 1920,
    "height": 1080,
}


def console(name: str):
    """The launcher's own module `name`, or None where the MUN OS in use has
    no compositor to be told by: one that knows no such profile either."""
    if not (LAUNCHER / f"{name}.py").is_file():
        known = osrepo.mun_card(MUN_OS).validate.PROFILES
        if "linux-arm64-wayland-v0" in known:
            raise AssertionError(f"{MUN_OS} knows the profile and has no {name}.py to compare with")
        return None
    with mock.patch.object(sys, "path", [str(LAUNCHER), *sys.path]):
        return importlib.import_module(name)


class Reports(unittest.TestCase):
    """What counts as a report: every field, with its type, of this session."""

    # Each change to a good report, and whether it is still one. "Every field has to be there with its
    # type; both times may be null, together, and never left out" (docs/runtime.md).
    CASES = (
        ({}, True),
        ({"presented_ns": None, "error_ns": None}, True),
        ({"error_ns": 0}, True),
        ({"more": "than agreed"}, True),
        ({"presented_ns": None}, False),
        ({"error_ns": None}, False),
        ({"error_ns": -1}, False),
        ({"presented_ns": 0}, False),
        ({"presented_ns": 5.0}, False),
        ({"presented_ns": "5000000000"}, False),
        ({"presented_ns": 2**63}, False),
        ({"format": True}, False),
        ({"format": 2}, False),
        ({"session": "s9876543210"}, False),
        ({"clock": "realtime"}, False),
        ({"width": 0}, False),
        ({"height": True}, False),
        ({"published_ns": None}, False),
    )

    def texts(self):
        for change, good in self.CASES:
            yield json.dumps({**GOOD, **change}), good
        for key in GOOD:
            yield json.dumps({name: value for name, value in GOOD.items() if name != key}), False
        for text in ("", "[]", "null", json.dumps(GOOD)[:-1], "[" * 100_000):
            yield text, False

    def test_a_report_is_one_only_as_agreed(self):
        for text, good in self.texts():
            with self.subTest(report=text[:120]):
                self.assertEqual(presentation.parse_report(text, SESSION) is not None, good)
        read = presentation.parse_report(json.dumps(GOOD), SESSION)
        self.assertEqual(read, presentation.Report(5.0, 2e-6, 1920, 1080))

    def test_the_console_s_own_reader_says_the_same(self):
        theirs = console("session_compositor")
        for text, _ in self.texts() if theirs else ():
            with self.subTest(report=text[:120]):
                ours, their = presentation.parse_report(text, SESSION), theirs.parse_report(text, SESSION)
                self.assertEqual(ours is None, their is None)
                if ours is not None:
                    self.assertEqual(
                        (ours.at, ours.error, ours.width, ours.height),
                        (their.at, their.error, their.width, their.height),
                    )

    def test_only_a_plain_file_of_the_server_s_is_read(self):
        with Folder(self) as folder:
            self.assertIsNone(presentation.read_report(folder, "first_image", SESSION))
            (folder / "elsewhere").write_text(json.dumps(GOOD))
            (folder / "first_image").symlink_to(folder / "elsewhere")
            self.assertIsNone(presentation.read_report(folder, "first_image", SESSION))
            (folder / "first_image").unlink()
            (folder / "elsewhere").rename(folder / "first_image")
            self.assertIsNotNone(presentation.read_report(folder, "first_image", SESSION))
            (folder / "first_image").unlink()
            (folder / "first_image").mkdir()
            self.assertIsNone(presentation.read_report(folder, "first_image", SESSION))


class Folder:
    """A folder of the test's own."""

    def __init__(self, test: unittest.TestCase):
        self.scratch = Scratch()
        self.scratch.setUp()
        test.addCleanup(self.scratch.doCleanups)

    def __enter__(self) -> Path:
        return self.scratch.scratch

    def __exit__(self, *_):
        return None


class Wait(unittest.TestCase):
    """The bound on a first picture: 120 s from the game's start, by when it
    was presented, with 1 s more for the news of it."""

    START = 1000.0
    # When it is looked at and what is reported by then (at, error), in seconds from the game's start.
    CASES = (
        (0.0, None, "waiting"),
        (120.0, None, "waiting"),
        (121.0, None, "waiting"),
        (121.001, None, "absent"),
        (3.0, (2.5, 0.0), "shown"),
        (120.5, (120.0, 0.0), "shown"),  # exactly at the limit is in time
        (120.5, (120.25, 0.0), "absent"),  # presented late, however soon it was told
        (120.5, (120.25, 0.25), "shown"),  # it may have been in time: its error counts for the game
        (120.5, (None, 0.0), "shown"),  # presented, and when is not known
    )

    def looks(self, make, report):
        for now, told, state in self.CASES:
            what = None if told is None else report(told[0] if told[0] is None else self.START + told[0], told[1])
            wait = make(self.START, lambda what=what: what)
            yield (now, told), wait, state

    def test_what_is_known_at_a_look(self):
        for case, wait, state in self.looks(presentation.FirstImage, lambda at, e: presentation.Report(at, e, 1, 1)):
            with self.subTest(look=case):
                self.assertEqual(wait.check(self.START + case[0]), state)
                self.assertEqual(wait.check(self.START + 500), state if state != "waiting" else "absent")

    def test_the_console_s_own_wait_says_the_same(self):
        theirs = console("first_image")
        if theirs is None:
            return
        self.assertEqual(
            (presentation.FIRST_IMAGE_TIMEOUT, presentation.REPORT_GRACE),
            (theirs.FIRST_IMAGE_TIMEOUT, theirs.REPORT_GRACE),
        )
        report = console("session_compositor").Report
        cases = self.looks(
            lambda since, read: theirs.FirstImage(since, report=read), lambda at, e: report(at, e, 1.0, 1, 1)
        )
        for case, wait, state in cases:
            with self.subTest(look=case):
                self.assertEqual(wait.check(self.START + case[0]), state)

    def test_whether_it_was_on_the_display_at_an_instant(self):
        # The same instant counts as on the display, and so does a time that is not known.
        cases = ((2.5, 2.4, False), (2.5, 2.5, True), (2.5, 9.0, True), (None, 0.1, True))
        theirs = console("first_image")
        for at, instant, shown in cases:
            with self.subTest(at=at, instant=instant):
                seen = None if at is None else self.START + at
                ours = presentation.FirstImage(self.START, lambda seen=seen: presentation.Report(seen, 0.0, 1, 1))
                self.assertEqual(ours.shown_by(self.START + instant), shown)
                if theirs:
                    report = console("session_compositor").Report(seen, 0.0, 1.0, 1, 1)
                    their = theirs.FirstImage(self.START, report=lambda report=report: report)
                    self.assertEqual(their.shown_by(self.START + instant), shown)
        self.assertFalse(presentation.FirstImage(self.START, lambda: None).shown_by(self.START + 1))


# The stand-in display server, which says it is ready as the console's module does once it knows its session.
TELLS = SERVER.replace(
    "listening.listen(1)\n",
    """listening.listen(1)
import json, time
now = time.monotonic_ns()
ready = {{"format": 1, "session": os.environ["MUN_SESSION"], "clock": "monotonic", "presented_ns": now, "error_ns": 0,
         "published_ns": now, "width": 1920, "height": 1080}}
open(os.path.join(run, ".ready"), "w").write(json.dumps(ready))
os.rename(os.path.join(run, ".ready"), os.path.join(run, "ready"))
""",
)
# A game that has its picture presented, as the display server would report it, `at` a time of its choosing.
# On Linux one monotonic clock serves every process, and the simulator reads it as this game does. Python
# on macOS may count it from each process's first look at it: there a clock of the system's own is read in
# its place, and this process says how far its count is from it.
CLOCK = getattr(time, "CLOCK_UPTIME_RAW", time.CLOCK_MONOTONIC)
PICTURE = """
import json, time
def now_ns():
    return time.clock_gettime_ns(CLOCK) + OFFSET
def picture(at=None, **changes):
    now = now_ns()
    told = {"format": 1, "session": os.environ["MUN_SESSION"], "clock": "monotonic", "presented_ns": at or now,
            "error_ns": 0, "published_ns": now, "width": 1920, "height": 1080}
    folder = os.path.dirname(os.environ["WAYLAND_DISPLAY"])
    open(os.path.join(folder, ".first_image"), "w").write(json.dumps({**told, **changes}))
    os.rename(os.path.join(folder, ".first_image"), os.path.join(folder, "first_image"))
"""


class Sessions(Standing):
    """Whole sessions: what becomes of a game that shows a picture, and of
    one that does not, before it ends or is stopped."""

    def setUp(self):
        super().setUp()
        (self.scratch / "weston").write_text(TELLS.format(python=sys.executable, socket=display.SOCKET))
        module = presentation.Module(self.scratch / "mun-session.so", "")
        patch = mock.patch.object(sim.presentation, "build", return_value=module)
        patch.start()
        self.addCleanup(patch.stop)

    def play(self, body, policy=sim.StopPolicy(), bound=None, **launch):
        limits = mock.patch.multiple(presentation, FIRST_IMAGE_TIMEOUT=bound or 120.0, REPORT_GRACE=0.1)
        with limits:
            offset = time.monotonic_ns() - time.clock_gettime_ns(CLOCK)
            _, outcome = self.run_game(f"CLOCK, OFFSET = {CLOCK}, {offset}\n{PICTURE}{body}", policy, **launch)
        self.assertNotIn("raised", outcome)
        self.assert_nothing_is_left()
        return outcome["record"]

    READY = sim.StopPolicy(when="ready")

    def test_a_game_stopped_once_it_showed_a_picture_was_closed_by_its_player(self):
        record = self.play(HONOURS + "picture()\nsay_ready()\nwait_for_ever()\n", self.READY)
        self.assertEqual((record["first_image"]["seen"], record["console_reason"]), (True, "closed_by_player"))
        self.assertGreaterEqual(record["first_image"]["game_seconds"], 0)
        self.assertEqual(record["first_image"]["size"], "1920x1080")
        self.assertEqual(
            sorted(record["stages"], key=record["stages"].get), ["staged", "running", "first_image", "result"]
        )
        self.assertEqual((record["result"], sim.status(record)), ("exited", 0))
        self.assertIn("first picture: presented", sim.describe(record))
        self.assertIn("closed_by_player", sim.describe(record))

    def test_a_game_stopped_before_any_picture_was_cancelled_whatever_it_says_of_itself(self):
        record = self.play(HONOURS + "say_ready()\nwait_for_ever()\n", self.READY)
        self.assertEqual((record["first_image"]["seen"], record["console_reason"]), (False, "cancelled"))
        self.assertNotIn("first_image", record["stages"])
        self.assertIsNotNone(record["ready"])
        self.assertEqual(sim.status(record), 0)  # stopped as asked, and it ended well
        self.assertIn("first picture: none: the game ended before it showed one", sim.describe(record))

    def test_which_of_the_two_it_was_goes_by_when_the_picture_was_presented_not_told(self):
        # Told only once the game is being stopped: presented before the stop was asked for, and after it.
        for at, reason in (("before", "closed_by_player"), ("now_ns()", "cancelled")):
            with self.subTest(presented=at):
                body = f"signal.signal(signal.SIGTERM, lambda *_: (picture({at}), sys.exit(0)))\n"
                record = self.play(body + "before = now_ns()\nsay_ready()\nwait_for_ever()\n", self.READY)
                self.assertTrue(record["first_image"]["seen"])
                self.assertEqual(record["console_reason"], reason)

    def test_a_game_that_shows_nothing_in_its_time_is_ended_and_the_run_is_no_success(self):
        record = self.play(HONOURS + "say_ready()\nwait_for_ever()\n", bound=0.3)
        self.assertEqual((record["stop"]["reason"], record["console_reason"]), ("no_image", "no_image"))
        self.assertGreaterEqual(record["seconds"], 0.3 + 0.1)  # the bound, and the grace for the news of a picture
        self.assertFalse(record["first_image"]["seen"])
        self.assertEqual((record["result"], record["exit_code"]), ("exited", 0))  # the game's own end, kept
        self.assertEqual(sim.status(record), 4)
        self.assertIn("E-SIM-NO-IMAGE", sim.describe(record))

    def test_a_picture_presented_past_the_bound_is_late_however_soon_it_is_told(self):
        record = self.play(HONOURS + "picture(now_ns() + 2 * 10**9)\nwait_for_ever()\n", bound=1.0)
        self.assertEqual((record["stop"]["reason"], record["first_image"]["seen"]), ("no_image", False))
        self.assertGreater(record["first_image"]["game_seconds"], 1.0)

    def test_a_report_that_is_not_as_agreed_counts_as_none(self):
        body = "picture(session='s0000000000')\nsay_ready()\nwait_for_ever()\n"
        record = self.play(HONOURS + body, self.READY)
        self.assertEqual((record["first_image"]["seen"], record["console_reason"]), (False, "cancelled"))

    def test_a_picture_whose_time_the_server_cannot_tell_counts(self):
        body = "picture(presented_ns=None, error_ns=None)\nsay_ready()\nwait_for_ever()\n"
        record = self.play(HONOURS + body, self.READY)
        self.assertEqual((record["first_image"]["seen"], record["console_reason"]), (True, "closed_by_player"))
        self.assertNotIn("game_seconds", record["first_image"])
        self.assertIn("at a time the display server could not tell", sim.describe(record))

    def test_the_console_s_reason_and_the_game_s_own_end_are_kept_apart(self):
        # It fails by itself: both say so. It loses its display and then fails: each says its own.
        record = self.play("picture()\nsys.exit(5)\n")
        self.assertEqual((record["console_reason"], record["result"], record["exit_code"]), ("failed", "failed", 5))
        self.assertTrue(record["first_image"]["seen"])  # one shown just before the end was shown
        body = "signal.signal(signal.SIGTERM, lambda *_: sys.exit(9))\npicture()\nsay_ready()\nwait_for_ever()\n"
        record = self.play(body, display=sim.Display(lose="ready"))
        self.assertEqual(
            (record["console_reason"], record["result"], record["exit_code"]), ("display_lost", "failed", 9)
        )

    def test_without_the_console_s_module_nothing_is_said_of_a_picture_and_no_bound_is_put_on_one(self):
        why = "the MUN OS in use has nothing that tells it"
        with (
            mock.patch.object(sim.presentation, "build", return_value=presentation.Module(None, why)),
            mock.patch.object(presentation, "FIRST_IMAGE_TIMEOUT", 0.0),
        ):
            (self.scratch / "weston").write_text(SERVER.format(python=sys.executable, socket=display.SOCKET))
            _, outcome = self.run_game(HONOURS + "say_ready()\nwait_for_ever()\n", sim.StopPolicy(when="ready"))
        record = outcome["record"]
        self.assertEqual(record["first_image"], {"seen": False, "watched": False, "why": why})
        # Closed or cancelled is a matter of a picture no one looked for: not guessed, and said.
        self.assertIsNone(record["console_reason"])
        self.assertIn("closed_by_player, or cancelled", sim.describe(record))
        self.assertEqual((record["stop"]["reason"], sim.status(record)), ("stop", 0))
        self.assertIn(f"first picture: not observed: {why}", sim.describe(record))


class Building(Scratch):
    """Where there is no module to build, the session has none and says why."""

    def test_a_mun_os_without_one_and_a_computer_that_cannot_build_it(self):
        self.assertIsNone(presentation.build(None, self.scratch).path)
        without = presentation.build(self.scratch, self.scratch)
        self.assertIsNone(without.path)
        self.assertIn("the MUN OS in use has no compositor", without.why)
        sources = self.scratch / presentation.SOURCES
        sources.mkdir(parents=True)
        (sources / "module.c").write_text("int nothing;\n")
        with mock.patch.object(presentation.shutil, "which", lambda name: None):
            unbuilt = presentation.build(self.scratch, self.scratch)
        self.assertIsNone(unbuilt.path)
        self.assertIn("--container", unbuilt.why)

    def test_a_compiler_that_never_ends_is_an_error_told_as_one(self):
        sources = self.scratch / presentation.SOURCES
        sources.mkdir(parents=True)
        (sources / "module.c").write_text("int nothing;\n")
        tools = {"gcc": "exec tail -f /dev/null", "pkg-config": "exit 0"}
        for name, does in tools.items():
            (self.scratch / name).write_text(f"#!/bin/sh\n{does}\n")
            (self.scratch / name).chmod(0o755)
        with mock.patch.object(presentation.shutil, "which", lambda name: str(self.scratch / name)):
            with mock.patch.object(presentation, "BUILD_PATIENCE", 0.5):
                with self.assertRaises(MdkError) as caught:
                    presentation.build(self.scratch, self.scratch)
        self.assertEqual(caught.exception.code, "E-SIM-DISPLAY")
        self.assertIn("gcc did not end in 0.5 s", str(caught.exception.detail))


class Variables(Scratch):
    """What a run may not change of a session with a display server, and the
    way to change it that the record tells apart."""

    def refused(self, profile, **launch):
        entry = self.scratch / "entry"
        entry.write_text('#!/bin/sh\n: > "$PWD/../../../ran"\n')
        with self.assertRaises(sim.MdkError) as refused:
            sim.simulate(self.card(), sim.Launch(entry, profile, root=self.scratch, **launch), log=lambda line: None)
        self.assertFalse((self.scratch / "ran").exists())
        return refused.exception

    def test_the_display_the_driver_and_the_cache_are_not_the_run_s_to_set(self):
        # Each of the console's own (docs/runtime.md, *The game's environment*), and what the Vulkan loader, Mesa
        # and the dynamic loader read to take another driver, another cache or another library.
        for name in (
            "WAYLAND_DISPLAY",
            "WAYLAND_SOCKET",
            "XDG_RUNTIME_DIR",
            "XDG_CACHE_HOME",
            "XDG_DATA_DIRS",
            "MESA_SHADER_CACHE_DIR",
            "MESA_SHADER_CACHE_DISABLE",
            "VK_DRIVER_FILES",
            "VK_ICD_FILENAMES",
            "LD_PRELOAD",
            "TU_DEBUG",
        ):
            with self.subTest(variable=name):
                refused = self.refused("linux-arm64-wayland-v0", extra_env={"MINE": "1", name: "x"})
                self.assertEqual(refused.code, "E-SIM-ENV")
                self.assertIn(f"--env {name}=...", refused.message)
                self.assertNotIn("MINE", refused.message)
                self.assertIn("--lab-env", refused.remedy)

    def test_the_session_s_facts_are_not_the_laboratory_s_either(self):
        self.assertEqual(self.refused("linux-arm64-wayland-v0", lab_env={"MUN_SESSION": "s1"}).code, "E-SIM-ENV")


class Laboratory(Standing):
    def test_what_a_trial_sets_reaches_the_game_and_the_record_says_so_first(self):
        body = HONOURS + "sys.exit(0 if os.environ['VK_DRIVER_FILES'] == '/a/driver.json' else 5)\n"
        _, outcome = self.run_game(body, lab_env={"VK_DRIVER_FILES": "/a/driver.json"})
        record = outcome["record"]
        self.assertEqual(record["result"], "exited")
        self.assertEqual(record["laboratory"], {"environment": {"VK_DRIVER_FILES": "/a/driver.json"}})
        self.assertTrue(sim.describe(record).startswith("LABORATORY session, not one a console gives"))
        _, outcome = self.run_game(HONOURS + "sys.exit(0)\n")
        self.assertNotIn("laboratory", outcome["record"])
        self.assertNotIn("LABORATORY", sim.describe(outcome["record"]))


if __name__ == "__main__":
    unittest.main()
