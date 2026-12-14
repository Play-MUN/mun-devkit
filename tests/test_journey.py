# Copyright 2026 Iván Moreno Mendoza
# SPDX-License-Identifier: Apache-2.0

"""The whole way from nothing to a saved game, through `mdk` alone: start a
project, build it for a console, check it, make its card, play a session
that saves, and play another that restores.

Each step is the command a developer types. The sessions run in the session
simulator inside the SDK environment; the card is made and read back by
MUN OS's own tool. What it does not show is the game on a console.

Skipped, with the reason, without the SDK environment or e2fsprogs."""

import errno
import json
import os
import shutil
import stat
import subprocess  # nosec B404: runs mdk as a developer would
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from support import MUN_OS, ROOT, isolate_git, needs

from mdk import checks, container, elf, new, osrepo
from mdk.errors import MdkError


def ready() -> str:
    try:
        if not container.image_exists():
            return "the SDK environment is not built (run `./mdk env build`)"
        osrepo.mun_card(MUN_OS).image.find_tool("mke2fs")
    except MdkError as exc:
        return exc.message
    except Exception as exc:
        return f"e2fsprogs is not installed ({exc})"
    return ""


def mdk(*arguments, cwd=None):
    return subprocess.run(  # nosec B603: this Python and this repository's mdk, no shell, with arguments the test wrote
        [sys.executable, str(ROOT / "mdk"), *arguments], capture_output=True, text=True,
        cwd=cwd, timeout=600)


