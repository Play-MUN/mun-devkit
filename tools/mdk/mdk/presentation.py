# Copyright 2026 Iván Moreno Mendoza
# SPDX-License-Identifier: Apache-2.0

"""A game's first picture, as a console with a compositor tells it.

On such a console a module of MUN OS's in the session's compositor writes
two reports, each once: `ready`, when a game may be started, and
`first_image`, when a picture of the game was presented on the display. The
launcher bounds the wait for the second and goes by when the picture was
presented, not by when the news of it came (MUN OS's docs/runtime.md, *First
picture*).

The simulator has the module of the MUN OS checkout in use built and loaded
in its own display server, so that what counts as a picture is what counts
on a console: the same code says it. Nothing of that module is kept in the
devkit. A MUN OS without it, as the revision the devkit is pinned to, tells
no first picture, and neither does the simulator.

What is here of the launcher's is the reading of a report and the rule of
the wait, held to the console's own by tests/test_presentation.py. A picture
presented by a display server with no screen says that the game hands over
pictures and when it began to; it says nothing of a console's speed."""

import json
import os
import shutil
import stat
import subprocess  # nosec B404: builds the console's module from the MUN OS checkout in use
import tempfile
from dataclasses import dataclass
from pathlib import Path
from typing import Callable, List, NamedTuple, Optional

from .errors import MdkError
from .osrepo import COMPOSITOR_SOURCES, DEVKIT_ROOT

# The module's sources in a MUN OS checkout.
SOURCES = COMPOSITOR_SOURCES
READY, FIRST_IMAGE = "ready", "first_image"

# How long a game may run without showing a picture before the console ends its session, and how long
# past that a report of a picture presented in time may still arrive. Seconds, both the launcher's.
FIRST_IMAGE_TIMEOUT = 120.0
REPORT_GRACE = 1.0

# A report, as the module writes it: format 1, times in nanoseconds of the monotonic clock, whole
# numbers of 64 bits with a sign.
REPORT_FORMAT, REPORT_CLOCK, REPORT_MAX, REPORT_LARGEST = 1, "monotonic", 4096, 2**63 - 1

# What the module is built against. `weston.h` is not in Debian's packages; the devkit has the part of it
# that a module needs (tools/env/include).
HEADERS = DEVKIT_ROOT / "tools" / "env" / "include"
LIBRARIES = ("libweston-14", "wayland-server", "pixman-1")
BUILD_PATIENCE = 60.0  # seconds: bounds a compiler that never ends


@dataclass(frozen=True)
class Report:
    """A picture the display server presented. `at` is when, in seconds of
    the monotonic clock, within `error`; None when the server could not
    relate its clock to that one: it was presented, and when is unknown."""

    at: Optional[float]
    error: float
    width: int
    height: int


def parse_report(text: str, session: str) -> Optional[Report]:
    """The report of `session` in `text`, or None when it is not one. Every
    field has to be there with its type: a time that is not known is said
    (`null`, with its error), never left out."""
    try:
        found = json.loads(text)
    except (ValueError, RecursionError):
        return None
    if not isinstance(found, dict):
        return None

    def whole(key: str, least: int) -> Optional[int]:
        value = found.get(key)
        if not isinstance(value, int) or isinstance(value, bool):
            return None
        return value if least <= value <= REPORT_LARGEST else None

    if (whole("format", 1), found.get("session"), found.get("clock")) != (REPORT_FORMAT, session, REPORT_CLOCK):
        return None
    width, height = whole("width", 1), whole("height", 1)
    if whole("published_ns", 1) is None or width is None or height is None:
        return None
    if [found.get(key, "left out") for key in ("presented_ns", "error_ns")] == [None, None]:
        return Report(None, 0.0, width, height)
    at, error = whole("presented_ns", 1), whole("error_ns", 0)
    if at is None or error is None:
        return None
    return Report(at / 1e9, error / 1e9, width, height)


def read_report(folder: Path, name: str, session: str) -> Optional[Report]:
    """The report `name` in the display server's folder, or None while there
    is none to go by."""
    try:
        descriptor = os.open(folder / name, os.O_RDONLY | os.O_NONBLOCK | os.O_NOFOLLOW | os.O_CLOEXEC)
    except OSError:
        return None
    try:
        if not stat.S_ISREG(os.fstat(descriptor).st_mode):
            return None
        return parse_report(os.read(descriptor, REPORT_MAX).decode("utf-8", "replace"), session)
    except OSError:
        return None
    finally:
        os.close(descriptor)


