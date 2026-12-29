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

import contextlib
import errno
import io
import json
import os
import re
import shutil
import subprocess  # nosec B404: packs a copy of the sample, as a developer would
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from support import MUN_OS, PATIENCE, ROOT, SAMPLE, SAVES, Scratch, kept_in, needs
from test_pack import ENTRY, e2fsprogs

from mdk import cli, edition, osrepo, project, sim
from mdk.errors import MdkError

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

    def test_with_no_edition_every_build_shares_one_save_and_a_fresh_start_gives_it_up_for_all(self):
        # As a Godot 4 game with a MUN OS that lacks its profile: no build has an edition to be told apart by.
        shared = edition.Edition(None, "the MUN OS in use makes no package for its profile")
        self.assertEqual(self.session(shared, play=True)[1], {"count": 0, "warm": []})
        record, found = self.session(shared, version="1.0.1")       # another build: it goes on with both
        self.assertEqual(found, {"count": 1, "warm": ["compiled"]})
        self.assertIn("the save is kept by the game's ID, one for all its builds", sim.describe(record))
        self.assertEqual([path.name for path in self.saves.iterdir()], [self.ID])
        self.assertEqual(self.session(shared, version="1.0.1", fresh=True)[1], {"count": 0, "warm": ["compiled"]})
        self.assertEqual(self.session(shared)[1], {"count": 0, "warm": ["compiled"]})       # the first build's is gone too

    def test_a_fresh_start_that_never_began_leaves_every_save_where_it_was(self):
        for build in (A, B):
            self.session(build, play=True)
        before = {path.name: self.holds(path) for path in self.saves.iterdir()}
        card = self.card(A)
        aside = card.set_aside("s1")
        self.assertEqual(sorted(path.name for path in self.saves.iterdir()), [B.folder(self.ID)])
        card.put_back(aside)
        self.assertEqual({path.name: self.holds(path) for path in self.saves.iterdir()}, before)

    def test_a_build_whose_edition_could_not_be_read_is_given_none_of_it(self):
        self.earlier()
        for build in (A, B):
            self.session(build, play=True)
        before = {str(path): path.read_bytes() for path in self.scratch.rglob("*")
                  if path.is_file() and {"sim-card", "sim-cache"} & set(path.parts)}
        self.assertEqual(len(before), 6)
        unread = edition.Edition(None, "it was not read", failed=True)
        for fresh in (False, True):
            with self.subTest(fresh=fresh), self.assertRaises(MdkError) as refused:
                self.session(unread, play=True, fresh=fresh, cache=False)
            self.assertEqual(refused.exception.code, "E-SIM-EDITION")
            self.assertFalse((self.scratch / "told").exists())
        record, found = self.session(unread, official=True, cache=False)
        self.assertEqual(found, {"count": 7, "warm": None})
        self.assertEqual(record["cache"], {"given": False, "why": "the edition it is kept by could not be read"})
        self.assertEqual({name: Path(name).read_bytes() for name in before}, before)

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
    """What is said of a build with no edition: whether the MUN OS in use
    gives it none, or gives one that could not be read (`failed`)."""

    def of(self, directory):
        return edition.of_build(project.load(directory, MUN_OS), MUN_OS)

    def test_a_mun_os_that_gives_none(self):
        directory = description(self.scratch / "hello")
        with mock.patch.object(osrepo, "tells_editions", return_value=False):
            told = self.of(directory)
        self.assertEqual((told.digest, told.failed, told.folder("mun.hello")), (None, False, "mun.hello"))
        self.assertIn("gives a game no edition", told.why)

    def test_a_profile_the_mun_os_in_use_makes_no_package_for(self):
        found = project.load(description(self.scratch / "hello"), MUN_OS)
        found.profile = {**found.profile, "profile": "linux-arm64-next-v0", "card_variant": "game-next"}
        told = edition.of_build(found, MUN_OS)
        self.assertEqual((told.digest, told.failed, told.folder("mun.hello")), (None, False, "mun.hello"))
        self.assertIn("makes no package for linux-arm64-next-v0", told.why)

    def test_a_build_its_tool_would_refuse_names_the_tool_s_own_code(self):
        directory = description(self.scratch / "hello")
        self.assertIn("[game_binary_missing]", self.of(directory).why)       # nothing is built
        (directory / "build" / "hello-mun").write_text("no program\n")
        (directory / "build" / "content").mkdir()
        (directory / "build" / "content" / "link").symlink_to("nowhere")
        told = self.of(directory)
        self.assertIn("[content_symlink]", told.why)
        self.assertEqual((told.digest, told.failed), (None, True))


