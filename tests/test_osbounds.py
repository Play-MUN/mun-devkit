# Copyright 2026 Iván Moreno Mendoza
# SPDX-License-Identifier: Apache-2.0

"""The largest entry and the launch store are the ones the MUN OS in use
states (mdk/osbounds.py), whatever the devkit's own records say.

Two kinds of MUN OS here. The one the tests run against, whose figures are
read in tests/test_profiles.py from its own source. And stand-ins: a folder
with the two files that state the bounds, given other figures. A stand-in
shows that mdk follows what a MUN OS states; it says nothing about what any
console copies."""

import json
import os
import shutil
import subprocess  # nosec B404: runs mdk as a developer would
import sys
import tempfile
import unittest
from pathlib import Path

from godot3 import environment
from support import MUN_OS, ROOT, SAMPLE, Scratch, needs, packed_as
from test_checks import codes, elf_header
from test_pack import ENTRY, e2fsprogs

from mdk import checks, container, osbounds, osrepo, project
from mdk.errors import MdkError

MIB = 1024 * 1024
PROFILES = sorted(path.stem for path in (ROOT / "contracts" / "profiles").glob("*.json"))
# As a card service states its bound, in a file nobody can run: reading it is all that is done with it.
SERVICE = "import a_module_no_computer_has\nBEFORE = 1\nSTAGE_MAX_BYTES = {entry}\n"
MOUNT = "[Mount]\nType=tmpfs\nOptions=mode=0711,size={store},nosuid,nodev,noatime\n"


def state(root: Path, entry="64 * 1024 * 1024", store="128M", service=SERVICE, mount=MOUNT):
    """Write in the folder `root` the two files with which a MUN OS states its bounds."""
    for source, text in (
        (osbounds.CARD_SERVICE, service.format(entry=entry)),
        (osbounds.LAUNCH_STORE, mount.format(store=store)),
    ):
        (root / source).parent.mkdir(parents=True, exist_ok=True)
        (root / source).write_text(text, encoding="utf-8")


def stand_in(root: Path, **figures) -> Path:
    """What mdk uses of the MUN OS in use, copied to `root`, with bounds of its own."""
    shutil.copytree(MUN_OS / "tools" / "mun-card", root / "tools" / "mun-card")
    lists = Path(osbounds.LAUNCH_STORE).parent
    shutil.copytree(MUN_OS / lists, root / lists)
    for name in osrepo.lock()["files_sha256"]:
        (root / name).parent.mkdir(parents=True, exist_ok=True)
        shutil.copy(MUN_OS / name, root / name)
    state(root, **figures)
    return root


