# Copyright 2026 Iván Moreno Mendoza
# SPDX-License-Identifier: Apache-2.0

"""The development reference of MUN OS (mdk/osrepo.py): a second, local set
of the lock's facts about another exact revision, used only when a run asks
for it by name. The published pin and its strict mode are untouched by it.

The checkout used here is the one the tests run against. Recorded as a
reference it must give the published lock's own facts when it is the pinned
revision: that is the independent value these tests compare with."""

import contextlib
import hashlib
import io
import json
import os
import shlex
import shutil
import subprocess  # nosec B404: asks Git about a checkout, as mdk does
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from support import MUN_OS, needs

from mdk import cli, osbounds, osrepo, presentation
from mdk.errors import MdkError

PUBLISHED = json.loads(osrepo.LOCK_FILE.read_text(encoding="utf-8"))
GIT = shutil.which("git")


def git(root, *arguments):
    done = subprocess.run(  # nosec B603: the git found on PATH, no shell, with the test's own arguments
        [
            GIT,
            "-C",
            str(root),
            "-c",
            "user.name=test",
            "-c",
            "user.email=test@example.invalid",
            "-c",
            "commit.gpgsign=false",
            *arguments,
        ],
        capture_output=True,
        text=True,
        check=True,
        env=osrepo._git_environment(),
    )
    return done.stdout.strip()


class Scratch(unittest.TestCase):
    """This computer's reference file in a scratch folder, and none of the
    variables that choose a reference or strict mode: a test sets its own."""

    def setUp(self):
        self.scratch = Path(tempfile.mkdtemp(prefix="mdk-reference-")).resolve()
        self.addCleanup(shutil.rmtree, self.scratch, True)
        self.file = self.scratch / "mun-os.reference.json"
        for patch in (mock.patch.object(osrepo, "REFERENCE_FILE", self.file), mock.patch.dict(os.environ)):
            patch.start()
            self.addCleanup(patch.stop)
        os.environ.pop(osrepo.REFERENCE_VARIABLE, None)
        os.environ.pop("MDK_STRICT_PIN", None)
        self.published = osrepo.LOCK_FILE.read_bytes()
        self.addCleanup(lambda: self.assertEqual(osrepo.LOCK_FILE.read_bytes(), self.published))  # never written

    def asking(self, value="development", strict=False):
        return mock.patch.dict(
            os.environ, {osrepo.REFERENCE_VARIABLE: value, **({"MDK_STRICT_PIN": "1"} if strict else {})}
        )


@needs("" if GIT and (MUN_OS / ".git").exists() else "the MUN OS under test is not a Git checkout")
class Reference(Scratch):
    def test_a_reference_records_the_checkout_s_own_facts(self):
        made = osrepo.write_reference(MUN_OS)
        self.assertEqual(json.loads(self.file.read_text(encoding="utf-8")), made)
        # The checkout's facts, asked of Git and of the files here, not of mdk.
        self.assertEqual(made["commit"], git(MUN_OS, "rev-parse", "HEAD"))
        self.assertEqual(made["trees"], {tree: git(MUN_OS, "rev-parse", f"HEAD:{tree}") for tree in PUBLISHED["trees"]})
        self.assertEqual(
            made["files_sha256"],
            {name: hashlib.sha256((MUN_OS / name).read_bytes()).hexdigest() for name in PUBLISHED["files_sha256"]},
        )
        self.assertTrue(made["release"].startswith("development "))
        if made["commit"] == PUBLISHED["commit"]:  # the pinned revision itself: then also the lock's values
            self.assertEqual((made["trees"], made["files_sha256"]), (PUBLISHED["trees"], PUBLISHED["files_sha256"]))

    def test_it_is_used_only_when_asked_for_by_name(self):
        osrepo.write_reference(MUN_OS)
        changed = json.loads(self.file.read_text(encoding="utf-8"))
        changed["trees"] = {tree: "0" * 40 for tree in changed["trees"]}
        self.file.write_text(json.dumps(changed), encoding="utf-8")
        self.assertEqual(osrepo.lock(), PUBLISHED)  # a reference lying about is not looked at
        with self.asking():
            found = osrepo.identity(MUN_OS)
            self.assertEqual(found["pin"], "differs")
            self.assertIn("development reference", osrepo.describe(found))

    def test_asking_for_one_that_is_not_there_or_not_known_is_said(self):
        with self.asking(), self.assertRaises(MdkError) as missing:
            osrepo.lock()
        self.assertEqual(missing.exception.code, "E-OS-REFERENCE")
        self.assertIn("mdk os reference", missing.exception.remedy)
        with self.asking("nightly"), self.assertRaises(MdkError) as unknown:
            osrepo.lock()
        self.assertEqual(unknown.exception.code, "E-OS-REFERENCE")

    def test_a_folder_that_is_not_a_checkout_cannot_be_a_reference(self):
        with self.assertRaises(MdkError) as refused:
            osrepo.write_reference(self.scratch)
        self.assertEqual(refused.exception.code, "E-OS-REFERENCE")
        self.assertFalse(self.file.exists())


