# Copyright 2026 Iván Moreno Mendoza
# SPDX-License-Identifier: Apache-2.0

"""samples/panel-lock and samples/panel-terminal: two scenes for the front
display that a player answers. Each one's rules on this computer
(`make test`), and the game in sessions with the panel in each state, run
in its mode for checks: no window and no clock, the player's input given
step by step. Every expected value comes from the constants of the
sample's header, worked out beside it."""

import json
import math
import shutil
import subprocess  # nosec B404: runs each sample's own makefile as a developer would
import tempfile
import unittest
from pathlib import Path

from pictures import read_grey_png
from support import ROOT, needs
from test_panel_client import HAS_PANEL, environment, mdk


class Scene:
    """What the two scenes' tests share: a copy of the sample, built once in
    the SDK environment, and sessions of it."""

    NAME = ""     # the sample's folder, and how its lines begin
    RULES = ""    # what its rules' test calls itself
    PREFIX = ""   # its variables' prefix

    @classmethod
    def setUpClass(cls):
        (ROOT / ".local").mkdir(exist_ok=True)
        holder = Path(tempfile.mkdtemp(prefix=f"{cls.NAME}-", dir=str(ROOT / ".local")))
        cls.addClassCleanup(shutil.rmtree, holder, True)
        cls.project = holder / cls.NAME
        shutil.copytree(ROOT / "samples" / cls.NAME, cls.project, ignore=shutil.ignore_patterns("build*"))
        cls.built = mdk("build", "--project", str(cls.project))
        cls.said = cls.built.stdout + cls.built.stderr

    def session(self, steps, script, *options, language="en"):
        done = mdk("sim", "--container", "--project", str(self.project), "--json", "--timeout", "60",
                   "--env", f"{self.PREFIX}_HEADLESS=1", "--env", f"{self.PREFIX}_STEPS={steps}",
                   "--env", f"{self.PREFIX}_INPUT={script}", "--env", f"{self.PREFIX}_LANGUAGE={language}", *options)
        return done, (json.loads(done.stdout) if done.stdout.startswith("{") else None)

    def played(self, done):
        """What the game said of its play: its own lines, but the one on whether it has a panel."""
        return [line for line in done.stderr.splitlines() if line.startswith(f"{self.NAME}:") and "front display" not in line]

    def pictures(self, record):
        folder = self.project / "build" / "panel" / "run-0001"
        return [read_grey_png((folder / f"{n:04d}.png").read_bytes())[2]
                for n in range(1, record["front_display"]["frames"]["different"] + 1)]

    def test_its_own_rules_hold_on_this_computer(self):
        done = subprocess.run(["make", "-C", str(self.project), "test", f"MUN_DEVKIT={ROOT}"],  # nosec B603, B607: the sample's own makefile with this computer's make, no shell
                              capture_output=True, text=True, timeout=300)
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        self.assertIn(f"{self.RULES}: all checks passed", done.stdout)

    def test_it_builds_with_the_console_s_options(self):
        self.assertIn("needs libSDL2-2.0.so.0, libm.so.6, libc.so.6", self.said)
        if not HAS_PANEL:       # the program is made; the check that follows refuses the declaration
            self.assertNotEqual(self.built.returncode, 0)
            return self.assertIn("E-FRONT-DISPLAY", self.said)
        self.assertEqual(self.built.returncode, 0, self.said)