class Stated(Scratch):
    def test_the_figures_are_the_ones_the_mun_os_states_however_it_writes_them(self):
        for entry, store, wanted in (
            ("64 * 1024 * 1024", "128M", (64 * MIB, 128 * MIB)),
            ("192 * 1024 * 1024", "256M", (192 * MIB, 256 * MIB)),
            ("201326592", "262144k", (192 * MIB, 256 * MIB)),
            ("3 * (1024 * 1024)", "1G", (3 * MIB, 1024 * MIB)),
            ("4097", "8192", (4097, 8192)),
        ):
            with self.subTest(entry=entry, store=store):
                state(self.scratch, entry=entry, store=store)
                found = osbounds.stated(self.scratch)
                self.assertEqual((found["entry_max_bytes"], found["launch_store_bytes"]), wanted)

    def test_a_copy_without_those_files_states_nothing_and_the_record_serves(self):
        self.assertEqual(osbounds.stated(self.scratch), {})
        name = "linux-arm64-v0"  # it lists no packages, so an empty folder is a MUN OS to it
        self.assertEqual(project.profile_record(name, self.scratch), project.profile_record(name))

    def test_a_bound_that_cannot_be_read_with_certainty_is_refused_never_guessed(self):
        for wrong in (
            {"entry": "limit()"},
            {"entry": "0"},
            {"entry": "-1"},
            {"entry": "True"},
            {"entry": "64.0 * 1024"},
            {"entry": "'64M'"},
            {"entry": "1\nSTAGE_MAX_BYTES = 2"},
            {"entry": "2\nSTAGE_MAX_BYTES *= 3"},
            {"entry": "2\nif BEFORE:\n    STAGE_MAX_BYTES = 1"},
            {"entry": "2\nfor STAGE_MAX_BYTES in (1, 3):\n    pass"},
            {"entry": "2\ndel STAGE_MAX_BYTES"},
            {"entry": "2\nfrom another import STAGE_MAX_BYTES"},
            {"entry": "2\nimport another as STAGE_MAX_BYTES"},
            {"entry": "2\ndef STAGE_MAX_BYTES():\n    pass"},
            {"entry": "2\ndef less():\n    global STAGE_MAX_BYTES\n    STAGE_MAX_BYTES = 1"},
            {"service": "if True:\n    STAGE_MAX_BYTES = {entry}\n"},
            {"service": "STAGE_MAX_BYTES, AFTER = {entry}, 2\n"},
            {"service": "ANOTHER_NAME = {entry}\n"},
            {"service": "STAGE_MAX_BYTES = = {entry}\n"},
            {"store": "50%"},
            {"store": "0"},
            {"store": "128M,size=256M"},
            {"mount": "[Mount]\nOptions=mode=0711,nosuid\n"},
        ):
            with self.subTest(wrong=wrong):
                state(self.scratch, **wrong)
                with self.assertRaises(MdkError) as refused:
                    osbounds.stated(self.scratch)
                self.assertEqual(refused.exception.code, "E-OS-TOOLS")
                self.assertIn(str(self.scratch), refused.exception.message)

    def test_a_mount_that_sets_its_options_more_than_once_is_refused_whatever_the_last_say(self):
        # To systemd the last ones replace the whole list, with a size or without one.
        for more in (
            "Options=mode=0711,size=128M",
            "Options = mode=0711,size=128M",
            "   Options=mode=0711,size=128M",
            "\tOptions\t=size=256M",
            "Options=nosuid,nodev",
            "Options=",
            "[Install]\nWantedBy=multi-user.target\n[Mount]\nOptions=size=128M",
        ):
            with self.subTest(more=more):
                state(self.scratch, entry="192 * 1024 * 1024", store="256M", mount=MOUNT + more + "\n")
                with self.assertRaises(MdkError) as refused:
                    osbounds.stated(self.scratch)
                self.assertEqual(refused.exception.code, "E-OS-TOOLS")
                self.assertIn(osbounds.LAUNCH_STORE, refused.exception.message)

    def test_a_mount_with_a_line_that_goes_on_in_the_next_is_refused(self):
        for mount in (
            "[Mount]\nOptions=size={store},\\\nnosuid\n",
            "[Unit]\nDescription=Games \\\n[Mount]\nOptions=size={store}\n",  # systemd reads no [Mount] here
        ):
            with self.subTest(mount=mount):
                state(self.scratch, mount=mount)
                with self.assertRaises(MdkError) as refused:
                    osbounds.stated(self.scratch)
                self.assertEqual(refused.exception.code, "E-OS-TOOLS")

    def test_a_mount_s_options_are_found_as_systemd_finds_them(self):
        for mount in (
            MOUNT.replace("Options=", " \t Options = "),
            MOUNT + "# Options=size=1M\n  ; Options=size=2M\\\n",
            "[Unit]\nOptions=size=1M\n" + MOUNT + "[Install]\nOptions=size=2M\n",
        ):
            with self.subTest(mount=mount):
                state(self.scratch, store="256M", mount=mount)
                self.assertEqual(osbounds.stated(self.scratch)["launch_store_bytes"], 256 * MIB)

    def test_a_service_that_only_reads_its_limit_is_read(self):
        state(self.scratch, entry="3 * 1024\ndef over(size):\n    return size > STAGE_MAX_BYTES")
        self.assertEqual(osbounds.stated(self.scratch)["entry_max_bytes"], 3 * 1024)

    def test_one_bound_without_the_other_is_refused_not_completed_from_the_record(self):
        for missing, there in (osbounds.SOURCES, reversed(osbounds.SOURCES)):
            with self.subTest(missing=missing):
                state(self.scratch, entry="192 * 1024 * 1024", store="256M")
                (self.scratch / missing).unlink()
                with self.assertRaises(MdkError) as refused:
                    project.profile_record("linux-arm64-v0", self.scratch)
                self.assertEqual(refused.exception.code, "E-OS-TOOLS")
                self.assertIn(f"has {there} and not {missing}", refused.exception.message)

    def test_a_store_with_no_room_beside_the_largest_entry_is_refused(self):
        for entry, store, taken in ((8191, 8192, True), (8192, 8192, False), (8193, 8192, False)):
            with self.subTest(entry=entry, store=store):
                state(self.scratch, entry=str(entry), store=str(store))
                if taken:
                    self.assertEqual(osbounds.stated(self.scratch)["entry_max_bytes"], entry)
                    continue
                with self.assertRaises(MdkError) as refused:
                    osbounds.stated(self.scratch)
                self.assertEqual(refused.exception.code, "E-OS-TOOLS")
                self.assertIn(f"{entry} bytes", refused.exception.message)