class Unread(Scratch):
    """A build that has an edition for a console, which could not be read
    here: `mdk sim` runs no session and leaves every save and cache as it
    was, with `--fresh` too. The save by the ID alone is another build's or
    an official title's, and only `--as-official` asks for it."""

    ID = "mun.hello"

    def setUp(self):
        super().setUp()
        self.project = description(self.scratch / "hello")
        self.build = self.project / "build"
        self.content = self.build / "content"
        self.content.mkdir()
        entry = self.build / "hello-mun"
        entry.write_text(f"#!{sys.executable}\n{GAME}")
        entry.chmod(0o755)
        self.told = self.scratch / "told"
        own = kept_in(self.project)[0].name
        self.assertRegex(own, f"^{self.ID}@[0-9a-f]{{64}}$")
        # What a session of this build, one of another and an mdk from before editions would have left.
        for name, count in ((own, 2), (f"{self.ID}@{'b' * 64}", 4), (self.ID, 6)):
            self.keep(name, count)
        self.held = self.holds()
        self.assertEqual(sum(name.endswith("save.json.prev") for name in self.held), 3)

    def keep(self, name, count):
        """A save, its previous copy and a cache in the folders called `name`."""
        whose = edition.Edition(name.partition("@")[2] or None)
        card = sim.SimCard(self.build / "sim-card", self.ID, "0.1.0", SAVES, edition=whose)
        self.assertEqual(card.directory.name, name)
        for value in (count, count + 1):
            self.assertTrue(card.write("searlier", 1, {"count": value})["ok"])
        cache = self.build / "sim-cache" / name
        cache.mkdir(parents=True)
        (cache / "compiled").write_text(name)

    def holds(self):
        """Every file under build/ but the build's own: the saves, their copies, the caches and anything new."""
        return {str(path.relative_to(self.build)): path.read_bytes() for path in self.build.rglob("*")
                if path.is_file() and self.content not in path.parents and path.name != "hello-mun"}

    def sim(self, *options, play=False):
        """`mdk sim --json` in this process, so that a test can make a call of the system's fail under it: its
        status, its record if it gave one, what the game found if it ran, and what was said."""
        self.told.unlink(missing_ok=True)
        out, said = io.StringIO(), self.scratch / "said"
        given = ["sim", "--project", str(self.project), "--mun-os", str(MUN_OS), "--json", "--timeout", str(PATIENCE),
                 "--env", f"TOLD={self.told}", *(["--env", "PLAY=1"] if play else []), *options]
        with said.open("w", encoding="utf-8") as errors, contextlib.redirect_stdout(out), contextlib.redirect_stderr(errors):
            status = cli.main(given)
        found = json.loads(self.told.read_text()) if self.told.exists() else None
        return status, (json.loads(out.getvalue()) if out.getvalue() else None), found, said.read_text(encoding="utf-8")

    def too_deep(self):
        """A build the card tool refuses: a folder more than the levels an edition is read within."""
        self.assertIsNotNone(osrepo.content_bounds(MUN_OS))
        (self.content / "/".join(["f"] * 65)).mkdir(parents=True)
        return contextlib.nullcontext()

    def no_space(self):
        """No room for the build's copy in the temporary folder, as the system says it to the tool that makes it."""
        full = OSError(errno.ENOSPC, os.strerror(errno.ENOSPC))
        return mock.patch.object(osrepo.mun_card(MUN_OS).image, "stage_card", side_effect=full)

    def no_folder(self):
        """No temporary folder for that copy."""
        return self.refused_folder(making=True)

    def left_behind(self):
        """The copy, read whole and not removed: what would be left there is said, not passed over."""
        return self.refused_folder(making=False)

    @contextlib.contextmanager
    def refused_folder(self, making):
        real, denied = tempfile.TemporaryDirectory, PermissionError(errno.EACCES, os.strerror(errno.EACCES))

        class Refused(real):
            def __init__(self, *args, **named):
                if making:
                    raise denied
                super().__init__(*args, **named)

            def __exit__(self, *raised):
                super().__exit__(*raised)
                raise denied

        with mock.patch.object(edition.tempfile, "TemporaryDirectory", Refused):
            yield

    CAUSES = {"too_deep": "[edition_too_large]", "no_space": os.strerror(errno.ENOSPC),
              "no_folder": os.strerror(errno.EACCES), "left_behind": os.strerror(errno.EACCES)}

    def test_no_session_is_run_and_every_save_and_cache_stays(self):
        for cause, words in self.CAUSES.items():
            with getattr(self, cause)():
                for options in ((), ("--fresh",), ("--no-cache",), ("--fresh", "--no-cache")):
                    with self.subTest(cause=cause, options=options):
                        status, record, found, said = self.sim(*options, play=True)
                        self.assertEqual((status, record, found), (1, None, None), said)
                        self.assertIn("E-SIM-EDITION", said)
                        self.assertIn(words, said)
                        self.assertIn("--as-official", said)
                        self.assertEqual(self.holds(), self.held)
            shutil.rmtree(self.content / "f", ignore_errors=True)
        # Once it can be read again, the build finds its own: nothing was lost, and nothing given to it.
        self.assertEqual(self.sim()[2], {"count": 3, "warm": None})

    def test_as_an_official_title_it_still_runs_with_the_save_by_id_and_no_cache(self):
        for cause in self.CAUSES:
            with self.subTest(cause=cause), getattr(self, cause)(), \
                    mock.patch.object(sim, "simulate", wraps=sim.simulate) as run:
                before = self.holds()
                status, record, found, said = self.sim("--as-official")
                self.assertEqual((status, found["count"]), (0, 7), said)
                self.assertIsNone(run.call_args.args[1].cache)
                self.assertEqual((record["edition"]["digest"], record["edition"]["save_kept_by"]), (None, "title"))
                self.assertIn(self.CAUSES[cause], record["edition"]["why"])
                self.assertEqual(self.holds(), before)
            shutil.rmtree(self.content / "f", ignore_errors=True)
        # And it is the run's to give up, as before: that save and no other, and no cache.
        with self.no_space():
            status, record, found, said = self.sim("--as-official", "--fresh")
        self.assertEqual((status, found["count"]), (0, 0), said)
        given_up = {f"sim-card/saves/{self.ID}/{name}" for name in ("save.json", "save.json.prev")}
        self.assertEqual(self.holds(), {name: data for name, data in self.held.items() if name not in given_up})

    def test_what_was_already_refused_for_a_reason_of_its_own_still_says_that_one(self):
        with self.no_space():
            for code, options in (("E-ARGUMENT", ("--env", "NOTHING")), ("E-FAULT", ("--fail", "not-a-code")),
                                  ("E-SIM-ENV", ("--env", "HOME=/tmp"))):
                with self.subTest(code=code):
                    self.assertIn(code, self.sim(*options)[3])
        (self.build / "hello-mun").unlink()
        status, record, _, said = self.sim("--fresh")
        self.assertEqual((status, record), (1, None))
        self.assertIn("E-ENTRY", said)
        self.assertNotIn("E-SIM-EDITION", said)
        self.assertEqual(self.holds(), self.held)

    def test_with_a_mun_os_that_gives_no_edition_the_save_is_the_one_by_id_as_ever(self):
        with mock.patch.object(osrepo, "tells_editions", return_value=False):
            status, record, found, said = self.sim(play=True)
            self.assertEqual((status, found["count"]), (0, 7), said)
            self.assertIn("gives a game no edition", record["edition"]["why"])
            self.assertEqual(self.sim()[2]["count"], 8)
            self.assertEqual(self.sim("--fresh")[2]["count"], 0)
        after = self.holds()
        self.assertEqual({name: after[name] for name in after if "@" in name},
                         {name: data for name, data in self.held.items() if "@" in name})

    def test_a_game_with_directory_saves_keeps_them_too(self):
        with (self.project / "mun-project.toml").open("a", encoding="utf-8") as settings:
            settings.write('\n[saves]\ndirectory = ".hello/save"\nunits = ["*.sav"]\nchecks = ["any"]\nmax_bytes = 4096\n')
        with mock.patch.object(sim, "_ends_tracked", return_value=True):         # else refused here for not being Linux
            for cause in self.CAUSES:
                with getattr(self, cause)():
                    for options in ((), ("--fresh",)):
                        with self.subTest(cause=cause, options=options):
                            status, record, found, said = self.sim(*options)
                            self.assertEqual((status, record, found), (1, None, None), said)
                            self.assertIn("E-SIM-EDITION", said)
                            self.assertEqual(self.holds(), self.held)
                shutil.rmtree(self.content / "f", ignore_errors=True)

    def test_an_edition_that_could_not_be_read_names_no_folder(self):
        unread = edition.Edition(None, "it was not read", failed=True)
        with self.assertRaises(MdkError) as refused:
            unread.folder(self.ID)
        self.assertEqual(refused.exception.code, "E-SIM-EDITION")
        self.assertIn("it was not read", refused.exception.render())
        with self.assertRaises(MdkError):
            _ = sim.SimCard(self.build / "sim-card", self.ID, "0.1.0", SAVES, edition=unread).directory
        shared = sim.SimCard(self.build / "sim-card", self.ID, "0.1.0", SAVES, edition=unread, official=True)
        self.assertEqual(shared.directory.name, self.ID)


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