@needs(ready())
class Journey(unittest.TestCase):
    def setUp(self):
        isolate_git(self)
        # Under the devkit, where the environment can reach it.
        (ROOT / ".local").mkdir(exist_ok=True)
        self.holder = Path(tempfile.mkdtemp(prefix="journey-", dir=str(ROOT / ".local")))
        self.addCleanup(shutil.rmtree, self.holder, True)
        self.project = self.holder / "star-well"

    def step(self, *arguments):
        done = mdk(*arguments, cwd=self.project if self.project.is_dir() else self.holder)
        self.assertEqual(done.returncode, 0, f"mdk {' '.join(arguments)}\n{done.stdout}\n{done.stderr}")
        return done.stdout + done.stderr

    def test_create_build_check_pack_play_save_restore(self):
        self.step("new", "star-well", "--title", "Star Well", "--id", "org.example.star-well")
        lock = json.loads((self.project / "mun-devkit.lock.json").read_text())
        self.assertEqual(lock["profile"], "linux-arm64-gl-v0")

        self.step("build")
        checked = self.step("check")
        self.assertIn("check: passed", checked)
        self.assertNotIn("warning", checked)
        # A started project compiles its own program: it requires the
        # devkit's hardening, and its build carried every option.
        self.assertIn('hardening = "required"', (self.project / "mun-project.toml").read_text())
        self.assertEqual([label for label, ok, _ in checks.hardening(elf.read(self.project / "build" / "star-well"))
                          if ok is not True], [])
        commands = json.loads((self.project / "build" / checks.COMMANDS_FILE).read_text())["commands"]
        self.assertTrue(commands)
        self.assertEqual(checks.check_build_commands(commands), [])
        for flag in ("-fstack-protector-strong", "-fstack-clash-protection", "-D_FORTIFY_SOURCE=3",
                     "-mbranch-protection=standard", "-Wl,-z,relro", "-Wl,-z,now", "-Wl,-z,noexecstack"):
            self.assertIn(flag, commands[0])
        packed = self.step("pack")
        self.assertIn("Star Well (org.example.star-well) v0.1.0, linux-arm64-gl-v0, entry content/star-well", packed)
        record = json.loads((self.project / "build" / "star-well.card.json").read_text())
        self.assertEqual(record["card"]["id"], "org.example.star-well")
        # The loader is named too: on AArch64 the stack protector's canary lives in it.
        self.assertEqual(record["entry_needs"], ["libSDL2-2.0.so.0", "libopenal.so.1", "libm.so.6", "libc.so.6",
                                                 "ld-linux-aarch64.so.1"])

        first = self.step("sim", "--container", "--fresh", "--timeout", "120", "--env", "MUN_HELLO_HEADLESS=1",
                          "--env", "MUN_HELLO_SCRIPT=up up up save wait quit")
        self.assertIn("card org.example.star-well", first)
        self.assertIn("content: hello.cfg read", first)
        self.assertIn("restore: no_save", first)
        self.assertIn("save confirmed", first)
        self.assertIn("game exited (0)", first)
        save = self.project / "build" / "sim-card" / "saves" / "org.example.star-well" / "save.json"
        self.assertEqual(json.loads(save.read_text())["payload"], {"count": 3, "saves": 1})

        second = self.step("sim", "--container", "--timeout", "120", "--env", "MUN_HELLO_HEADLESS=1",
                           "--env", "MUN_HELLO_SCRIPT=up save wait quit")
        self.assertIn("restore: ok (count 3, saves 1)", second)
        self.assertIn("save restored", second)
        self.assertEqual(json.loads(save.read_text())["payload"], {"count": 4, "saves": 2})

        # The same sources give the same program and the same card.
        entry = (self.project / "build" / "star-well").read_bytes()
        self.step("build")
        self.assertEqual((self.project / "build" / "star-well").read_bytes(), entry)
        self.step("pack")
        again = json.loads((self.project / "build" / "star-well.card.json").read_text())
        self.assertEqual(again["image_sha256"], record["image_sha256"])

    def test_the_commands_new_prints_and_writes_work_as_they_are_from_a_folder_with_spaces(self):
        # No mdk on the PATH, and a space in the way there: each line is given
        # to a shell exactly as mdk printed it and as the project's README has it.
        place = self.holder / "my games"
        place.mkdir()
        environment = {**os.environ, "PATH": "/usr/local/bin:/usr/bin:/bin"}
        made = mdk("new", "star-well", cwd=place)
        self.assertEqual(made.returncode, 0, made.stdout + made.stderr)
        printed = [line[9:] for line in made.stdout.splitlines() if line.startswith(("next     ", "         "))]
        self.assertTrue(printed[0].startswith("cd "), made.stdout)
        done = subprocess.run(  # nosec B603, B607: a shell on purpose, with the lines a person is told to type
            ["sh", "-c", " && ".join(printed)], cwd=str(place), env=environment, capture_output=True, text=True,
            timeout=900)
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        self.assertIn("saves: 1 written", done.stdout)
        self.assertTrue((place / "star-well" / "build" / "star-well.img").is_file())
        readme = (place / "star-well" / "README.md").read_text(encoding="utf-8")
        block = readme.split("```sh\n", 1)[1].split("```", 1)[0].splitlines()
        check = next(line.split("#")[0].strip() for line in block if " check" in line)
        done = subprocess.run(  # nosec B603, B607: a shell on purpose, with the README's own line
            ["sh", "-c", check], cwd=str(place / "star-well"), env=environment, capture_output=True, text=True,
            timeout=300)
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        self.assertIn("check: passed", done.stdout)

    def test_names_and_places_new_refuses(self):
        for arguments, code in ((["new", "Star Well"], "E-NEW-NAME"), (["new", "x"], "E-NEW-NAME"),
                                (["new", "ok-name", "--id", "Bad Id"], "E-CARD-ID"),
                                (["new", "ok-name", "--title", 'a "quoted" title'], "E-CARD-TITLE")):
            done = mdk(*arguments, cwd=self.holder)
            self.assertEqual(done.returncode, 1, arguments)
            self.assertIn(code, done.stderr)
        self.assertEqual(list(self.holder.iterdir()), [])
        (self.holder / "taken").mkdir()
        (self.holder / "taken" / "file").write_text("mine")
        done = mdk("new", "taken", cwd=self.holder)
        self.assertIn("E-NEW-EXISTS", done.stderr)
        self.assertEqual((self.holder / "taken" / "file").read_text(), "mine")


