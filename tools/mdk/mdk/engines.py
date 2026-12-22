# Copyright 2026 Iván Moreno Mendoza
# SPDX-License-Identifier: Apache-2.0

"""Whether a game's entry is an engine built from the devkit's sources as
they are now.

An engine's MUN build is made once, by hand, and kept in the devkit's
.local folder; a project's own build only copies it. After the devkit is
updated that engine is still there, and a game made with it has none of
what the engine's module gained since: a game asks for something its engine
does not have, and nothing says why.

Each recipe (engines/*/template/build.sh) writes in its build's record the
list of what the build was made from, and the SHA-256 of that list on a
line of its own, `inputs: <sha256>`. The recipe's inputs.py gives the same
list for the sources as they are now. An entry whose bytes are those of a
recorded engine is held to that. A game's own engine (build.sh --out) is
not looked at here: its project takes it with `build.sh --verify`, which
refuses one that is not of these sources."""

import hashlib
import re
import shlex
import subprocess  # nosec B404: runs the devkit's own inputs.py; the call is reviewed on its line
import sys
from pathlib import Path
from typing import Dict, List, NamedTuple, Optional, Tuple

from . import osrepo
from .errors import MdkError

NAMED = 4           # how many of the sources that changed a message names


class Built(NamedTuple):
    """A standard engine build: what it is called, its recipe's folder in
    the devkit, and the arguments build.sh takes for it, which inputs.py is
    given as `asked`."""
    name: str
    template: str
    arguments: str
    asked: Tuple[str, ...]


ENGINES = (Built("Godot 4", "engines/godot/template", "", ("--variant", "vulkan", "--name", "mun-godot4")),
           Built("Godot 4", "engines/godot/template", " gl", ("--variant", "gl", "--name", "mun-godot4-gl")),
           Built("Godot 3", "engines/godot3/template", "", ()))
# The records of the standard builds, in the devkit's folder; one of each engine's release.
RECORDS = {".local/godot/*/mun/build-mun-godot4.txt": ENGINES[0], ".local/godot/*/mun/build-mun-godot4-gl.txt": ENGINES[1],
           ".local/godot3/*/mun/build.txt": ENGINES[2]}


def engine_of(entry_sha256: str, devkit: Path = osrepo.DEVKIT_ROOT) -> Optional[Tuple[Built, str]]:
    """The standard engine whose bytes an entry has, with its record's text;
    None for any other program."""
    for pattern, built in RECORDS.items():
        for record in sorted(devkit.glob(pattern)):
            try:
                text = record.read_text(encoding="utf-8")
            except (OSError, UnicodeDecodeError):       # not a record to go by
                continue
            if re.search(rf"^  {re.escape(entry_sha256)}  mun-", text, re.MULTILINE):
                return built, text
    return None


def sources(text: str) -> Dict[str, str]:
    """The files a list of inputs names, each with its digest."""
    return {name: digest for digest, name in re.findall(r"^\s+([0-9a-f]{64,128})  (\S.*)$", text, re.MULTILINE)}


def changed(record: str, now: str) -> List[str]:
    """What is not the same in the record's list and in the one of the
    sources now: files by name, or a line that names none, as it is now."""
    listed = record.partition("\ninputs: ")[2].partition("\n")[2]
    if not listed.strip():
        return []
    before, after = sources(listed), sources(now)
    names = sorted(name for name in before.keys() | after.keys() if before.get(name) != after.get(name))
    return names or [line.strip() for line in now.splitlines() if line.strip() not in listed]


def inputs_now(built: Built, devkit: Path = osrepo.DEVKIT_ROOT) -> str:
    """The list a build of these sources would record."""
    done = subprocess.run(  # nosec B603: this Python and the devkit's own script, no shell, with the arguments above
        [sys.executable, str(devkit / built.template / "inputs.py"), *built.asked], capture_output=True, text=True, check=False)
    if done.returncode != 0:
        raise MdkError("E-ENGINE-INPUTS", f"The sources of the devkit's {built.name} engine could not be read.",
                       "The devkit's folder is not whole: take it again from its repository.", done.stderr.strip())
    return done.stdout


def check(entry_sha256: Optional[str], devkit: Path = osrepo.DEVKIT_ROOT) -> List[MdkError]:
    """The warning for an entry that is an engine built before the devkit
    changed, with the command that builds it again; nothing otherwise."""
    found = engine_of(entry_sha256, devkit) if entry_sha256 else None
    if found is None:
        return []
    built, record = found
    now = inputs_now(built, devkit)
    recorded = re.findall(r"^inputs: ([0-9a-f]{64})$", record, re.MULTILINE)
    if recorded == [hashlib.sha256(now.encode("utf-8")).hexdigest()]:
        return []
    if len(recorded) == 1:
        names = changed(record, now)
        more = f" and {len(names) - NAMED} more" if len(names) > NAMED else ""
        why = (f"Changed since it was built: {', '.join(names[:NAMED])}{more}." if names
               else "The inputs changed. The build record has no list of files to compare.")
    else:
        why = "Its record does not say what it was built from: an earlier devkit built it."
    return [MdkError(
        "W-ENGINE-STALE", f"The entry is the MUN build of {built.name}, built before this devkit's engine sources "
        "changed: the game may lack what they brought.",
        f"Build the engine again, then the game:\n    sh {shlex.quote(str(devkit / built.template / 'build.sh'))}{built.arguments}\n"
        "    mdk build", why)]
