# Copyright 2026 Iván Moreno Mendoza
# SPDX-License-Identifier: Apache-2.0

"""The development reference of MUN OS (mdk/osrepo.py): a second, local set
of the lock's facts about another exact revision, used only when a run asks
for it by name. The published pin and its strict mode are untouched by it.

The checkout used here is the one the tests run against. Recorded as a
reference it must give the published lock's own facts when it is the pinned
revision: that is the independent value these tests compare with."""

import json
import os
import shutil
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from support import MUN_OS, needs

from mdk import osrepo
from mdk.errors import MdkError

PUBLISHED = json.loads(osrepo.LOCK_FILE.read_text(encoding="utf-8"))
GIT = shutil.which("git")


@needs("" if GIT and (MUN_OS / ".git").exists() else "the MUN OS under test is not a Git checkout")
class Reference(unittest.TestCase):
    def setUp(self):
        scratch = Path(tempfile.mkdtemp(prefix="mdk-reference-"))
        self.addCleanup(shutil.rmtree, scratch, True)
        self.file = scratch / "mun-os.reference.json"
        patch = mock.patch.object(osrepo, "REFERENCE_FILE", self.file)
        patch.start()
        self.addCleanup(patch.stop)

    def asking(self, value):
        return mock.patch.dict(os.environ, {osrepo.REFERENCE_VARIABLE: value})

    def test_a_reference_records_the_facts_the_lock_records(self):
        made = osrepo.write_reference(MUN_OS)
        self.assertEqual(json.loads(self.file.read_text(encoding="utf-8")), made)
        self.assertEqual(sorted(made["trees"]), sorted(PUBLISHED["trees"]))
        self.assertEqual(sorted(made["files_sha256"]), sorted(PUBLISHED["files_sha256"]))
        self.assertTrue(made["release"].startswith("development "))
        if osrepo.identity(MUN_OS)["pin"] == "match":  # the pinned revision: the lock's own values
            self.assertEqual(
                (made["commit"], made["trees"], made["files_sha256"]),
                (PUBLISHED["commit"], PUBLISHED["trees"], PUBLISHED["files_sha256"]),
            )

    def test_it_is_used_only_when_asked_for_by_name(self):
        osrepo.write_reference(MUN_OS)
        changed = json.loads(self.file.read_text(encoding="utf-8"))
        changed["trees"] = {tree: "0" * 40 for tree in changed["trees"]}
        self.file.write_text(json.dumps(changed), encoding="utf-8")
        with mock.patch.dict(os.environ):
            os.environ.pop(osrepo.REFERENCE_VARIABLE, None)
            self.assertEqual(osrepo.lock(), PUBLISHED)  # a reference lying about is not looked at
        with self.asking("development"):
            found = osrepo.identity(MUN_OS)
            self.assertEqual(found["pin"], "differs")
            self.assertIn("development reference", osrepo.describe(found))

    def test_strict_mode_refuses_a_checkout_that_is_not_the_reference(self):
        osrepo.write_reference(MUN_OS)
        with self.asking("development"), mock.patch.dict(os.environ, {"MDK_STRICT_PIN": "1"}):
            self.assertEqual(osrepo.require(str(MUN_OS), quiet=True), MUN_OS)  # the very revision recorded
            changed = json.loads(self.file.read_text(encoding="utf-8"))
            changed["trees"] = {tree: "0" * 40 for tree in changed["trees"]}
            self.file.write_text(json.dumps(changed), encoding="utf-8")
            with self.assertRaises(MdkError) as refused:
                osrepo.require(str(MUN_OS), quiet=True)
            self.assertEqual(refused.exception.code, "E-OS-PIN")

    def test_asking_for_one_that_is_not_there_or_not_known_is_said(self):
        with self.asking("development"), self.assertRaises(MdkError) as missing:
            osrepo.lock()
        self.assertEqual(missing.exception.code, "E-OS-REFERENCE")
        self.assertIn("mdk os reference", missing.exception.remedy)
        with self.asking("nightly"), self.assertRaises(MdkError) as unknown:
            osrepo.lock()
        self.assertEqual(unknown.exception.code, "E-OS-REFERENCE")

    def test_a_folder_that_is_not_a_checkout_cannot_be_a_reference(self):
        with self.assertRaises(MdkError) as refused:
            osrepo.write_reference(self.file.parent)
        self.assertEqual(refused.exception.code, "E-OS-REFERENCE")
        self.assertFalse(self.file.exists())


if __name__ == "__main__":
    unittest.main()
