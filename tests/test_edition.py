# Copyright 2026 Iván Moreno Mendoza
# SPDX-License-Identifier: Apache-2.0

"""A game's save and cache in the simulator, kept by the edition of its
build as a console keeps them (MUN OS's docs/library.md): the edition mdk
reads of a build is the one its package has, another build starts with no
save and no cache, going back finds the earlier build's again, and what an
mdk from before editions left is nobody's.

The games of `Kept` are stand-ins that run on this computer; the editions
there are made up, two different names, since what is under test is what is
kept under each. The edition itself is tested with the sample's build
against the package MUN OS's own tool makes of it."""

import json
import re
import shutil
import subprocess  # nosec B404: packs a copy of the sample, as a developer would
import sys
import unittest
from pathlib import Path
from unittest import mock

from support import MUN_OS, PATIENCE, ROOT, SAMPLE, SAVES, Scratch, kept_in, needs
from test_pack import ENTRY, e2fsprogs

from mdk import edition, osrepo, project, sim

A, B = edition.Edition("a" * 64), edition.Edition("b" * 64)

# Says what save and what cache it found, then saves one more and leaves a file in its cache.
GAME = """import json, os, socket
found = os.environ["MUN_SAVE_FILE"]
count = json.load(open(found))["payload"]["count"] if os.path.exists(found) else 0
cache = os.environ.get("XDG_CACHE_HOME")
warm = sorted(os.listdir(cache)) if cache else None
json.dump({"count": count, "warm": warm}, open(os.environ["TOLD"], "w"))
if os.environ.get("PLAY"):
    link = socket.socket(socket.AF_UNIX)
    link.connect(os.environ["MUN_SAVE_SOCKET"])
    link.sendall(json.dumps({"type": "save", "schema": 1, "data": {"count": count + 1}}).encode() + b"\\n")
    assert json.loads(link.makefile().readline())["ok"]
if cache:
    open(os.path.join(cache, "compiled"), "w").close()
"""


