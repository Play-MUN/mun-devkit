# Copyright 2026 Iván Moreno Mendoza
# SPDX-License-Identifier: Apache-2.0

"""A runtime profile is one record, and the record says what its owner says.

`contracts/profiles/NAME.json` is the only place mdk knows a profile from:
what a session's environment holds, whether the console mounts content,
which libraries exist. No module names a profile or branches on one, so a
new profile is a new record. And what a record repeats from MUN OS (the
launcher's table of profiles, the validator's list) is compared here with
MUN OS itself, at the revision the tests run against: the expected values
are the owner's, read from its source, never written here."""

import ast
import json
import unittest

from support import MUN_OS, ROOT

EVERY = {
    path.stem: json.loads(path.read_text(encoding="utf-8"))
    for path in sorted((ROOT / "contracts" / "profiles").glob("*.json"))
}
# What a released MUN OS implements, and what the devkit only offers to try.
RECORDS = {name: record for name, record in EVERY.items() if record["stage"] == "accepted"}
BETA = {name: record for name, record in EVERY.items() if record["stage"] == "beta"}
UNITS = {"M": "MiB", "G": "GiB"}


def launcher_profiles():
    """The launcher's PROFILES table, read from its source without running it."""
    tree = ast.parse((MUN_OS / "services" / "mun-launchd" / "launchd.py").read_text(encoding="utf-8"))
    names = {}
    for node in tree.body:
        if isinstance(node, ast.Assign) and len(node.targets) == 1 and isinstance(node.targets[0], ast.Name):
            name = node.targets[0].id
            if isinstance(node.value, ast.Constant) and isinstance(node.value.value, str):
                names[name] = node.value.value
            elif name == "PROFILES":
                table = node.value
    return {names[key.id]: ast.literal_eval(value) for key, value in zip(table.keys, table.values)}


def amount(text: str) -> str:
    """The launcher's "512M" as a record writes it: "512 MiB"."""
    return f"{text[:-1]} {UNITS[text[-1]]}"


class Records(unittest.TestCase):
    def test_every_record_has_the_same_shape(self):
        keys = sorted(RECORDS["linux-arm64-v0"])
        self.assertEqual(sorted(EVERY), sorted(list(RECORDS) + list(BETA)))
        for name, record in EVERY.items():
            with self.subTest(profile=name):
                self.assertEqual(sorted(record), keys)
                self.assertEqual(record["profile"], name)
                self.assertEqual(sorted(record["session"]), ["display_mode", "environment", "variables"])
                self.assertIsInstance(record["content"], bool)

    def test_the_profiles_are_the_ones_the_console_s_validator_and_launcher_know(self):
        from mdk import osrepo

        self.assertEqual(sorted(RECORDS), sorted(osrepo.mun_card(MUN_OS).validate.PROFILES))
        self.assertEqual(sorted(RECORDS), sorted(launcher_profiles()))

    def test_a_beta_profile_is_one_this_mun_os_does_not_know_yet(self):
        # The day MUN OS accepts one, this fails: the record then becomes an
        # accepted one, with the launcher's and the validator's values.
        from mdk import osrepo

        known = set(osrepo.mun_card(MUN_OS).validate.PROFILES) | set(launcher_profiles())
        self.assertEqual(sorted(set(BETA) & known), [])

    def test_a_session_s_environment_and_limits_are_the_launcher_s(self):
        for name, theirs in launcher_profiles().items():
            with self.subTest(profile=name):
                ours = RECORDS[name]
                self.assertEqual(ours["session"]["environment"], theirs["environment"])
                self.assertEqual(
                    ours["limits"], {"memory": amount(theirs["memory_max"]), "tasks": int(theirs["tasks_max"])}
                )

    def test_no_module_of_mdk_names_a_profile(self):
        # Outside documentation strings: a name there is an example to read.
        named = []
        for path in sorted((ROOT / "tools" / "mdk" / "mdk").glob("*.py")):
            tree = ast.parse(path.read_text(encoding="utf-8"))
            documentation = {
                id(node.body[0].value)
                for node in ast.walk(tree)
                if isinstance(node, (ast.Module, ast.FunctionDef, ast.ClassDef))
                and node.body
                and isinstance(node.body[0], ast.Expr)
                and isinstance(node.body[0].value, ast.Constant)
            }
            for node in ast.walk(tree):
                if (
                    isinstance(node, ast.Constant)
                    and isinstance(node.value, str)
                    and id(node) not in documentation
                    and any(name in node.value for name in EVERY)
                ):
                    named.append(f"{path.name}:{node.lineno}")
        self.assertEqual(named, [])


if __name__ == "__main__":
    unittest.main()
