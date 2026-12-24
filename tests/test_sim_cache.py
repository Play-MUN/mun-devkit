# Copyright 2026 Iván Moreno Mendoza
# SPDX-License-Identifier: Apache-2.0

"""The cache the simulator gives a game whose profile has a display server
(mdk/sim.py): `XDG_CACHE_HOME`, kept between the game's sessions when the
run names one (`mdk sim` names `build/sim-cache/ID@EDITION`, unless --no-cache
asks for none), and never part of the card's saves. Without one the session
is that of a console that has none to give: no cache is told, and the
graphics driver is told to keep nothing. The game is a stand-in shell script, and so is the
display server: what is under test is the environment and the folders, not
drawing. The real engine's use of the cache is in test_godot.py
(GodotWayland)."""

import os
import unittest
from pathlib import Path
from unittest import mock

from support import PATIENCE, Scratch

from mdk import sim


class Cache(Scratch):
    """The cache of a game that draws through a display server: what a run
    names is kept between the game's sessions, as a console keeps one, and is
    never part of the card's saves."""

    # Says the cache it was given and what an earlier session left in it, then leaves something of its own.
    PROBE = ('#!/bin/sh\nprintf "%s\\n%s\\n" "${MESA_SHADER_CACHE_DISABLE:-unset}" "${XDG_CACHE_HOME:-unset}" > "$TOLD"\n'
             '[ -z "$XDG_CACHE_HOME" ] || { cat "$XDG_CACHE_HOME/compiled" 2>/dev/null >> "$TOLD"; '
             'echo once >> "$XDG_CACHE_HOME/compiled"; }\n')

    class Server:
        def environment(self):
            return {}

        def alive(self):
            return True

        def stop(self):
            return True

    def session(self, profile="linux-arm64-wayland-v0", **launch):
        probe = self.scratch / "probe"
        probe.write_text(self.PROBE)
        told = self.scratch / "told"
        fresh = launch.pop("fresh", False)
        self.said = []
        with mock.patch.object(sim, "SOUND_CARDS", self.scratch / "none"), \
                mock.patch.object(sim.display_server, "start", return_value=self.Server()):
            record = sim.simulate(self.card(), sim.Launch(probe, profile, extra_env={"TOLD": str(told)},
                                                          root=self.scratch, **launch),
                                  sim.StopPolicy(timeout=PATIENCE), log=self.said.append, fresh=fresh)
        self.assertEqual(record["result"], "exited")
        self.record = record
        kept_nothing, *cache = told.read_text().splitlines()
        # Mesa is told to keep nothing exactly where a display-server session has no cache (MUN OS's docs/runtime.md).
        wayland = profile == "linux-arm64-wayland-v0"
        self.assertEqual(kept_nothing, "true" if wayland and cache == ["unset"] else "unset")
        self.assertEqual("cache" in record, wayland)
        return cache

    def assert_none_and_why(self, told, named):
        """The session ran without a cache and said why the named one was not used."""
        self.assertEqual(told, ["unset"])
        said = [line for line in self.said if f"the cache {named} cannot be used" in line]
        self.assertEqual(len(said), 1, self.said)
        self.assertIn("this session has none", said[0])
        self.assertIn("left as it was", said[0])
        self.assertFalse(self.record["cache"]["given"])
        self.assertIn(str(named), self.record["cache"]["why"])

    def test_the_cache_a_run_names_is_kept_between_sessions_and_through_a_fresh_start(self):
        kept = self.scratch / "sim-cache" / "mun.test"
        self.assertEqual(self.session(cache=kept), [str(kept)])
        self.assertEqual(self.record["cache"], {"given": True})
        self.assertEqual(stat_mode(kept), 0o700)
        card = self.card()
        card.directory.mkdir(parents=True)
        (card.directory / "save.json").write_text("{}")
        # --fresh gives up the card's saves; the cache, regenerable and no save, stays.
        self.assertEqual(self.session(cache=kept, fresh=True), [str(kept), "once"])
        self.assertFalse((card.directory / "save.json").exists())
        self.assertEqual((kept / "compiled").read_text(), "once\nonce\n")
        self.assertFalse(kept.is_relative_to(card.root))

    def test_without_one_named_the_session_has_none_and_nothing_is_left(self):
        before = sorted(path.name for path in self.scratch.iterdir())
        self.assertEqual(self.session(), ["unset"])
        self.assertFalse(self.record["cache"]["given"])
        self.assertEqual(self.said, [])                     # asked for so: nothing to warn about
        self.assertEqual(sorted(path.name for path in self.scratch.iterdir()), sorted([*before, "probe", "told"]))

    def test_a_profile_with_no_display_server_is_given_none(self):
        # The MUN OS the devkit is pinned to gives a game of that profile no cache.
        kept = self.scratch / "sim-cache" / "mun.test"
        self.assertEqual(self.session("linux-arm64-gl-v0", cache=kept), ["unset"])
        self.assertFalse(kept.exists())

    def test_a_file_where_the_cache_should_be_is_left_and_the_session_has_none(self):
        named = self.scratch / "sim-cache" / "mun.test"
        named.parent.mkdir()
        named.write_text("not a cache")
        self.assert_none_and_why(self.session(cache=named), named)
        self.assertEqual(named.read_text(), "not a cache")

    def test_a_file_where_a_folder_above_it_should_be_is_left_too(self):
        above = self.scratch / "sim-cache"
        above.write_text("not a folder")
        named = above / "mun.test"
        self.assert_none_and_why(self.session(cache=named), named)
        self.assertEqual(above.read_text(), "not a folder")

    def test_a_folder_this_user_cannot_write_to_is_left_with_what_it_holds(self):
        named = self.scratch / "sim-cache" / "mun.test"
        named.mkdir(parents=True)
        (named / "compiled").write_text("earlier\n")
        real = os.access

        # Said by the system's answer, not by the folder's mode: a superuser may write to any folder.
        def access(path, mode, **options):
            return False if Path(path) == named else real(path, mode, **options)

        with mock.patch.object(sim.os, "access", side_effect=access):
            told = self.session(cache=named)
        self.assert_none_and_why(told, named)
        self.assertEqual((named / "compiled").read_text(), "earlier\n")


def stat_mode(path: Path) -> int:
    return path.stat().st_mode & 0o777


if __name__ == "__main__":
    unittest.main()
