#!/usr/bin/env python3
# Copyright 2026 Iván Moreno Mendoza
# SPDX-License-Identifier: Apache-2.0

"""Write a Godot 3 pack (.pck) from a project folder, as it is.

    pack.py PROJECT_DIR OUT.pck

Every file under PROJECT_DIR goes in at res://<its path>, links followed,
hidden files left out. Nothing is imported or converted: this is for a
project whose resources the engine reads as they are (scripts, scenes,
text), such as the devkit's sample, and for tests. A real game is exported
with the Godot editor (Project > Export > Export PCK/Zip), which imports
its textures, sounds and fonts.

The format is the engine's own (core/io/file_access_pack.cpp, format 1):
a header with the engine version the pack is for, an index of paths,
offsets and sizes, then the files. The version written is the one in
engine.pin, so the pinned engine accepts it."""

import os
import struct
import sys
from pathlib import Path
from typing import List, Tuple

MAGIC = 0x43504447          # "GDPC"
FORMAT = 1
ALIGNMENT = 16
PIN = Path(__file__).resolve().parent.parent / "engine.pin"


def engine_version() -> Tuple[int, int, int]:
    """(major, minor, patch) of the engine named in engine.pin."""
    for line in PIN.read_text(encoding="utf-8").splitlines():
        if line.startswith("godot="):
            numbers = line.split("=", 1)[1].split("-")[0].split(".")
            return int(numbers[0]), int(numbers[1]), int(numbers[2])
    raise ValueError(f"{PIN}: no godot= line")


def project_files(root: Path) -> List[Tuple[str, Path]]:
    """(res:// path, file) for every file of the project, in a fixed order."""
    found = []
    for folder, folders, names in os.walk(root, followlinks=True):
        folders[:] = sorted(name for name in folders if not name.startswith("."))
        for name in sorted(names):
            path = Path(folder) / name
            if name.startswith("."):
                continue
            if not path.exists():
                # A link whose target is not there: part of the game would be
                # left out without a word.
                raise ValueError(f"{path} is a link that leads nowhere")
            if path.is_file():
                found.append(("res://" + path.relative_to(root).as_posix(), path))
    return sorted(found)


def write_pack(root: Path, out: Path, inside: int = 0) -> int:
    """Write the pack and return how many files it holds. `inside` is where
    the pack will start in a file that carries it after other data (an
    executable with its pack at the end): the engine reads offsets from the
    start of that file."""
    files = project_files(root)
    if not any(name in ("res://project.godot", "res://project.binary") for name, _ in files):
        raise ValueError(f"{root} is not a Godot project: no project.godot")
    major, minor, patch = engine_version()
    header = struct.pack("<5I", MAGIC, FORMAT, major, minor, patch) + bytes(16 * 4) + struct.pack("<I", len(files))
    names = [name.encode("utf-8") for name, _ in files]
    # An index entry: the path's length and bytes, the offset, the size and an
    # MD5 the engine does not read (its own packer leaves it empty).
    index_size = sum(4 + len(name) + 8 + 8 + 16 for name in names)
    offset = -(-(len(header) + index_size) // ALIGNMENT) * ALIGNMENT
    index, data = b"", b""
    for name, (_, path) in zip(names, files):
        content = path.read_bytes()
        index += (struct.pack("<I", len(name)) + name + struct.pack("<QQ", inside + offset + len(data), len(content))
                  + bytes(16))
        data += content + bytes(-len(content) % ALIGNMENT)
    out.write_bytes(header + index + bytes(offset - len(header) - len(index)) + data)
    return len(files)


def main(argv: List[str]) -> int:
    if len(argv) != 3:
        print(__doc__.split("\n\n")[1].strip(), file=sys.stderr)
        return 2
    try:
        count = write_pack(Path(argv[1]), Path(argv[2]))
    except (OSError, ValueError) as exc:
        print(f"pack.py: {exc}", file=sys.stderr)
        return 1
    print(f"{argv[2]}: {count} files")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