class Checked(Scratch):
    def test_each_mun_os_s_own_limit_is_taken_and_one_byte_more_is_not(self):
        # An earlier and a later revision, side by side: the same devkit, the same entry, each one's answer.
        entry = self.scratch / "game"
        entry.write_bytes(elf_header(183))
        for mib in (32, 64, 192):
            holder = stand_in(self.scratch / str(mib), entry=f"{mib} * 1024 * 1024", store=f"{mib + 64}M")
            for name in PROFILES:
                profile = project.profile_record(name, holder)
                for size, expected in ((mib * MIB, []), (mib * MIB + 1, ["E-SIZE"])):
                    with self.subTest(profile=name, size=size):
                        os.truncate(entry, size)
                        errors, _, facts = checks.check_entry(entry, profile)
                        self.assertEqual((codes(errors), facts["size"]), (expected, size))
                        for error in errors:
                            self.assertIn(f"at most {mib} MiB ({mib * MIB} bytes)", error.message)
                said = checks.limits(profile, {"size": mib * MIB})
                self.assertEqual((said["entry_max_bytes"], said["launch_store_left_bytes"]), (mib * MIB, 64 * MIB))


@needs("" if ENTRY.is_file() else f"{ENTRY.relative_to(ROOT)} is not built (run `make sample`)")
@needs("" if e2fsprogs() else "e2fsprogs (mke2fs, debugfs) is not installed")
class Packed(Scratch):
    def test_the_game_is_packed_at_the_limit_and_refused_a_byte_past_it_before_anything_is_made(self):
        # The sample as it is, with a MUN OS that takes exactly its size, and with one that takes a byte less.
        target = self.scratch / "hello"
        (target / "build").mkdir(parents=True)
        shutil.copy(SAMPLE / "mun-project.toml", target)
        shutil.copy(ENTRY, target / "build")
        shutil.copytree(SAMPLE / "build" / "content", target / "build" / "content")
        size = ENTRY.stat().st_size
        there = sorted(path.name for path in (target / "build").iterdir())
        for limit, taken in ((size - 1, False), (size, True)):
            with self.subTest(limit=limit):
                holder = stand_in(self.scratch / f"os-{limit}", entry=str(limit))
                done = subprocess.run(  # nosec B603: this Python and this repository's mdk, no shell, with arguments the test wrote
                    [sys.executable, str(ROOT / "mdk"), "pack", "--project", str(target), "--mun-os", str(holder)],
                    capture_output=True,
                    text=True,
                )
                made = sorted(set(path.name for path in (target / "build").iterdir()) - set(there))
                if taken:
                    self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
                    self.assertIn(packed_as("hello-mun"), made)
                else:
                    self.assertEqual((done.returncode, made), (1, []))
                    self.assertIn("E-SIZE", done.stdout)
                    self.assertIn(f"({limit} bytes)", done.stdout)
                    self.assertIn("E-CHECK", done.stderr)


@needs(environment())
class InTheEnvironment(unittest.TestCase):
    def test_mdk_reads_there_the_bounds_of_the_same_mun_os(self):
        # `mdk sim --container` checks the project again inside: with another figure it would give another answer.
        folder = Path(tempfile.mkdtemp(prefix="bounds-", dir=str(ROOT / ".local")))
        self.addCleanup(shutil.rmtree, folder, True)
        holder = stand_in(folder / "os", entry="192 * 1024 * 1024", store="256M")
        (folder / "work").mkdir()
        ask = (
            "import json, sys; from pathlib import Path; sys.path.insert(0, '/opt/mun-devkit/tools/mdk'); "
            "from mdk import osbounds; print(json.dumps(osbounds.stated(Path('/opt/mun-os'))))"
        )
        for root, wanted in ((holder, osbounds.stated(holder)), (MUN_OS, osbounds.stated(MUN_OS))):
            done = container.run(["python3", "-c", ask], folder / "work", root, capture=True)
            self.assertEqual(done.returncode, 0, done.stderr)
            self.assertEqual(json.loads(done.stdout), wanted)
            self.assertEqual(sorted(wanted), ["entry_max_bytes", "launch_store_bytes"])


if __name__ == "__main__":
    unittest.main()
