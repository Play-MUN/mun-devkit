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

    def at(self, target, act):
        """Run `act` once, immediately before the system call that would bring
        `target` into being, whichever call that is; the call itself then runs
        as it is (or `act` raises in its place). Gives the list that says
        whether it happened: a test that injects nothing proves nothing."""
        fired = []

        def hooked(real, where, creates=lambda args: True):
            def call(*args, **named):
                named_path = args[where] if len(args) > where else None
                if (not fired and isinstance(named_path, (str, os.PathLike)) and creates(args)
                        and Path(os.path.abspath(named_path)) == target):
                    fired.append(real.__name__)
                    act()
                return real(*args, **named)
            return call

        ways = [("rename", 1, lambda args: True), ("link", 1, lambda args: True), ("symlink", 1, lambda args: True),
                ("mkdir", 0, lambda args: True), ("open", 0, lambda args: bool(args[1] & os.O_CREAT))]
        for name, where, creates in ways:
            patch = mock.patch.object(os, name, hooked(getattr(os, name), where, creates))
            patch.start()
            self.addCleanup(patch.stop)
        return fired

    def no_room(self):
        raise OSError(errno.ENOSPC, os.strerror(errno.ENOSPC))

    def tree(self, folder):
        return sorted(str(path.relative_to(folder)) for path in folder.rglob("*") if not path.is_dir())

    def test_a_file_that_arrives_just_before_its_namesake_is_put_there_is_never_replaced(self):
        # After every look mdk takes, immediately before the project's own Makefile would be put in the folder.
        folder = self.scratch / "late"
        folder.mkdir()
        before = self.facts(folder)
        fired = self.at(folder / "Makefile", lambda: (folder / "Makefile").write_text("theirs"))
        with self.assertRaises(MdkError) as refused:
            self.create(folder)
        self.assertTrue(fired)
        self.assertEqual(refused.exception.code, "E-NEW-EXISTS")
        self.assertEqual((self.tree(folder), (folder / "Makefile").read_text()), (["Makefile"], "theirs"))
        self.assertEqual(self.facts(folder), before)

    def test_a_neighbour_that_arrives_while_the_project_is_put_there_stays_beside_it(self):
        folder = self.scratch / "neighbour"
        folder.mkdir()
        fired = self.at(folder / "Makefile", lambda: (folder / "notes.txt").write_text("theirs"))
        self.create(folder)
        self.assertTrue(fired)
        self.assertEqual((folder / "notes.txt").read_text(), "theirs")
        self.assertIn('name = "star-well"', (folder / "mun-project.toml").read_text(encoding="utf-8"))

    def test_a_failure_half_way_takes_back_everything_when_nobody_touched_it(self):
        folder = self.scratch / "half"
        folder.mkdir()
        before = self.facts(folder)
        fired = self.at(folder / "tests", self.no_room)
        with self.assertRaises(MdkError) as failed:
            self.create(folder)
        self.assertTrue(fired)
        self.assertEqual(failed.exception.code, "E-NEW-WRITE")
        self.assertIn(os.strerror(errno.ENOSPC), failed.exception.message)
        self.assertIn("nothing of this attempt was left behind", failed.exception.remedy)
        self.assertEqual((list(folder.iterdir()), self.facts(folder)), ([], before))
        self.assertTrue((self.create(folder) / "Makefile").is_file())            # and the same command then works

    def test_a_failure_half_way_keeps_what_someone_else_wrote_meanwhile(self):
        """The project's `src` and `Makefile` are already in the folder when a
        later entry fails. What someone did to them since is theirs."""
        def a_new_file(folder):
            (folder / "src" / "studio.txt").write_text("theirs")
            return "src/studio.txt"

        def an_edit_in_place(folder):
            (folder / "Makefile").write_text("theirs")
            return "Makefile"

        def a_saved_replacement(folder):                                         # as an editor saves: beside, then over
            (folder / "editor-save.tmp").write_text("theirs")
            os.replace(folder / "editor-save.tmp", folder / "Makefile")
            return "Makefile"

        def a_neighbour(folder):
            (folder / "arrived.txt").write_text("theirs")
            return "arrived.txt"

        for theirs in (a_new_file, an_edit_in_place, a_saved_replacement, a_neighbour):
            with self.subTest(theirs=theirs.__name__):
                folder = self.scratch / theirs.__name__
                folder.mkdir()
                kept = []

                def interferes(theirs=theirs, folder=folder, kept=kept):
                    kept.append(theirs(folder))
                    self.no_room()

                fired = self.at(folder / "tests", interferes)
                with self.assertRaises(MdkError) as failed:
                    self.create(folder)
                self.assertTrue(fired)
                self.assertEqual(failed.exception.code, "E-NEW-WRITE")
                self.assertEqual(self.tree(folder), kept)                        # theirs, and nothing of the project
                self.assertEqual((folder / kept[0]).read_text(), "theirs")
                if theirs is not a_neighbour:                                    # the folder is not as it was: say so
                    self.assertIn(kept[0], failed.exception.remedy)
                    self.assertNotIn("nothing of this attempt was left behind", failed.exception.remedy)

    def test_edited_files_that_cannot_go_back_to_their_names_are_each_kept_and_found_where_the_error_says(self):
        """A file system without hard links: an edited file cannot be returned
        to its name without the risk of replacing, so it stays where it was
        examined. Two files of one name in different folders, as a game may
        well have, with neither, one or both edited meanwhile."""
        for name in ("content", "src"):
            (self.template / name / "notes.txt").write_text(f"the sample's {name}/notes.txt")
        both = ("content/notes.txt", "src/notes.txt")
        for links in (False, True):
            for edited in ((), both[1:], both[:1], both):
                with self.subTest(links=links, edited=edited):
                    folder = self.scratch / f"links-{links}-{len(edited)}-{'-'.join(edited).replace('/', '_')}"
                    folder.mkdir()

                    def edits_then_fails(folder=folder, edited=edited):
                        for path in edited:
                            (folder / path).write_text(f"their {path}")
                        self.no_room()

                    fired = self.at(folder / "tests", edits_then_fails)
                    refusal = OSError(errno.EPERM, os.strerror(errno.EPERM))
                    link = mock.patch.object(new.placing.os, "link", side_effect=None if links else refusal,
                                             wraps=os.link if links else None)
                    with link, self.assertRaises(MdkError) as failed:
                        self.create(folder)
                    self.assertTrue(fired)
                    left = self.tree(folder)
                    # Every edit is there to be read, and nothing else is.
                    self.assertEqual(sorted((folder / path).read_text() for path in left),
                                     sorted(f"their {path}" for path in edited))
                    for path in left:
                        self.assertIn(path, failed.exception.remedy)             # said where it is now
                    for path in edited:
                        self.assertIn(path, failed.exception.remedy)             # and which file of the project it was
                        where = path if links else next(now for now in left if now.endswith("-kept/" + path))
                        self.assertEqual((folder / where).read_text(), f"their {path}")
                    if not edited:
                        self.assertIn("nothing of this attempt was left behind", failed.exception.remedy)

    def test_the_error_locates_an_edit_that_cannot_be_read_after_the_move(self):
        folder = self.scratch / "unreadable"
        folder.mkdir()
        read = Path.read_bytes

        def edit_then_fail():
            (folder / "README.md").write_bytes(b"my notes")
            self.no_room()

        def unreadable(path):
            if path.parent.name.endswith("-kept") and path.name == "README.md":
                raise PermissionError(errno.EACCES, os.strerror(errno.EACCES))
            return read(path)

        fired = self.at(folder / "tests", edit_then_fail)
        with mock.patch.object(Path, "read_bytes", unreadable), self.assertRaises(MdkError) as failed:
            self.create(folder)
        self.assertTrue(fired)
        self.assertEqual(failed.exception.code, "E-NEW-WRITE")
        left, = self.tree(folder)
        self.assertEqual((folder / left).read_bytes(), b"my notes")
        self.assertIn(left, failed.exception.remedy)

    def test_a_file_cut_short_while_it_is_written_is_taken_back(self):
        folder = self.scratch / "cut-short"
        folder.mkdir()
        copy, count = shutil.copyfileobj, []

        def stops_at_the_second(source, target, *rest):
            count.append(target)
            if len(count) == 2:
                target.write(source.read(10))
                target.flush()
                self.no_room()
            copy(source, target, *rest)

        with mock.patch.object(new.placing.shutil, "copyfileobj", stops_at_the_second), \
                self.assertRaises(MdkError) as failed:
            self.create(folder)
        self.assertEqual((failed.exception.code, list(folder.iterdir())), ("E-NEW-WRITE", []))

    def test_a_folder_that_appears_where_a_new_project_goes_is_not_replaced(self):
        # The destination did not exist when mdk looked; someone makes it while the project is being made.
        fill = new._fill
        for case, holds in (("empty", None), ("taken", "notes.txt")):
            with self.subTest(case=case):
                folder = self.scratch / "appears" / case

                def fill_then_appear(directory, destination, *rest, holds=holds):
                    fill(directory, destination, *rest)
                    destination.mkdir()
                    destination.chmod(0o750)
                    if holds:
                        (destination / holds).write_text("theirs")

                with mock.patch.object(new, "_fill", fill_then_appear):
                    if holds:
                        with self.assertRaises(MdkError) as refused:
                            self.create(folder)
                        self.assertEqual(refused.exception.code, "E-NEW-EXISTS")
                        self.assertEqual(self.tree(folder), [holds])
                    else:
                        self.create(folder)
                        self.assertTrue((folder / "src" / "main.c").is_file())
                self.assertEqual(stat.S_IMODE(folder.stat().st_mode), 0o750)     # the folder they made, as they made it
                self.assertEqual(sorted(path.name for path in folder.parent.iterdir()), ["empty", "taken"][:1 + bool(holds)])

    def test_a_new_project_s_files_are_as_the_sample_s(self):
        # A control for the way the project is put in place: contents and permissions of every file, both ways in.
        (self.scratch / "there").mkdir()
        for folder in (self.scratch / "there", self.scratch / "fresh"):
            made = self.create(folder)
            for item in new.COPIED:
                for source in ([self.template / item] if (self.template / item).is_file()
                               else [path for path in (self.template / item).rglob("*") if path.is_file()]):
                    target = made / source.relative_to(self.template)
                    self.assertEqual(stat.S_IMODE(target.stat().st_mode), stat.S_IMODE(source.stat().st_mode), target)
                    if source.name not in ("Makefile", "mun-project.toml", "hello.cfg"):
                        self.assertEqual(target.read_bytes(), source.read_bytes(), target)
            self.assertEqual([path.name for path in folder.parent.iterdir() if path.name.startswith(".mdk-new-")], [])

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
