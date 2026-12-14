# Copyright 2026 Iván Moreno Mendoza
# SPDX-License-Identifier: Apache-2.0

"""What a game loaded while it ran, and whether its profile promises it.

`mdk check` reads what a program links against. An engine also opens
libraries by name once it runs: a graphics API, a sound system, a window
system. Those leave no mark in the program, so the only way to know them is
to run it and ask the loader (`mdk sim --libraries`).

Each library loaded is then placed. The profile's record names the packages
a console has for it; a console also has whatever those packages need to be
installed. A library from one of those packages is promised. One from any
other package was found only because the SDK environment has more in it
than a console does: on a console the game would not find it.

The loader's report and the package database are glibc's and Debian's, so
this works where a session runs in the SDK environment (`--container`, or a
Linux ARM64 host). Elsewhere the list is given without a judgement."""

import re
import shutil
import subprocess  # nosec B404: asks the package database of the SDK environment; each call is reviewed on its line
from pathlib import Path
from typing import Any, Dict, List, Optional, Set

LOADED = re.compile(r"calling init: (\S+)")
STEM = "loader"


def environment(directory: Path) -> Dict[str, str]:
    """What makes glibc's loader write its report under `directory`."""
    return {"LD_DEBUG": "libs", "LD_DEBUG_OUTPUT": str(Path(directory) / STEM)}


def read(directory: Path) -> List[str]:
    """Paths of the libraries the session's processes initialised, in order of first load."""
    seen: List[str] = []
    for report in sorted(Path(directory).glob(STEM + ".*")):
        for path in LOADED.findall(report.read_text(encoding="utf-8", errors="replace")):
            if path not in seen:
                seen.append(path)
    return seen


def _query(*arguments: str) -> Optional[str]:
    tool = shutil.which(arguments[0])
    if tool is None:
        return None
    done = subprocess.run(  # nosec B603: dpkg's own tools by their full path, no shell, arguments mdk wrote or read from the loader
        [tool, *arguments[1:]], capture_output=True, text=True
    )
    return done.stdout if done.returncode == 0 else ""


def promised_packages(roots: List[str]) -> Optional[Set[str]]:
    """`roots` and every package they need, as this system's package database
    has them. None where there is no such database."""
    listing = _query("dpkg-query", "-W", "-f", "${Package}\t${Depends}, ${Pre-Depends}\n")
    if listing is None:
        return None
    needs: Dict[str, List[str]] = {}
    for line in listing.splitlines():
        name, _, depends = line.partition("\t")
        # "a (>= 1) | b, c:any": the alternatives of each requirement, names only.
        needs[name] = [
            re.split(r"[ (:]", choice.strip(), 1)[0]
            for requirement in depends.split(",")
            for choice in requirement.split("|")
            if choice.strip()
        ]
    found: Set[str] = set()
    pending = list(roots)
    while pending:
        name = pending.pop()
        if name in needs and name not in found:  # an alternative that is not installed is not there
            found.add(name)
            pending += needs[name]
    return found


def package_of(path: str) -> Optional[str]:
    """The package a file belongs to, or None. Debian records a library
    under /usr even when it is opened through the /lib link."""
    for candidate in (path, "/usr" + path, str(Path(path).resolve())):
        for line in (_query("dpkg", "-S", candidate) or "").splitlines():
            # "libc6:arm64: /usr/lib/...". A line about a diversion names no owner.
            if not line.startswith("diversion ") and ": " in line:
                return line.split(":", 1)[0]
    return None


def judge(paths: List[str], profile: Dict[str, Any]) -> Dict[str, Any]:
    """The session record's account of the libraries loaded."""
    names = [Path(path).name for path in paths]
    roots = list(profile["base_packages"]) + sorted(set(profile["libraries"].values())) + list(profile["packages"])
    promised = promised_packages(roots)
    if promised is None:
        return {"loaded": names, "judged": False}
    outside = []
    for path in paths:
        package = package_of(path)
        if package not in promised:
            outside.append({"library": Path(path).name, "package": package})
    return {"loaded": names, "judged": True, "outside_profile": outside}


def describe(account: Dict[str, Any], profile: str) -> List[str]:
    lines = [f"  libraries loaded: {len(account['loaded'])}"]
    if not account["judged"]:
        return lines + [
            "    not judged here: run in the SDK environment (--container) to know which the profile promises"
        ]
    for found in account["outside_profile"]:
        origin = f"package {found['package']}" if found["package"] else "no package"
        lines.append(
            f"    W-LIB-LOADED {found['library']} ({origin}) is not among what {profile} promises: "
            "a console may not have it"
        )
    if not account["outside_profile"]:
        lines.append(f"    all of them are among what {profile} promises")
    return lines