@needs(environment())
class LockSample(Scene, unittest.TestCase):
    NAME, RULES, PREFIX = "panel-lock", "lock", "MUN_LOCK"
    # Aim right 33 times, press A at step 2, lose the player at step 20, press A again at step 40.
    PLAY = "1:r33,2:d,20:f,40:d"

    def expected(self):
        """From lock.h: the pick starts at 1.1 pi and a press of right moves it 0.05; the first
        lock's spot is pi * (1.15 + 0.7 * 0.68) = 1.626 pi; within 0.1 of it, it opens. A turns it
        2.4 radians a second; let go, it turns back at 5. A quarter turn opens it, and an open lock
        shows for 156 steps before the next."""
        aim, spot = 1.1 * math.pi + 33 * 0.05, math.pi * (1.15 + 0.7 * 0.68)
        self.assertLess(abs(aim - spot), 0.1)
        # Turned for steps 2 to 19 (0.72), it is back at rest well before step 40.
        self.assertLess(18 * 2.4 / 60, (40 - 20) * 5 / 60)
        # A quarter turn takes (pi / 2 - 0.001) / (2.4 / 60) = 39.2 steps: the 40th pressed step opens it.
        opened = 40 + math.ceil((math.pi / 2 - 1e-3) / (2.4 / 60)) - 1
        return ["panel-lock: the player was lost at step 20; the lock is let go",
                f"panel-lock: lock 1 opened at step {opened}", f"panel-lock: lock 2 at step {opened + 157}"]

    def test_the_game_is_the_same_game_whatever_the_panel_does(self):
        if not HAS_PANEL:
            return self.assertIn("E-FRONT-DISPLAY", self.session(240, self.PLAY)[0].stderr)
        expected = self.expected()
        self.assertEqual(expected[1:], ["panel-lock: lock 1 opened at step 79", "panel-lock: lock 2 at step 236"])
        for state in ("present", "absent", "busy", "asleep"):
            with self.subTest(state=state):
                done, record = self.session(240, self.PLAY, "--front-display-state", state)
                self.assertEqual(done.returncode, 0, done.stderr)
                self.assertEqual((record["result"], record["exit_code"]), ("exited", 0))
                played = self.played(done)
                self.assertEqual(played[:-1], expected)
                self.assertIn("left after 240 steps; 1 lock(s) opened;", played[-1])

    def test_with_the_panel_its_pictures_are_the_lock_s(self):
        if not HAS_PANEL:
            return self.assertIn("E-FRONT-DISPLAY", self.session(240, self.PLAY)[0].stderr)
        done, record = self.session(240, self.PLAY, "--front-display", "build/panel", language="es")
        self.assertEqual(done.returncode, 0, done.stderr)
        panel = record["front_display"]
        # A picture every thirty steps: eight. At step 30 the lock is back at rest; at 60 it turns; at 90
        # it is open, its shackle rising (for 18 steps from step 79); at 120 risen, and so at 150, 180
        # and 210; at 240 the next lock, at rest with the pick where it was, as at step 30: the picture
        # never shows the spot. Five differ from the one before, and the panel is cleared at the end.
        self.assertEqual((panel["frames"]["received"], panel["frames"]["different"], panel["frames"]["refused"],
                          panel["cleared"]), (8, 5, 0, 1))
        shut, turning, rising, risen, next_one = self.pictures(record)
        self.assertEqual(shut, next_one)
        self.assertEqual({value % 17 for picture in (shut, turning, rising, risen) for row in picture for value in row}, {0})
        # The shackle (radius 11, its middle at x = 52, the padlock's middle at y = 42) crosses x = 52
        # at y = 42 - 21 - 11 = 10 shut, and 7 pixels higher, at 3, once risen.
        self.assertEqual((shut[10][52], shut[3][52]), (12 * 17, 0))
        self.assertEqual((risen[10][52], risen[3][52]), (0, 12 * 17))
        # "abierta" in letters twice the size, its right edge at x = 252, from y = 34 - 7 to 34 + 6.
        self.assertTrue(any(risen[y][x] for y in range(27, 41) for x in range(180, 253)))
        self.assertFalse(any(shut[y][x] for y in range(27, 41) for x in range(180, 253)))


