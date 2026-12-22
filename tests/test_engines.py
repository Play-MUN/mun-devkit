# Copyright 2026 Iván Moreno Mendoza
# SPDX-License-Identifier: Apache-2.0

"""An engine built before the devkit changed is said to be one (mdk's
engines.py): by its build's record and the sources as they are, with the
command that builds it again.

Each case has a devkit of its own, a copy of the folders the recipes read,
whose sources the test changes. The builds in it are files of the test's
own with a record that holds the lines the recipes write; the records of
real builds are read the same way in Built, below."""

import hashlib
import json
import shutil
import subprocess  # nosec B404: runs mdk as a developer would
import sys
import tempfile
import unittest
from pathlib import Path

from support import MUN_OS, ROOT, isolate_git, needs

from mdk import checks, engines, osrepo

SAMPLE_ENTRY = ROOT / "samples" / "hello-mun" / "build" / "hello-mun"
MUN = {"mun-godot4": ROOT / ".local" / "godot", "mun-godot3": ROOT / ".local" / "godot3"}
BUILDS = {name: sorted(folder.glob(f"*/mun/{name}")) for name, folder in MUN.items()}


class Case(unittest.TestCase):
    def setUp(self):
        isolate_git(self)
        self.devkit = Path(tempfile.mkdtemp(prefix="mdk-", dir="/tmp")).resolve()  # nosec B108: a private mkdtemp directory; /tmp keeps the socket paths of a session short
        self.addCleanup(shutil.rmtree, self.devkit, True)
        for folder in ("engines", "client", "tools", "contracts"):
            shutil.copytree(ROOT / folder, self.devkit / folder, ignore=shutil.ignore_patterns("__pycache__"))
        for name in ("mdk", "mun-os.lock.json"):
            shutil.copy(ROOT / name, self.devkit / name)
        # The copied mdk inherits the selected reference and looks for it in its own checkout.
        if osrepo.development():
            reference = self.devkit / osrepo.REFERENCE_FILE.relative_to(ROOT)
            reference.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(osrepo.REFERENCE_FILE, reference)

    def built(self, engine: bytes, name: str = "mun-godot3", inputs: bool = True) -> str:
        """A build of these sources with its record; the engine's SHA-256."""
        godot3 = name == "mun-godot3"
        made = next(one for one in engines.ENGINES if one.name == ("Godot 3" if godot3 else "Godot 4")
                    and one.arguments == (" gl" if name.endswith("-gl") else ""))
        folder = self.devkit / ".local" / ("godot3/3.6" if godot3 else "godot/4.7") / "mun"
        folder.mkdir(parents=True)
        (folder / name).write_bytes(engine)
        digest = hashlib.sha256(engine).hexdigest()
        text = f"The MUN build of the engine\nsha256:\n  {digest}  {name}\nimages:\n  one\n"
        if inputs:
            listed = engines.inputs_now(made, self.devkit)
            text += f"inputs: {hashlib.sha256(listed.encode()).hexdigest()}\n"
            text += "".join(f"  {line}" for line in listed.splitlines(True))
        (folder / ("build.txt" if godot3 else f"build-{name}.txt")).write_text(text, encoding="utf-8")
        return digest

    def change(self, path: str) -> None:
        file = self.devkit / path
        file.write_text(file.read_text(encoding="utf-8") + "\n", encoding="utf-8")

    def project(self, entry: bytes, profile: str = "linux-arm64-v0") -> Path:
        project = self.devkit / "game"
        (project / "build").mkdir(parents=True)
        (project / "build" / "game").write_bytes(entry)
        (project / "build" / "game").chmod(0o755)
        (project / "mun-project.toml").write_text(
            '[project]\nname = "game"\n[card]\nid = "game.stale"\ntitle = "Stale"\nversion = "1.0.0"\n'
            f'profile = "{profile}"\n[build]\nrun = "true"\nentry = "build/game"\n', encoding="utf-8")
        return project

    def mdk(self, *arguments: str) -> subprocess.CompletedProcess:
        return subprocess.run(  # nosec B603: this Python and a copy of this repository's mdk, no shell, with arguments the test wrote
            [sys.executable, str(self.devkit / "mdk"), *arguments, "--mun-os", str(MUN_OS)], capture_output=True, text=True,
            timeout=60)

    def said(self, digest: str) -> str:
        found = engines.check(digest, self.devkit)
        self.assertEqual([one.code for one in found], ["W-ENGINE-STALE"])
        return found[0].render()


