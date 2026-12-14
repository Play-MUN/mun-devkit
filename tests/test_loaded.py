# Copyright 2026 Iván Moreno Mendoza
# SPDX-License-Identifier: Apache-2.0

"""What a game loaded while it ran (mdk/loaded.py): reading the loader's
report, and placing each library among the packages a profile promises. The
package database is stood in for here; the whole of it, in the SDK
environment, is in the samples' tests."""

import json
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from support import ROOT

from mdk import loaded

DATABASE = (
    "libc6\tlibgcc-s1, \n"
    "libgcc-s1\tgcc-14-base (= 14.2.0-19), libc6 (>= 2.35), \n"
    "gcc-14-base\t, \n"
    "libsdl2-2.0-0\tlibc6 (>= 2.38), libdecor-0-0 | libdecor-missing, libwayland-client0:any, \n"
    "libdecor-0-0\tlibc6, \n"
    "libwayland-client0\tlibc6, libffi8, \n"
    "libffi8\tlibc6, \n"
    "libgles2\tlibglvnd0, \n"
    "libglvnd0\tlibc6, \n"
)
OWNERS = {
    "/usr/lib/aarch64-linux-gnu/libc.so.6": "libc6:arm64: /usr/lib/aarch64-linux-gnu/libc.so.6\n",
    "/usr/lib/ld-linux-aarch64.so.1": "diversion by libc6 from: /lib/ld-linux-aarch64.so.1\n"
    "libc6:arm64: /usr/lib/ld-linux-aarch64.so.1\n",
    "/usr/lib/aarch64-linux-gnu/libffi.so.8": "libffi8:arm64: /usr/lib/aarch64-linux-gnu/libffi.so.8\n",
    "/usr/lib/aarch64-linux-gnu/libGLESv2.so.2": "libgles2:arm64: /usr/lib/aarch64-linux-gnu/libGLESv2.so.2\n",
}
PROFILE = {"base_packages": ["libc6", "libgcc-s1"], "libraries": {"libSDL2-2.0.so.0": "libsdl2-2.0-0"}, "packages": []}


def database(*arguments):
    if arguments[0] == "dpkg-query":
        return DATABASE
    return OWNERS.get(arguments[2], "")


class Loaded(unittest.TestCase):
    def test_the_loader_s_report_is_read_from_every_process_once_each_in_order(self):
        with tempfile.TemporaryDirectory() as scratch:
            where = Path(scratch)
            self.assertEqual(loaded.environment(where), {"LD_DEBUG": "libs", "LD_DEBUG_OUTPUT": str(where / "loader")})
            (where / "loader.100").write_text(
                "       100:\tfind library=libc.so.6 [0]; searching\n"
                "       100:\tcalling init: /lib/aarch64-linux-gnu/libc.so.6\n"
                "       100:\tcalling init: /lib/aarch64-linux-gnu/libffi.so.8\n"
                "       100:\tcalling fini:  [0]\n"
            )
            (where / "loader.101").write_bytes(
                b"       101:\tcalling init: /lib/aarch64-linux-gnu/libc.so.6\n\xff\n"
                b"       101:\tcalling init: /lib/ld-linux-aarch64.so.1\n"
            )
            self.assertEqual(
                loaded.read(where),
                [
                    "/lib/aarch64-linux-gnu/libc.so.6",
                    "/lib/aarch64-linux-gnu/libffi.so.8",
                    "/lib/ld-linux-aarch64.so.1",
                ],
            )

    def test_a_library_is_promised_when_its_package_is_one_the_profile_s_packages_need(self):
        paths = [
            "/lib/aarch64-linux-gnu/libc.so.6",
            "/lib/ld-linux-aarch64.so.1",
            "/lib/aarch64-linux-gnu/libffi.so.8",  # needed by a package SDL needs
            "/lib/aarch64-linux-gnu/libGLESv2.so.2",  # installed, and needed by none of them
            "/work/build/libmine.so",
        ]  # no package at all
        with mock.patch.object(loaded, "_query", database):
            account = loaded.judge(paths, PROFILE)
        self.assertTrue(account["judged"])
        self.assertEqual(
            account["loaded"], ["libc.so.6", "ld-linux-aarch64.so.1", "libffi.so.8", "libGLESv2.so.2", "libmine.so"]
        )
        self.assertEqual(
            account["outside_profile"],
            [{"library": "libGLESv2.so.2", "package": "libgles2"}, {"library": "libmine.so", "package": None}],
        )
        with mock.patch.object(loaded, "_query", database):
            # SDL's own needs in DATABASE above: each first alternative that is installed, and theirs.
            self.assertEqual(
                sorted(loaded.promised_packages(["libsdl2-2.0-0"])),
                ["gcc-14-base", "libc6", "libdecor-0-0", "libffi8", "libgcc-s1", "libsdl2-2.0-0", "libwayland-client0"],
            )

    def test_every_profile_record_can_be_judged_against(self):
        for path in sorted((ROOT / "contracts" / "profiles").glob("*.json")):
            with self.subTest(profile=path.stem), mock.patch.object(loaded, "_query", database):
                account = loaded.judge([], json.loads(path.read_text(encoding="utf-8")))
                self.assertEqual(account, {"loaded": [], "judged": True, "outside_profile": []})

    def test_without_a_package_database_the_list_is_given_and_not_judged(self):
        with mock.patch.object(loaded, "_query", lambda *arguments: None):
            account = loaded.judge(["/usr/lib/libSystem.dylib"], PROFILE)
        self.assertEqual(account, {"loaded": ["libSystem.dylib"], "judged": False})
        self.assertIn("not judged here", "\n".join(loaded.describe(account, "p")))


if __name__ == "__main__":
    unittest.main()