class Kept(Scratch):
    """Sessions of two builds of one game, and what each finds."""

    ID = "game.moon"

    def setUp(self):
        super().setUp()
        self.entry = self.scratch / "game"
        self.entry.write_text(f"#!{sys.executable}\n{GAME}")
        self.entry.chmod(0o755)
        self.root = self.scratch / "sim-card"
        self.saves = self.root / "saves"

    def card(self, build=edition.UNTOLD, version="1.0.0", card_id=ID, **options):
        return sim.SimCard(self.root, card_id, version, SAVES, edition=build, **options)

    def session(self, build, *, play=False, fresh=False, cache=True, **options):
        """One session of `build`: its record, and what the game found."""
        told = self.scratch / "told"
        told.unlink(missing_ok=True)
        launch = sim.Launch(self.entry, "linux-arm64-wayland-v0", root=self.scratch,
                            extra_env={"TOLD": str(told), **({"PLAY": "1"} if play else {})},
                            cache=self.scratch / "sim-cache" / build.folder(self.ID) if cache else None)

        class Server:
            environment, alive, stop = dict, staticmethod(lambda: True), staticmethod(lambda: True)

        with mock.patch.object(sim.display_server, "start", return_value=Server()):
            record = sim.simulate(self.card(build, **options), launch, sim.StopPolicy(timeout=PATIENCE),
                                  log=lambda line: None, fresh=fresh)
        self.assertEqual((record["result"], sim.status(record)), ("exited", 0))
        return record, json.loads(told.read_text())

    def test_another_build_starts_with_nothing_and_going_back_finds_the_first_one_s(self):
        self.assertEqual(self.session(A, play=True)[1], {"count": 0, "warm": []})
        self.assertEqual(self.session(A, play=True)[1], {"count": 1, "warm": ["compiled"]})
        record, found = self.session(B, version="1.0.1")
        self.assertEqual(found, {"count": 0, "warm": []})
        self.assertEqual(record["restore"], {"present": False})
        self.assertEqual(record["edition"], {"digest": "b" * 64, "save_kept_by": "edition",
                                             "other_saves": [f"{self.ID}@{'a' * 64}"]})
        self.assertIn(f"did not use: {self.ID}@{'a' * 64} ", sim.describe(record))
        self.assertEqual(self.session(B, play=True, version="1.0.1")[1], {"count": 0, "warm": ["compiled"]})
        # Back: the first build's own two saves and its cache, and nothing of what the other did.
        record, found = self.session(A)
        self.assertEqual(found, {"count": 2, "warm": ["compiled"]})
        self.assertNotIn("did not use", sim.describe(record))       # it found its own: the rest is no news
        self.assertEqual(self.session(A, cache=False)[1], {"count": 2, "warm": None})
        self.assertEqual(self.session(B, version="1.0.1")[1]["count"], 1)

    def earlier(self):
        """What an mdk from before editions kept for this game: a save and its previous copy, by the ID alone."""
        card = self.card()
        for count in (6, 7):
            self.assertTrue(card.write("searlier", 1, {"count": count})["ok"])
        self.assertEqual(card.directory, self.saves / self.ID)
        return self.holds(card.directory)

    def holds(self, folder):
        return {path.name: path.read_bytes() for path in folder.iterdir()}

    def test_what_an_earlier_mdk_kept_stays_as_it_was_and_is_no_build_s_own(self):
        held = self.earlier()
        self.assertEqual(sorted(held), ["save.json", "save.json.prev"])
        for build, options in ((A, {"play": True}), (B, {"play": True}), (A, {"fresh": True}), (B, {})):
            record, found = self.session(build, **options)
            self.assertIn(self.ID, record["edition"]["other_saves"])
            self.assertLess(found["count"], 2)                      # its own, never the seven of before
            self.assertEqual(self.holds(self.saves / self.ID), held)

    def test_as_an_official_title_every_build_goes_on_with_one_save_and_each_keeps_its_cache(self):
        self.earlier()
        record, found = self.session(A, play=True, official=True)
        self.assertEqual(found, {"count": 7, "warm": []})
        self.assertEqual((record["edition"]["digest"], record["edition"]["save_kept_by"]), ("a" * 64, "title"))
        self.assertEqual(self.session(B, official=True)[1], {"count": 8, "warm": []})
        self.assertEqual(self.session(A, official=True)[1], {"count": 8, "warm": ["compiled"]})
        self.assertEqual(self.session(A)[1]["count"], 0)            # and none of it is a build's own

    def test_a_fresh_start_gives_up_the_save_of_its_build_and_no_other(self):
        self.earlier()
        for build in (A, B):
            self.session(build, play=True)
        before = {name: self.holds(self.saves / name) for name in (self.ID, B.folder(self.ID))}
        self.assertEqual(self.session(A, fresh=True)[1], {"count": 0, "warm": ["compiled"]})
        self.assertFalse((self.saves / A.folder(self.ID)).exists())
        self.assertEqual({name: self.holds(self.saves / name) for name in before}, before)
        self.assertEqual([path.name for path in self.scratch.glob("sim-card.*")], [])

    def test_a_fresh_start_that_never_began_leaves_every_save_where_it_was(self):
        for build in (A, B):
            self.session(build, play=True)
        before = {path.name: self.holds(path) for path in self.saves.iterdir()}
        card = self.card(A)
        aside = card.set_aside("s1")
        self.assertEqual(sorted(path.name for path in self.saves.iterdir()), [B.folder(self.ID)])
        card.put_back(aside)
        self.assertEqual({path.name: self.holds(path) for path in self.saves.iterdir()}, before)

    def test_a_game_whose_id_begins_like_another_s_has_no_part_in_it(self):
        for card_id in ("game.moon2", "game.moon-b", "game"):
            self.card(A, card_id=card_id).write("sother", 1, {"count": 1})
        self.assertEqual(self.card(B).others(), [])
        self.assertEqual(self.card(B, card_id="game.moon2").others(), [A.folder("game.moon2")])


def description(directory: Path, **changes) -> Path:
    """The sample's project copied to `directory` with its build, `changes` made to its [card] keys."""
    (directory / "build").mkdir(parents=True)
    text = (SAMPLE / "mun-project.toml").read_text(encoding="utf-8")
    for key, value in changes.items():
        [line] = re.findall(rf'(?m)^{key} = "[^"]*"$', text)
        text = text.replace(line, f'{key} = "{value}"')
    (directory / "mun-project.toml").write_text(text, encoding="utf-8")
    return directory