class NewProject(unittest.TestCase):
    """`mdk new` and the sample it starts from, with a changed sample put in
    the sample's place. No build: these need no environment."""

    def setUp(self):
        self.scratch = Path(tempfile.mkdtemp(prefix="mdk-new-"))
        self.addCleanup(shutil.rmtree, self.scratch, True)
        self.template = self.scratch / "template"
        shutil.copytree(new.TEMPLATE, self.template, ignore=shutil.ignore_patterns("build"))
        patch = mock.patch.object(new, "TEMPLATE", self.template)
        patch.start()
        self.addCleanup(patch.stop)

    def create(self, directory):
        return new.create("star-well", directory, None, None, MUN_OS)

    def test_rewording_the_sample_s_comment_does_not_stop_a_new_project(self):
        settings = self.template / "mun-project.toml"
        text = settings.read_text(encoding="utf-8")
        self.assertIn("# MUN Hello: the devkit's native sample.", text)
        settings.write_text(text.replace("# MUN Hello: the devkit's native sample.", "# MUN Hello, the first sample."),
                            encoding="utf-8")
        made = self.create(self.scratch / "games" / "star-well")
        self.assertIn('name = "star-well"', (made / "mun-project.toml").read_text(encoding="utf-8"))

    def test_a_creation_that_fails_leaves_nothing_and_the_same_command_then_works(self):
        settings = self.template / "mun-project.toml"
        good = settings.read_text(encoding="utf-8")
        settings.write_text(good.replace('id = "mun.hello"', 'id = "mun.renamed"'), encoding="utf-8")
        place = self.scratch / "games"
        place.mkdir()
        (place / "notes.txt").write_text("mine")
        with self.assertRaises(MdkError) as failed:
            self.create(place / "star-well")
        self.assertEqual(failed.exception.code, "E-NEW-TEMPLATE")
        self.assertEqual(sorted(path.name for path in place.iterdir()), ["notes.txt"])       # no half project, no leftovers
        settings.write_text(good, encoding="utf-8")
        made = self.create(place / "star-well")
        self.assertTrue((made / "src" / "main.c").is_file())
        self.assertEqual((place / "notes.txt").read_text(), "mine")
        self.assertEqual(sorted(path.name for path in place.iterdir()), ["notes.txt", "star-well"])

    def facts(self, folder):
        """What must not change about a folder that was there before: which folder it is, and its permissions."""
        found = folder.stat()
        return found.st_ino, stat.S_IMODE(found.st_mode)

    def test_the_folder_a_terminal_stands_in_is_filled_and_stays_the_same_folder(self):
        # As typed: `mdk new NAME --directory .`, then the same with the folder's whole path.
        for case, named in (("dot", lambda folder: "."), ("whole-path", str)):
            with self.subTest(case=case):
                folder = self.scratch / case / "my game"
                folder.mkdir(parents=True)
                folder.chmod(0o750)
                before = self.facts(folder)
                done = mdk("new", "orbit-probe", "--directory", named(folder), "--mun-os", str(MUN_OS), cwd=folder)
                self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
                self.assertNotIn("Traceback", done.stderr)
                self.assertEqual(self.facts(folder), before)                      # not removed and made again
                self.assertEqual(sorted(path.name for path in folder.iterdir()),
                                 sorted([".gitignore", "README.md", "mun-devkit.lock.json", *new.COPIED]))
                self.assertIn('name = "orbit-probe"', (folder / "mun-project.toml").read_text(encoding="utf-8"))
                self.assertIn("next     cd .\n", done.stdout)                     # said from where the terminal still is
                self.assertEqual(sorted(path.name for path in folder.parent.iterdir()), ["my game"])

    def test_the_staging_folder_is_known_however_the_system_names_it(self):
        # Later Pythons give the staging folder back as a whole path even when the destination was named `.`.
        folder = self.scratch / "named-dot"
        folder.mkdir()
        make = tempfile.mkdtemp
        self.addCleanup(os.chdir, os.getcwd())
        os.chdir(folder)
        with mock.patch.object(new.tempfile, "mkdtemp", lambda **named: os.path.abspath(make(**named))):
            self.create(Path("."))
        self.assertTrue((folder / "mun-project.toml").is_file())
        self.assertEqual([path.name for path in folder.iterdir() if path.name.startswith(".mdk-new-")], [])

    def test_a_failure_inside_an_existing_folder_leaves_it_empty_and_the_same_command_then_works(self):
        settings = self.template / "mun-project.toml"
        good = settings.read_text(encoding="utf-8")
        settings.write_text(good.replace('id = "mun.hello"', 'id = "mun.renamed"'), encoding="utf-8")
        folder = self.scratch / "here"
        folder.mkdir()
        before = self.facts(folder)
        with self.assertRaises(MdkError) as failed:
            self.create(folder)
        self.assertEqual(failed.exception.code, "E-NEW-TEMPLATE")
        self.assertEqual((list(folder.iterdir()), self.facts(folder)), ([], before))
        settings.write_text(good, encoding="utf-8")
        self.assertTrue((self.create(folder) / "src" / "main.c").is_file())
        self.assertEqual(self.facts(folder), before)

    def test_a_file_that_appears_while_the_project_is_made_is_kept_and_nothing_of_the_project_stays(self):
        # Someone else's file arrives in the empty folder after mdk looked and before it puts the project there:
        # one with a name of its own, and one with a name the project also has.
        for theirs in ("notes.txt", "Makefile"):
            with self.subTest(theirs=theirs):
                folder = self.scratch / f"with-{theirs}"
                folder.mkdir()
                fill = new._fill

                def fill_then_arrive(directory, destination, *rest, theirs=theirs, fill=fill):
                    fill(directory, destination, *rest)
                    (destination / theirs).write_text("theirs")

                with mock.patch.object(new, "_fill", fill_then_arrive), self.assertRaises(MdkError) as refused:
                    self.create(folder)
                self.assertEqual(refused.exception.code, "E-NEW-EXISTS")
                self.assertEqual([path.name for path in folder.iterdir()], [theirs])
                self.assertEqual((folder / theirs).read_text(), "theirs")

    def test_a_move_that_fails_half_way_takes_back_only_what_this_attempt_put_there(self):
        folder = self.scratch / "half"
        folder.mkdir()
        rename, count = os.rename, []

        def fails_on_the_third(source, target):
            count.append(target)
            if len(count) == 3:
                (folder / "arrived.txt").write_text("theirs")                    # and a neighbour arrives meanwhile
                raise OSError(errno.ENOSPC, os.strerror(errno.ENOSPC))
            rename(source, target)

        with mock.patch.object(new.os, "rename", fails_on_the_third), self.assertRaises(MdkError) as failed:
            self.create(folder)
        self.assertEqual(failed.exception.code, "E-NEW-WRITE")
        self.assertIn(os.strerror(errno.ENOSPC), failed.exception.message)
        self.assertTrue(failed.exception.remedy)
        self.assertEqual([path.name for path in folder.iterdir()], ["arrived.txt"])
        self.assertTrue((self.create(self.scratch / "half-again") / "Makefile").is_file())  # a control: the same call, unhindered

    def test_a_place_that_cannot_be_written_is_an_error_of_mdk_with_a_remedy(self):
        # A new destination, and an existing empty folder: the staging folder cannot be made.
        (self.scratch / "empty-one").mkdir()
        for folder in (self.scratch / "new-one", self.scratch / "empty-one"):
            with self.subTest(folder=folder.name):
                refusal = PermissionError(errno.EACCES, os.strerror(errno.EACCES))
                with mock.patch.object(new.tempfile, "mkdtemp", side_effect=refusal), self.assertRaises(MdkError) as failed:
                    self.create(folder)
                self.assertEqual(failed.exception.code, "E-NEW-WRITE")
                self.assertTrue(failed.exception.remedy)
                self.assertEqual(list(folder.iterdir()) if folder.exists() else [], [])

    def test_a_destination_that_is_a_file_is_refused_untouched(self):
        (self.scratch / "plain").write_text("mine")
        with self.assertRaises(MdkError) as refused:
            self.create(self.scratch / "plain")
        self.assertEqual(refused.exception.code, "E-NEW-EXISTS")
        self.assertEqual((self.scratch / "plain").read_text(), "mine")

    def test_an_empty_folder_is_filled_and_one_with_a_file_is_refused_untouched(self):
        empty = self.scratch / "empty"
        empty.mkdir()
        self.assertTrue((self.create(empty) / "mun-project.toml").is_file())
        taken = self.scratch / "taken"
        taken.mkdir()
        (taken / "file").write_text("mine")
        with self.assertRaises(MdkError) as refused:
            self.create(taken)
        self.assertEqual(refused.exception.code, "E-NEW-EXISTS")
        self.assertEqual([path.name for path in taken.iterdir()], ["file"])


if __name__ == "__main__":
    unittest.main()