class Stale(Case):
    def test_a_record_cut_after_the_digest_still_warns_without_a_traceback(self):
        entry = b"engine"
        digest = self.built(entry)
        self.change("client/c/mun.c")
        record = next(self.devkit.glob(".local/godot3/*/mun/build.txt"))
        text = record.read_text(encoding="utf-8")
        line = next(line for line in text.splitlines() if line.startswith("inputs: "))
        record.write_text(text.split(line)[0] + line, encoding="utf-8")
        self.assertIn("W-ENGINE-STALE", self.said(digest))

    def test_an_engine_of_these_sources_is_said_nothing_of(self):
        for name in ("mun-godot3", "mun-godot4", "mun-godot4-gl"):
            with self.subTest(engine=name):
                digest = self.built(name.encode(), name)
                self.assertEqual(engines.check(digest, self.devkit), [])
                shutil.rmtree(self.devkit / ".local")

    def test_an_engine_built_before_a_source_changed_names_it_and_how_to_build_it_again(self):
        for name, path, recipe in (
                ("mun-godot3", "client/c/mun_display.c", "engines/godot3/template/build.sh\n"),
                ("mun-godot3", "engines/godot3/template/modules/mun/stream_peer_uds.cpp", "engines/godot3/template/build.sh\n"),
                ("mun-godot4", "client/c/mun_display.c", "engines/godot/template/build.sh\n"),
                ("mun-godot4-gl", "engines/godot/template/Dockerfile", "engines/godot/template/build.sh gl\n")):
            with self.subTest(engine=name, changed=path):
                digest = self.built(name.encode(), name)
                self.change(path)
                said = self.said(digest)
                self.assertIn(f"Changed since it was built: {path.split('template/')[-1]}.", said)
                self.assertIn(f"sh {self.devkit}/{recipe}", said)
                self.assertIn("mdk build", said)
                shutil.rmtree(self.devkit / ".local")

    def test_another_release_of_the_engine_is_another_source(self):
        digest = self.built(b"engine")
        pin = self.devkit / "engines" / "godot3" / "engine.pin"
        pin.write_text(pin.read_text(encoding="utf-8").replace("\ngodot=", "\ngodot=9"), encoding="utf-8")
        self.assertIn("Changed since it was built: godot=9", self.said(digest))

    def test_a_record_that_does_not_say_what_the_engine_was_built_from(self):
        # The Godot 3 builds made before the record had it.
        self.assertIn("an earlier devkit built it", self.said(self.built(b"engine", inputs=False)))

    def test_what_a_build_does_not_read_changes_nothing(self):
        digest = self.built(b"engine")
        for path in ("engines/godot3/README.md", "engines/godot3/template/pack.py",
                     "engines/godot3/addons/mun/mun.gd", "tools/mdk/mdk/pack.py"):
            self.change(path)
        self.assertEqual(engines.check(digest, self.devkit), [])

    def test_a_program_that_is_no_engine_of_the_devkit(self):
        self.built(b"engine")
        self.change("client/c/mun.c")
        self.assertEqual(engines.check(hashlib.sha256(b"a game in C").hexdigest(), self.devkit), [])
        self.assertEqual(engines.check(None, self.devkit), [])


class Told(Case):
    """What a developer reads: the commands themselves, with that devkit."""

    def test_a_session_begins_by_saying_it_apart_from_its_record(self):
        entry = f"#!{sys.executable}\n".encode()
        project = self.project(entry)
        self.built(entry)
        self.assertNotIn("W-ENGINE-STALE", self.mdk("sim", "--project", str(project), "--json").stderr)
        self.change("client/c/mun.c")
        done = self.mdk("sim", "--project", str(project), "--json")
        self.assertIn("W-ENGINE-STALE", done.stderr)
        self.assertEqual((done.returncode, json.loads(done.stdout)["result"]), (0, "exited"), done.stderr)


@needs("" if SAMPLE_ENTRY.is_file() else "the sample is not built (run `make sample`)")
class ToldByCheck(Case):
    def test_check_warns_and_still_passes(self):
        entry = SAMPLE_ENTRY.read_bytes()
        project = self.project(entry, "linux-arm64-gl-v0")
        self.built(entry)
        self.assertNotIn("W-ENGINE-STALE", self.mdk("check", "--project", str(project)).stdout)
        self.change("client/c/mun.c")
        done = self.mdk("check", "--project", str(project), "--json")
        report = json.loads(done.stdout)
        self.assertEqual((done.returncode, report["ok"]), (0, True), done.stdout)
        self.assertIn("W-ENGINE-STALE", [warning["code"] for warning in report["warnings"]])


@needs("" if all(BUILDS.values()) else "the MUN builds of both engines are not there (run each engine's template/build.sh)")
class Built(unittest.TestCase):
    def test_the_engines_here_are_those_of_these_sources(self):
        for name, found in BUILDS.items():
            for engine in found:
                with self.subTest(engine=str(engine.relative_to(ROOT))):
                    digest = checks.sha256_file(engine)
                    self.assertIsNotNone(engines.engine_of(digest), "its record does not name it")
                    self.assertEqual([one.render() for one in engines.check(digest)], [])


if __name__ == "__main__":
    unittest.main()