@needs(environment())
class TerminalSample(Scene, unittest.TestCase):
    NAME, RULES, PREFIX = "panel-terminal", "terminal", "MUN_TERMINAL"
    # The words stand in two columns of four, counted down the first. From the first word: right
    # to the fifth, A, A again; left, down twice to the third, A; down to the fourth, A; right and
    # up to the seventh, A.
    WIN = "1:r,2:a,3:a,4:l,5:d2,6:a,7:d,8:a,9:r,10:u,11:a"
    SPANISH = ["carta", "plano", "cable", "llave", "clase", "suave", "clave", "calle"]   # samples/panel-terminal/src/terminal.c
    ENGLISH = ["solar", "lucky", "cigar", "polar", "sonar", "laser", "lunar", "lunch"]

    @staticmethod
    def score(word, key):
        """The letters of `word` in the same place as in `key`, over its length."""
        return f"{sum(a == b for a, b in zip(word, key))}/{len(word)}"

    def won(self):
        """The Spanish round: clase, clase again (no try spent), cable, llave and the password, clave,
        on the fourth try. A round's end shows for 156 steps; the next begins 157 after it."""
        w, key = self.SPANISH, "clave"
        self.assertEqual([self.score(w[n], key) for n in (4, 2, 3)], ["4/5", "2/5", "4/5"])
        return [f"panel-terminal: {w[4]} {self.score(w[4], key)} at step 2, 3 left",
                f"panel-terminal: {w[4]} again at step 3, no try spent, 3 left",
                f"panel-terminal: {w[2]} {self.score(w[2], key)} at step 6, 2 left",
                f"panel-terminal: {w[3]} {self.score(w[3], key)} at step 8, 1 left",
                f"panel-terminal: {w[6]} {self.score(w[6], key)} at step 11: round 1 solved",
                f"panel-terminal: round 2 at step {11 + 157}"]

    def test_the_game_is_the_same_game_whatever_the_panel_does(self):
        if not HAS_PANEL:
            return self.assertIn("E-FRONT-DISPLAY", self.session(200, self.WIN, language="es")[0].stderr)
        expected = self.won()
        for state in ("present", "absent", "busy", "asleep"):
            with self.subTest(state=state):
                done, record = self.session(200, self.WIN, "--front-display-state", state, language="es")
                self.assertEqual(done.returncode, 0, done.stderr)
                self.assertEqual((record["result"], record["exit_code"]), ("exited", 0))
                played = self.played(done)
                self.assertEqual(played[:-1], expected)
                self.assertIn("left after 200 steps; 1 round(s) solved, 0 locked;", played[-1])

    def test_four_different_wrong_words_lock_it(self):
        """In English, the password is lunar: the first four words of the first column, tried one
        after another, are all wrong, and the fourth locks it."""
        if not HAS_PANEL:
            return self.assertIn("E-FRONT-DISPLAY", self.session(180, "1:a")[0].stderr)
        w, key = self.ENGLISH, "lunar"
        done, _ = self.session(180, "1:a,2:d,3:a,4:d,5:a,6:d,7:a")
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertEqual(self.played(done)[:-1], [
            f"panel-terminal: {w[0]} {self.score(w[0], key)} at step 1, 3 left",
            f"panel-terminal: {w[1]} {self.score(w[1], key)} at step 3, 2 left",
            f"panel-terminal: {w[2]} {self.score(w[2], key)} at step 5, 1 left",
            f"panel-terminal: {w[3]} {self.score(w[3], key)} at step 7: round 1 locked",
            f"panel-terminal: round 2 at step {7 + 157}"])

    def test_with_the_panel_its_pictures_are_the_terminal_s(self):
        if not HAS_PANEL:
            return self.assertIn("E-FRONT-DISPLAY", self.session(200, self.WIN, language="es")[0].stderr)
        done, record = self.session(200, self.WIN, "--front-display", "build/panel", language="es")
        self.assertEqual(done.returncode, 0, done.stderr)
        panel = record["front_display"]
        # A picture every thirty steps of 200: six. At step 30 the round has ended (step 11) but for
        # no more than 21 steps: the words still show. From 60 to 150, the end alone; at 180 the next
        # round. Three differ from the one before.
        self.assertEqual((panel["frames"]["received"], panel["frames"]["different"], panel["frames"]["refused"],
                          panel["cleared"]), (6, 3, 0, 1))
        words, end, next_round = self.pictures(record)
        self.assertEqual({value % 17 for picture in (words, end, next_round) for row in picture for value in row}, {0})
        # The tries' squares, four of 4 x 6 from x = 256 - 4 - 4 * 6 = 228, every 6: none lit once all
        # four are spent, gone with the end, and all four lit again in the next round.
        squares = [228 + 6 * n for n in range(4)]
        self.assertEqual([words[3][x] for x in squares], [4 * 17] * 4)
        self.assertEqual([end[3][x] for x in squares], [0] * 4)
        self.assertEqual([next_round[3][x] for x in squares], [12 * 17] * 4)
        # The choice stays on the seventh word, clave, the third of the second column: its middle at
        # x = 92, y = 21 + 2 * 11 = 43. Its letters are five dots wide but the l, three, with a dot
        # between: 27. It is lit as a block from 92 - (27 / 2 + 3) = 75.5, rounded to 76, and from
        # y = 43 - 6.
        self.assertEqual((next_round[37][75], next_round[37][76]), (0, 15 * 17))


if __name__ == "__main__":
    unittest.main()