class Untold(Scratch):
    """A build whose edition cannot be told still runs, and why is said."""

    def of(self, directory):
        return edition.of_build(project.load(directory, MUN_OS), MUN_OS)

    def test_a_mun_os_that_gives_none(self):
        directory = description(self.scratch / "hello")
        with mock.patch.object(osrepo, "tells_editions", return_value=False):
            told = self.of(directory)
        self.assertEqual((told.digest, told.folder("mun.hello")), (None, "mun.hello"))
        self.assertIn("gives a game no edition", told.why)

    def test_a_profile_the_mun_os_in_use_makes_no_package_for(self):
        found = project.load(description(self.scratch / "hello"), MUN_OS)
        found.profile = {**found.profile, "profile": "linux-arm64-next-v0", "card_variant": "game-next"}
        told = edition.of_build(found, MUN_OS)
        self.assertIsNone(told.digest)
        self.assertIn("makes no package for linux-arm64-next-v0", told.why)

    def test_a_build_its_tool_would_refuse_names_the_tool_s_own_code(self):
        directory = description(self.scratch / "hello")
        self.assertIn("[game_binary_missing]", self.of(directory).why)       # nothing is built
        (directory / "build" / "hello-mun").write_text("no program\n")
        (directory / "build" / "content").mkdir()
        (directory / "build" / "content" / "link").symlink_to("nowhere")
        self.assertIn("[content_symlink]", self.of(directory).why)
        self.assertIsNone(self.of(directory).digest)


@needs("" if ENTRY.is_file() else f"{ENTRY.relative_to(ROOT)} is not built (run `make sample`)")
@needs("" if e2fsprogs() else "e2fsprogs (mke2fs, debugfs) is not installed")
class Packed(Scratch):
    """The edition read of a build, with no image made, is the one MUN OS's
    tool reads from the image `mdk pack` makes of the same build."""

    def built(self, name, more="", **changes):
        directory = description(self.scratch / name, **changes)
        shutil.copy(ENTRY, directory / "build")
        shutil.copytree(SAMPLE / "build" / "content", directory / "build" / "content")
        with (directory / "mun-project.toml").open("a", encoding="utf-8") as settings:
            settings.write(more)
        return directory

    def both(self, directory):
        """What mdk reads of the build, held to what its package has."""
        read = edition.of_build(project.load(directory, MUN_OS), MUN_OS)
        done = subprocess.run(  # nosec B603: this Python and this repository's mdk, no shell, with arguments the test wrote
            [sys.executable, str(ROOT / "mdk"), "pack", "--project", str(directory), "--json"],
            capture_output=True, text=True, timeout=300)
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertEqual(read.digest, json.loads(done.stdout).get("edition"), read.why)
        self.assertIsNotNone(read.digest)
        save, cache = kept_in(directory)
        self.assertEqual((save.name, cache.name), (f"mun.hello@{read.digest}",) * 2)
        return read.digest

    def test_it_is_the_package_s_whatever_the_project_declares(self):
        plain = self.built("plain")
        seen = {self.both(plain)}
        (plain / "build" / "content" / "música").mkdir()
        (plain / "build" / "content" / "música" / "with space.txt").write_text("more of the game")
        script = plain / "build" / "content" / "run.sh"
        script.write_text("#!/bin/sh\n")
        script.chmod(0o755)
        seen.add(self.both(plain))
        seen.add(self.both(self.built("version", version="0.1.1")))
        seen.add(self.both(self.built("title", title="Another title")))
        seen.add(self.both(self.built("menu", '\n[menu.gallery]\nlabel = "Galería: todo"\nicon = "gallery"\n')))
        seen.add(self.both(self.built("panel", '\n[front_display]\napi = "mun-display/1"\n')))
        seen.add(self.both(self.built("saves", '\n[saves]\ndirectory = ".hello/save"\nunits = ["*.sav"]\n'
                                      'checks = ["any"]\nmax_bytes = 4096\n')))
        self.assertEqual(len(seen), 7)                              # each is another game to a console


if __name__ == "__main__":
    unittest.main()
