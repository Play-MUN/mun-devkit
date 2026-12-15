# Copyright 2026 Iván Moreno Mendoza
# SPDX-License-Identifier: Apache-2.0

"""A card's MUN Shape package (MUN OS's docs/shape.md): named with
card.shape, judged by MUN OS's own checker in `mdk check`, put on the card by
MUN OS's card tool in `mdk pack`, and read back from the image.

The packages are MUN OS's own: its sample `sea`, and its defective fixtures,
each listed there with the block a console drops for it (none listed: the
package is not used at all). What a console would use of a card is asked of
MUN OS's tool on the image, apart from mdk."""

import importlib
import json
import shutil
import subprocess  # nosec B404: runs mdk and MUN OS's card tool
import sys
import unittest
from unittest import mock

from support import MUN_OS, ROOT, SAMPLE, Scratch, needs
from test_pack import ENTRY, e2fsprogs

from mdk import checks, osrepo, pack, project
from mdk.errors import MdkError

TOOLS = osrepo.mun_card(MUN_OS)
SHAPETOOLS = importlib.import_module("mun_card.shapetools")     # the module behind `mun-card shape`
SEA = MUN_OS / "examples" / "shape" / "sea"


def fixture(dropping: bool) -> str:
    """A defective package of MUN OS's own list: one whose fault drops a block,
    or one whose fault leaves the package unused."""
    return next(name for name, (_, _, block, _) in SHAPETOOLS.FIXTURES.items()
                if name not in SHAPETOOLS.FIXTURE_READY and bool(block) == dropping)


def codes(findings):
    return [finding.code for finding in findings]


PROJECT = ('[project]\nname = "shaped"\n[card]\nid = "mun.shaped"\ntitle = "Shaped"\nversion = "1.0.0"\n'
           'profile = "{profile}"\n{shape}[build]\nrun = "true"\nentry = "build/shaped"\n{content}')


class Check(Scratch):
    """What `mdk check` says of a package, by MUN OS's checker."""

    def project(self, shape='shape = "shape"\n', profile="linux-arm64-gl-v0", content='content = "build/content"\n'):
        (self.scratch / "mun-project.toml").write_text(PROJECT.format(profile=profile, shape=shape, content=content))
        (self.scratch / "build" / "content").mkdir(parents=True, exist_ok=True)
        return project.load(self.scratch, MUN_OS)

    def sea(self, folder="shape"):
        SHAPETOOLS.init_package(self.scratch / folder, example=SEA)

    def test_a_package_a_console_would_use_whole_passes_and_is_reported(self):
        self.sea()
        errors, warnings, used = checks.check_shape(self.project(), MUN_OS)
        self.assertEqual((errors, warnings), ([], []))
        declared = json.loads((SEA / "shape.json").read_text())["format"]
        self.assertEqual((used["folder"], used["state"], used["format"]), ("shape", "ready", declared))
        report = checks.check_project(self.project(), MUN_OS)
        self.assertEqual(report["shape"], used)
        self.assertIn(f"shape    shape: {declared}, a console would use all of it", checks.render(report))

    def test_a_package_a_console_would_use_in_part_or_not_at_all_is_refused_unless_allowed(self):
        for dropping, state in ((True, "partial"), (False, "unused")):
            name = fixture(dropping)
            code = SHAPETOOLS.FIXTURES[name][1]
            with self.subTest(fixture=name):
                folder = SHAPETOOLS.write_fixture(self.scratch / "fixtures", name).relative_to(self.scratch)
                errors, warnings, used = checks.check_shape(self.project(f'shape = "{folder}"\n'), MUN_OS)
                self.assertEqual((codes(errors), warnings, used["state"]), (["E-SHAPE"], [], state))
                self.assertIn(f"[{code}]", errors[0].message)
                allowed = self.project(f'shape = "{folder}"\nshape_partial = true\n')
                errors, warnings, used = checks.check_shape(allowed, MUN_OS)
                self.assertEqual((errors, codes(warnings), used["state"]), ([], ["W-SHAPE-PARTIAL"], state))
                self.assertIn(f"[{code}]", warnings[0].message)

    def test_a_folder_that_is_not_there_or_holds_no_package_is_refused(self):
        errors, _, used = checks.check_shape(self.project(), MUN_OS)
        self.assertEqual((codes(errors), used), (["E-SHAPE"], None))
        (self.scratch / "shape").mkdir()
        errors, _, used = checks.check_shape(self.project(), MUN_OS)
        # docs/shape.md: shape.json that is not a readable file is `shape_unreadable`, and the package unused.
        self.assertEqual((codes(errors), used["state"]), (["E-SHAPE"], "unused"))
        self.assertIn("[shape_unreadable]", errors[0].message)

    def test_a_package_inside_the_content_is_refused(self):
        # The name is MUN's, for the package the card tool puts there: with card.shape or without it.
        self.sea(f"build/content/{TOOLS.shape.PACKAGE_DIR}")
        for shape in ("", 'shape = "shape"\n'):
            with self.subTest(shape=shape):
                if shape:
                    self.sea()
                errors, _, _ = checks.check_shape(self.project(shape), MUN_OS)
                self.assertEqual(codes(errors), ["E-SHAPE"])

    def test_a_profile_without_content_cannot_carry_a_package(self):
        self.sea()
        errors, _, used = checks.check_shape(self.project(profile="linux-arm64-v0", content=""), MUN_OS)
        self.assertEqual((codes(errors), used["state"]), (["E-SHAPE"], "ready"))

    def test_the_project_file_says_what_shape_and_shape_partial_are(self):
        for shape in ("shape = 3\n", 'shape = ""\n', "shape_partial = true\n", 'shape = "shape"\nshape_partial = "yes"\n'):
            with self.subTest(shape=shape), self.assertRaises(MdkError) as refused:
                self.project(shape)
            self.assertEqual(refused.exception.code, "E-PROJECT")
        with self.assertRaises(MdkError) as outside:
            checks.check_shape(self.project('shape = "../elsewhere"\n'), MUN_OS)
        self.assertEqual(outside.exception.code, "E-PROJECT")


