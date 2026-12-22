# Copyright 2026 Iván Moreno Mendoza
# SPDX-License-Identifier: Apache-2.0
"""What a MUN build of the Godot 3 engine is made from, as text: the
pinned sources, and each file of the recipe, of the engine module and of
the C client compiled into it, with its SHA-256.

build.sh writes this list in the build's record, and its own SHA-256 as the
record's `inputs:` line. `mdk check` compares that line with the list as it
is now, and says when a game's engine was built before the devkit changed.
Nothing here needs a container or the engine's source.

    inputs.py"""

import hashlib
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
DEVKIT = HERE.parents[2]
# The devkit's C client files the module compiles in (client/c; build.sh copies them).
CLIENT = ("mun.h", "mun.c", "mun_display.h", "mun_display.c")
# What of engine.pin a build is made from.
PINNED = ("frt", "godot", "godot_source", "sha512_godot_source", "frt_source", "sha512_frt_source")


def manifest() -> str:
    pin = dict(line.split("=", 1) for line in (HERE.parent / "engine.pin").read_text(encoding="utf-8").splitlines()
               if "=" in line and not line.startswith("#"))
    module = HERE / "modules" / "mun"
    files = [(name, HERE / name) for name in ("Dockerfile", "build.sh", "inputs.py")]
    files += [(f"modules/mun/{path.relative_to(module).as_posix()}", path) for path in sorted(module.rglob("*")) if path.is_file()]
    files += [(f"client/c/{name}", DEVKIT / "client" / "c" / name) for name in CLIENT]
    sys.path.insert(0, str(DEVKIT / "tools" / "mdk"))
    from mdk import container
    return "\n".join(["sources:", *(f"  {key}={pin[key]}" for key in PINNED), "recipe (sha256):",
                      *(f"  {hashlib.sha256(path.read_bytes()).hexdigest()}  {name}" for name, path in files),
                      f"environment: {container.image_tag()}"]) + "\n"


if __name__ == "__main__":
    sys.stdout.write(manifest())