class FirstImage:
    """The wait for a game's first picture. `since` is when the game started
    and `read` gives the report once there is one. At each look `state` is
    "waiting", "shown" or "absent" (its time is over); once it is one of the
    last two it stays."""

    def __init__(self, since: float, read: Callable[[], Optional[Report]]):
        self.since, self.read = since, read
        self.state = "waiting"
        self.report: Optional[Report] = None

    def check(self, now: float) -> str:
        """`now` is read before this look, so that what was reported by then
        is seen by it."""
        if self.state != "waiting":
            return self.state
        self.report = self.read()
        deadline = self.since + FIRST_IMAGE_TIMEOUT
        if self.report is None:
            self.state = "absent" if now > deadline + REPORT_GRACE else "waiting"
        elif self.report.at is not None and self.report.at - self.report.error > deadline:
            self.state = "absent"  # presented, and late: exactly at the deadline would be in time
        else:
            self.state = "shown"
        return self.state

    def shown_by(self, instant: float) -> bool:
        """Whether the picture was on the display at `instant`, when the game
        was asked to stop: the same instant counts, and so does a picture
        whose time is not known."""
        self.check(instant)
        if self.report is not None and self.report.at is not None:
            return self.report.at <= instant
        return self.state == "shown"


class Module(NamedTuple):
    """The console's module, built; or, with no `path`, why this session has none."""

    path: Optional[Path]
    why: str


def build(mun_os: Optional[Path], folder: Path) -> Module:
    """Build the module of the MUN OS at `mun_os` into `folder`, the
    session's own. There is none to build in a MUN OS without it, or where
    the compiler or Weston's headers are missing (they are part of the SDK
    environment): the session then runs without, and says why. Sources that
    are there and do not build are an error, never a session that tells
    less without a word."""
    sources = sorted((mun_os / SOURCES).glob("*.c")) if mun_os is not None else []
    if not sources:
        return Module(None, "the MUN OS in use has no compositor of its own, and so nothing that tells it")
    compiler, packages = shutil.which("gcc"), shutil.which("pkg-config")
    if compiler is None or packages is None:
        return Module(None, "MUN OS's module that tells it cannot be built here: the SDK environment can (--container)")
    found = _run([packages, "--cflags", "--libs", *LIBRARIES], folder)
    if found.returncode != 0:
        return Module(
            None,
            "MUN OS's module that tells it cannot be built here: there are no headers of Weston 14, "
            "which the SDK environment has (--container)",
        )
    target = Path(tempfile.mkdtemp(prefix="module-", dir=str(folder))) / "mun-session.so"
    done = _run(
        [
            compiler,
            "-std=c17",
            "-O2",
            "-shared",
            "-fPIC",
            "-fvisibility=hidden",
            f"-I{HEADERS}",
            "-o",
            str(target),
            *map(str, sources),
            *found.stdout.split(),
        ],
        folder,
    )
    if done.returncode != 0:
        raise MdkError(
            "E-SIM-DISPLAY",
            f"The module with which the MUN OS in use tells a game's first picture ({SOURCES}) could not be built.",
            "The game was not started. Run `mdk doctor` to see which MUN OS and which environment are in "
            "use; the compiler's words follow.",
            "\n".join(done.stderr.strip().splitlines()[-12:]),
        )
    return Module(target, "")


def _run(command: List[str], folder: Path) -> "subprocess.CompletedProcess[str]":
    """What `command` did. One that does not end in its time failed, and says so in its errors."""
    try:
        return subprocess.run(  # nosec B603: gcc and pkg-config by the full path which() found, no shell; the sources are the checkout's own
            command,
            cwd=str(folder),
            stdin=subprocess.DEVNULL,
            capture_output=True,
            text=True,
            check=False,
            timeout=BUILD_PATIENCE,
        )
    except subprocess.TimeoutExpired:
        return subprocess.CompletedProcess(
            command, 1, "", f"{Path(command[0]).name} did not end in {BUILD_PATIENCE:g} s"
        )