@needs("" if ENTRY.is_file() else f"{ENTRY.relative_to(ROOT)} is not built (run `make sample`)")
@needs("" if e2fsprogs() else "e2fsprogs (mke2fs, debugfs) is not installed")
class Pack(Scratch):
    """The sample packed with a package: the card carries it as checked."""

    def project_copy(self, shape=""):
        target = self.scratch / "hello"
        if target.exists():
            shutil.rmtree(target)
        (target / "build").mkdir(parents=True)
        settings = (SAMPLE / "mun-project.toml").read_text()
        (target / "mun-project.toml").write_text(settings.replace("\n[build]", f"{shape}\n[build]", 1))
        shutil.copy(ENTRY, target / "build")
        shutil.copytree(SAMPLE / "build" / "content", target / "build" / "content")
        return target

    def mdk_pack(self, target):
        return subprocess.run(  # nosec B603: this Python and this repository's mdk, no shell, with arguments the test wrote
            [sys.executable, str(ROOT / "mdk"), "pack", "--project", str(target)], capture_output=True, text=True)

    def card_tool(self, *arguments):
        """MUN OS's own tool, asked here and not through mdk."""
        return subprocess.run(  # nosec B603: this Python and the MUN OS checkout's card tool, no shell, on an image the test made
            osrepo.card_tool(MUN_OS) + list(arguments), capture_output=True, text=True)

    def test_the_card_carries_the_package_and_the_record_says_what_a_console_reads(self):
        target = self.project_copy('shape = "shape"\n')
        SHAPETOOLS.init_package(target / "shape", example=SEA)
        done = self.mdk_pack(target)
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        image = target / "build" / "hello-mun.img"
        record = json.loads((target / "build" / "hello-mun.card.json").read_text())
        seen = json.loads(self.card_tool("inspect", str(image), "--json").stdout)
        self.assertEqual((record["shape"], record["shape"]["state"]), (seen["shape"], "ready"))
        self.assertEqual(self.card_tool("shape", "check", str(image)).returncode, 0)     # all of it used
        self.assertIn(f"Shape {seen['shape']['format']}, ready", done.stdout)
        # Without card.shape the card has no package, and the record says nothing of one.
        target = self.project_copy()
        self.assertEqual(self.mdk_pack(target).returncode, 0)
        self.assertNotIn("shape", json.loads((target / "build" / "hello-mun.card.json").read_text()))

    def test_a_package_used_in_part_goes_on_the_card_only_when_allowed(self):
        name = fixture(dropping=True)
        target = self.project_copy('shape = "shape"\n')
        shutil.copytree(SHAPETOOLS.write_fixture(self.scratch / "fixtures", name), target / "shape")
        image = target / "build" / "hello-mun.img"
        refused = self.mdk_pack(target)
        self.assertNotEqual(refused.returncode, 0)
        self.assertIn("E-SHAPE", refused.stdout + refused.stderr)
        self.assertFalse(image.exists())
        (target / "mun-project.toml").write_text((target / "mun-project.toml").read_text().replace(
            'shape = "shape"\n', 'shape = "shape"\nshape_partial = true\n'))
        done = self.mdk_pack(target)
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        record = json.loads((target / "build" / "hello-mun.card.json").read_text())
        seen = json.loads(self.card_tool("inspect", str(image), "--json").stdout)
        self.assertEqual((record["shape"], record["shape"]["state"]), (seen["shape"], "partial"))
        self.assertEqual(self.card_tool("shape", "check", str(image)).returncode, 2)     # a part dropped

    def test_a_card_that_does_not_read_back_as_checked_is_refused(self):
        target = self.project_copy('shape = "shape"\n')
        SHAPETOOLS.init_package(target / "shape", example=SEA)
        run = subprocess.run

        def inspected_otherwise(command, **options):
            done = run(command, **options)
            if "inspect" in command:
                seen = json.loads(done.stdout)
                seen["shape"]["state"] = "unused"            # what a card that lost its package would read as
                done = subprocess.CompletedProcess(done.args, done.returncode, json.dumps(seen), done.stderr)
            return done

        with mock.patch.object(pack.subprocess, "run", side_effect=inspected_otherwise), \
                self.assertRaises(MdkError) as refused:
            pack.pack(project.load(target, MUN_OS), MUN_OS)
        self.assertEqual(refused.exception.code, "E-SHAPE")
        self.assertFalse((target / "build" / "hello-mun.card.json").exists())


if __name__ == "__main__":
    unittest.main()
