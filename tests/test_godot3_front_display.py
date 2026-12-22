# Copyright 2026 Iván Moreno Mendoza
# SPDX-License-Identifier: Apache-2.0

"""The front display through the Godot 3 adapter (Mun.front_display() in
engines/godot3/addons/mun/mun.gd): the engine class MunFrontDisplay of the
MUN build's module, which is the devkit's C client compiled into the
engine, and the adapter's stand-in on any other build, with the simulated
panel of `mdk sim --container`.

The game is tests/godot3-panel/main.gd in a copy of the sample, run from
its folder by the debug file of each build, which reports script errors.
What each call answered is read from the game's log; what the panel
received, from the session's record and the pictures it wrote. The
figures are the contract's (contracts/front-display.json).

Skipped, with the reason, without the environment, the MUN build
(`engines/godot3/template/build.sh`) or FRT's own (`engines/godot3/fetch.sh`)."""

import json
import re
import unittest
from pathlib import Path

from godot3 import PIN, PROJECT, Sessions
from pictures import read_grey_png
from support import ROOT, needs
from test_godot3 import ENGINES, ready
from test_godot3_build import BUILT, built

CONTRACT = json.loads((ROOT / "contracts" / "front-display.json").read_text(encoding="utf-8"))
WIDTH, HEIGHT, LEVELS = CONTRACT["width"], CONTRACT["height"], CONTRACT["levels"]
PICTURE_BYTES, FRAME_BYTES = WIDTH * HEIGHT, WIDTH * HEIGHT // 2   # one byte a pixel; two pixels a byte
DECLARED = f'\n[front_display]\napi = "{CONTRACT["api"]}"\n'
CONSTANTS = f"{WIDTH} {HEIGHT} {LEVELS} {PICTURE_BYTES} {FRAME_BYTES} {CONTRACT['expiry_max_ms']}"
REFUSED = ("short", "long", "negative", "beyond", "short-levels")
# The probe's pictures (tests/godot3-panel/main.gd) as the simulated panel writes them: a level n of
# 15 is n * 17 of 255 (frontpanel.png). The ramp's column x has the value x, so the level x // 16
# (the client: a pixel's level is its value divided by 16); the stripes' row y has the level y % 16.
RAMP = [bytes((x // 16) * 17 for x in range(WIDTH))] * HEIGHT
STRIPES = [bytes([(y % LEVELS) * 17]) * WIDTH for y in range(HEIGHT)]
WAITS_MS = 100      # mun_display.h: open() waits about this long at most, and no other call waits
PROBE = """#!/bin/sh
cp -rL /opt/mun-devkit/samples/hello-mun-godot3/game "$HOME/project"
cp /opt/mun-devkit/tests/godot3-panel/main.gd "$HOME/project/main.gd"
exec /opt/mun-devkit/.local/godot3/{release}/{engine} --path "$HOME/project"
"""


class Panel(Sessions):
    """A session of the probe with one engine file, the panel declared or not."""

    def session(self, engine: Path, case: str, *options, declared=True):
        (self.project / "mun-project.toml").write_text(PROJECT + 'entry = "run.sh"\n' + (DECLARED if declared else ""))
        local = engine.relative_to(ROOT / ".local" / "godot3" / PIN["frt"])
        (self.project / "run.sh").write_text(PROBE.format(release=PIN["frt"], engine=local.as_posix()))
        (self.project / "run.sh").chmod(0o755)
        record, log = self.simulate("--stop-when", "ready", "--env", f"MUN_PANEL_CASE={case}", *options)
        said = re.search(r"^panel-probe: (.*)$", log, re.MULTILINE)
        self.assertIsNotNone(said, log)
        self.assertNotIn("ERROR", log)                   # the debug file reports every script error
        self.assertEqual((record["result"], record["exit_code"]), ("exited", 0), log)
        return record, dict(part.split(" ", 1) for part in said.group(1).split("; "))

    def pictures(self, record) -> Path:
        # /work in the session is the project's folder.
        return self.project / Path(record["front_display"]["pictures"]["folder"]).relative_to("/work")


@needs(built())
class Godot3FrontDisplay(Panel):
    """The MUN build: the class is the client."""

    def test_the_engine_class_is_the_client_with_the_contract_s_figures(self):
        # The shipped file too: it does not report script errors, but it must have the class.
        for build in ("debug", "release"):
            with self.subTest(build=build):
                record, said = self.session(BUILT[build], "", "--front-display", "pictures")
                self.assertEqual(said["class"], "MunFrontDisplay True")
                self.assertEqual(said["constants"], CONSTANTS)
                self.assertEqual((said["open"], said["again"], said["rate"]),
                                 ("ok", "argument", str(CONTRACT["frames_per_second"])))
                panel = record["front_display"]
                self.assertEqual((panel["given"], panel["state"], panel["hello"], panel["second_connections"]),
                                 (True, "present", True, 0))

    def test_a_wrong_picture_or_expiry_is_refused_and_nothing_is_sent(self):
        record, said = self.session(BUILT["debug"], "", "--front-display", "pictures")
        for call in REFUSED:
            self.assertEqual(said[call], "argument", call)
        # Only the two pictures the game meant reached the panel, and none was refused there.
        frames = record["front_display"]["frames"]
        self.assertEqual((frames["received"], frames["different"], frames["refused"]), (2, 2, 0))
        self.assertEqual(record["front_display"]["expiry_ms"], {"least": 0, "most": 0, "none": 2})

    def test_a_picture_reaches_the_panel_as_its_levels(self):
        for case, last, rows in (("", "ramp", RAMP), ("stripes", "stripes", STRIPES)):
            with self.subTest(last=last):
                record, said = self.session(BUILT["debug"], case, "--front-display", "pictures")
                self.assertEqual((said["ramp"], said["stripes"]), ("ok", "ok"))
                self.assertEqual(record["front_display"]["up_at_the_end"],
                                 {"frame": True, "without_expiry": True, "why_not": None})
                folder = self.pictures(record)
                self.assertEqual(read_grey_png((folder / "last.png").read_bytes()), (WIDTH, HEIGHT, rows))

    def test_clear_takes_the_picture_down(self):
        record, said = self.session(BUILT["debug"], "clear")
        self.assertEqual((said["ramp"], said["clear"]), ("ok", "ok"))
        panel = record["front_display"]
        self.assertEqual((panel["cleared"], panel["up_at_the_end"]["why_not"]), (1, "cleared"))

    def test_after_close_every_call_answers_unavailable_and_the_picture_stays(self):
        record, said = self.session(BUILT["debug"], "close")
        self.assertEqual((said["ramp"], said["after-close"]), ("ok", "unavailable unavailable 0"))
        # A console takes a game's picture down when it clears it, when its expiry passes or when the
        # session ends, not when the game lets go of the connection (MUN OS docs/front-display.md).
        self.assertEqual(record["front_display"]["up_at_the_end"]["frame"], True)

    def test_a_panel_that_does_not_keep_up_drops_pictures_and_no_call_waits(self):
        record, said = self.session(BUILT["debug"], "busy", "--front-display-state", "busy")
        # A busy panel never reads: no answer to the hello either, and the panel can be used all the same.
        self.assertEqual(said["open"], "busy")
        counts = {word: int(said.get(word, "0")) for word in ("ok", "busy")}
        self.assertEqual(sum(counts.values()), 200, said)             # only these two answers, for 200 sends
        self.assertGreater(counts["busy"], 0, said)                   # the socket filled: dropped, not waited for
        self.assertLess(int(said["slowest-us"]), WAITS_MS * 1000, said)
        self.assertEqual(record["front_display"]["state"], "busy")

    def test_without_a_panel_every_call_is_unavailable_and_the_checks_are_the_same(self):
        record, said = self.session(BUILT["debug"], "", declared=False)
        self.assertEqual((said["open"], said["rate"], said["ramp"], said["stripes"]),
                         ("unavailable", "0", "unavailable", "unavailable"))
        for call in REFUSED:
            self.assertEqual(said[call], "argument", call)
        self.assertFalse(record.get("front_display", {}).get("given", False))     # the session gave no socket


@needs(ready())
class StandIn(Panel):
    """FRT's own build has no such class: the adapter's stand-in answers,
    with the same figures and checks, and nothing reaches a panel that the
    session does offer."""

    def test_every_call_is_unavailable_and_the_checks_are_the_client_s(self):
        record, said = self.session(ENGINES["debug"], "", "--front-display", "pictures")
        self.assertEqual(said["class"], "Reference False")
        self.assertEqual(said["constants"], CONSTANTS)
        self.assertEqual((said["open"], said["again"], said["rate"], said["ramp"], said["stripes"]),
                         ("unavailable", "argument", "0", "unavailable", "unavailable"))
        for call in REFUSED:
            self.assertEqual(said[call], "argument", call)
        panel = record["front_display"]
        self.assertEqual((panel["given"], panel["hello"], panel["frames"]["received"]), (True, False, 0))

    def test_clear_and_close_are_unavailable_too(self):
        for case, word in (("clear", "clear"), ("close", "after-close")):
            with self.subTest(case=case):
                _, said = self.session(ENGINES["debug"], case)
                self.assertEqual(said["ramp"], "unavailable")
                self.assertEqual(said[word], "unavailable" if case == "clear" else "unavailable unavailable 0")


if __name__ == "__main__":
    unittest.main()