@needs("" if GIT else "git is not installed")
class Revision(Scratch):
    """The exact revision and the tools, told apart, on a small repository
    that has the trees and files the lock names and a launcher beside them."""

    def setUp(self):
        super().setUp()
        self.os = self.scratch / "os"
        for name in (
            list(PUBLISHED["files_sha256"])
            + list(osbounds.SOURCES)
            + [f"{tree}/{file}" for tree in PUBLISHED["trees"] for file in ("tool.py", "mun_card/__init__.py")]
            + ["launcher.py"]
        ):
            (self.os / name).parent.mkdir(parents=True, exist_ok=True)
            (self.os / name).write_text(f"first {name}\n")
        git(self.scratch, "init", "-q", str(self.os))
        git(self.os, "add", "-A")
        git(self.os, "commit", "-q", "-m", "first")
        self.first = git(self.os, "rev-parse", "HEAD")
        osrepo.write_reference(self.os)

    def launcher_only_commit(self):
        (self.os / "launcher.py").write_text("second\n")
        git(self.os, "commit", "-q", "-am", "the launcher alone")

    def test_the_very_commit_is_exact_and_strict_mode_takes_it(self):
        with self.asking(strict=True):
            found = osrepo.identity(self.os)
            self.assertEqual((found["pin"], found["exact"]), ("match", True))
            self.assertEqual(osrepo.require(str(self.os), quiet=True), self.os)

    def test_a_bound_changed_since_the_commit_is_not_that_revision_s(self):
        # mdk reads the largest entry and the launch store from these files; the lock names no hash of them.
        for source in osbounds.SOURCES:
            with self.subTest(source=source), self.asking(strict=True):
                (self.os / source).write_text("changed\n")
                found = osrepo.identity(self.os)
                self.assertEqual(
                    (found["pin"], found["differences"]), ("differs", [f"{source} has uncommitted changes"])
                )
                with self.assertRaises(MdkError) as refused:
                    osrepo.require(str(self.os), quiet=True)
                self.assertEqual(refused.exception.code, "E-OS-PIN")
                with self.assertRaises(MdkError) as unmade:
                    osrepo.write_reference(self.os)
                self.assertEqual(unmade.exception.code, "E-OS-REFERENCE")
                git(self.os, "checkout", "-q", "--", source)

    def test_the_command_told_after_recording_reads_that_checkout_and_not_the_fetched_one(self):
        chosen = self.scratch / "a mun os"  # with a space: the command is typed as it is printed
        shutil.copytree(self.os, chosen)
        (chosen / "launcher.py").write_text("later\n")
        git(chosen, "commit", "-q", "-am", "a later revision")
        said = io.StringIO()
        with mock.patch.object(osrepo, "FETCHED", self.os), contextlib.redirect_stdout(said):
            self.assertEqual(cli.main(["os", "reference", "--mun-os", str(chosen)]), 0)
            [line] = [line for line in said.getvalue().splitlines() if line.startswith("next ")]
            words = shlex.split(line)[1:]
            command = words.index("mdk")
            with mock.patch.dict(os.environ, [word.split("=", 1) for word in words[:command]]):
                os.environ.pop("MUN_OS_DIR", None)
                asked = cli.parser().parse_args(words[command + 1 :])
                self.assertEqual(osrepo.require(asked.mun_os, quiet=True), chosen)
                # Recorded and not chosen, the one in use is still the fetched one: strict mode does not take it.
                self.assertEqual(osrepo.find(), self.os)
                with self.assertRaises(MdkError) as refused:
                    osrepo.require(quiet=True)
                self.assertEqual(refused.exception.code, "E-OS-PIN")

    def refused_as_an_exact_revision(self):
        """What the checkout says of itself as it is now, after seeing that
        nothing takes it for the revision it was recorded at."""
        kept = self.file.read_bytes()
        with self.assertRaises(MdkError) as refused:
            osrepo.require(str(self.os), quiet=True)
        self.assertEqual(refused.exception.code, "E-OS-PIN")
        with self.assertRaises(MdkError) as unmade:
            osrepo.write_reference(self.os)
        self.assertEqual(unmade.exception.code, "E-OS-REFERENCE")
        self.assertEqual(self.file.read_bytes(), kept)  # the reference that was good stays
        found = osrepo.identity(self.os)
        self.assertEqual(found["pin"], "differs")
        return found["differences"]

    def test_whatever_mdk_reads_is_the_revision_s_or_the_revision_is_not_exact(self):
        # Every part mdk reads, and so mounts in the build environment, whether or not the reference has a hash of it.
        # The repository starts without some of them, as a release that lacks them does: one added there counts too.
        for part in osrepo.parts_read():
            name = part if Path(part).suffix else f"{part}/new.c"  # a folder, by a file of it
            path = self.os / name
            first = path.read_bytes() if path.exists() else None
            path.parent.mkdir(parents=True, exist_ok=True)
            with self.subTest(part=part, there=first is not None), self.asking(strict=True):
                path.write_text("changed\n")
                self.assertEqual(len(self.refused_as_an_exact_revision()), 1)
                if first is None:
                    path.unlink()
                else:
                    path.unlink()
                    self.assertEqual(len(self.refused_as_an_exact_revision()), 1)  # taken away
                    path.write_bytes(first)
                self.assertEqual(osrepo.identity(self.os)["pin"], "match")
                self.assertEqual(osrepo.require(str(self.os), quiet=True), self.os)
                osrepo.write_reference(self.os)

    def test_what_mdk_reads_has_every_list_of_a_profile_and_the_compositor_s_sources(self):
        # The two sides that read them, asked: the records of the profiles, and what a session's module is built from.
        records = (osrepo.DEVKIT_ROOT / "contracts" / "profiles").glob("*.json")
        lists = {json.loads(record.read_text(encoding="utf-8"))["source"] for record in records} - {None}
        self.assertLessEqual(lists | {presentation.SOURCES, *osbounds.SOURCES}, set(osrepo.parts_read()))

    def test_a_file_mdk_does_not_read_changes_nothing(self):
        beside = self.os / Path(osbounds.LAUNCH_STORE).with_name("another.service")
        beside.write_text("of the launcher, not read here\n")
        with self.asking(strict=True):
            self.assertEqual(osrepo.require(str(self.os), quiet=True), self.os)

    def test_a_new_file_counts_whatever_git_was_told_to_show(self):
        git(self.os, "config", "status.showUntrackedFiles", "no")
        path = self.os / presentation.SOURCES / "added.c"
        path.parent.mkdir(parents=True)
        path.write_text("int added;\n")
        with self.asking(strict=True):
            self.assertEqual(self.refused_as_an_exact_revision(), [f"{presentation.SOURCES} has uncommitted changes"])

    def test_a_state_git_cannot_tell_is_not_taken_for_a_clean_one(self):
        (self.os / ".git" / "index").write_bytes(b"not an index")
        with self.asking(strict=True):
            for line in self.refused_as_an_exact_revision():
                self.assertIn("cannot tell", line)

    def test_without_strict_mode_a_change_is_said_and_work_goes_on(self):
        name = osbounds.CARD_SERVICE
        (self.os / name).write_text("changed\n")
        said = io.StringIO()
        with self.asking(), contextlib.redirect_stderr(said):
            self.assertEqual(osrepo.require(str(self.os)), self.os)
        self.assertIn(f"{name} has uncommitted changes", said.getvalue())

    def test_another_commit_with_the_same_tools_is_compatible_and_not_exact(self):
        self.launcher_only_commit()
        with self.asking():
            found = osrepo.identity(self.os)
            self.assertEqual((found["pin"], found["exact"], found["differences"]), ("match", False, []))
            self.assertIn(f"at another revision than {self.first[:12]}", osrepo.describe(found))
            self.assertEqual(osrepo.require(str(self.os), quiet=True), self.os)  # relaxed: the tools are enough
        with self.asking(strict=True), self.assertRaises(MdkError) as refused:
            osrepo.require(str(self.os), quiet=True)
        self.assertEqual(refused.exception.code, "E-OS-PIN")
        self.assertIn(self.first, refused.exception.detail)

    def test_os_info_describes_and_the_commands_that_need_the_revision_are_the_gate(self):
        # Strict mode, another commit, the same tools: `mdk os info` says so and ends with 0;
        # what refuses that revision is a command that needs it (`require`, as `mdk check` calls it).
        self.launcher_only_commit()
        said = io.StringIO()
        with self.asking(strict=True):
            with contextlib.redirect_stdout(said):
                status = cli.main(["os", "info", "--mun-os", str(self.os)])
            with self.assertRaises(MdkError) as refused:
                osrepo.require(str(self.os), quiet=True)
        self.assertEqual(status, 0)
        self.assertIn(f"at another revision than {self.first[:12]}", said.getvalue())
        self.assertEqual(refused.exception.code, "E-OS-PIN")

    def test_a_changed_tool_or_file_differs_committed_or_not(self):
        tree = next(iter(PUBLISHED["trees"]))
        (self.os / tree / "tool.py").write_text("edited, not committed\n")
        with self.asking():
            found = osrepo.identity(self.os)
            self.assertEqual((found["pin"], found["exact"]), ("differs", True))
            self.assertIn(f"{tree} has uncommitted changes", found["differences"])
        git(self.os, "commit", "-q", "-am", "a tool")
        name = next(iter(PUBLISHED["files_sha256"]))
        (self.os / name).write_text("another list\n")
        with self.asking(strict=True):
            found = osrepo.identity(self.os)
            self.assertEqual((found["pin"], found["exact"]), ("differs", False))
            self.assertEqual(len(found["differences"]), 2)  # the tree, and the file
            with self.assertRaises(MdkError) as refused:
                osrepo.require(str(self.os), quiet=True)
            self.assertEqual(refused.exception.code, "E-OS-PIN")

    def test_a_copy_without_git_is_unverified_and_claims_nothing(self):
        # As inside the build environment, where only the card tool is mounted
        # and the host has already checked the checkout.
        partial = self.scratch / "partial"
        tree = next(iter(PUBLISHED["trees"]))
        shutil.copytree(self.os / tree, partial / tree)
        with self.asking(strict=True):
            found = osrepo.identity(partial)
            self.assertEqual((found["pin"], found["exact"], found["commit"]), ("unverified", None, None))
            self.assertIn("not verified here", osrepo.describe(found))
            self.assertEqual(osrepo.require(str(partial), quiet=True), partial)


if __name__ == "__main__":
    unittest.main()
