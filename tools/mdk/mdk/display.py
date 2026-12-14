# Copyright 2026 Iván Moreno Mendoza
# SPDX-License-Identifier: Apache-2.0

"""The display server of a simulated session.

A profile whose games draw through a display server gets one from the
console: a compositor of its own for each session, with the game as its only
client. The simulator does the same with Weston and no screen behind it
(its headless backend): the game connects, makes its surface and draws as
it would, and nothing is shown. It is started before the game, on a socket
in a folder of the session's own, and stopped after it.

Weston is part of the SDK environment, so such a session runs there
(`mdk sim --container`, or a Linux ARM64 host that has it). It stands for a
console's compositor in what a game can ask of it, not in speed, and not in
what the console's own will be once MUN OS has chosen it."""

import shutil
import subprocess  # nosec B404: starts the session's display server
import time
from pathlib import Path
from typing import Callable, Dict, List

from .errors import MdkError

SOCKET = "mun-display"
START_PATIENCE = 20.0  # seconds: bounds a compositor that never comes up; never decides a result
STOP_GRACE = 3.0


def command(mode: str) -> List[str]:
    """Weston with no screen, one output of `mode` ("WIDTHxHEIGHT") and the
    shell that gives its whole output to one client."""
    width, _, height = mode.partition("x")
    if not (width.isdigit() and height.isdigit()):
        raise MdkError("E-ARGUMENT", f"--display needs WIDTHxHEIGHT, not {mode!r}.")
    # The software renderer, so that there is a picture of the screen to take
    # (screenshot()); --debug is what lets a client ask for it.
    return [
        "--backend=headless",
        "--renderer=pixman",
        "--shell=kiosk",
        f"--socket={SOCKET}",
        f"--width={width}",
        f"--height={height}",
        "--no-config",
        "--idle-time=0",
        "--debug",
    ]


class Compositor:
    """A running display server and the folder its socket is in. The folder
    is the session's own: nothing else connects to this server."""

    def __init__(self, process: "subprocess.Popen[bytes]", runtime: Path):
        self.process = process
        self.runtime = runtime

    def environment(self) -> Dict[str, str]:
        """What a client needs to find this server."""
        return {"XDG_RUNTIME_DIR": str(self.runtime), "WAYLAND_DISPLAY": SOCKET}

    def alive(self) -> bool:
        return self.process.poll() is None

    def log(self) -> str:
        try:
            return (self.runtime / "weston.log").read_text(encoding="utf-8", errors="replace")
        except OSError:
            return ""

    def screenshot(self, target: Path) -> bool:
        """The screen as the display server has it now, written to `target`
        as a PNG. It is the server's own picture, not the game's account of
        what it drew. False when it could not be taken."""
        tool = shutil.which("weston-screenshooter")
        if tool is None or not self.alive():
            return False
        shots = self.runtime / "shots"
        shots.mkdir(exist_ok=True)
        done = subprocess.run(  # nosec B603: Weston's own tool by the full path which() found, no shell, no arguments
            [tool],
            cwd=str(shots),
            env={**self.environment(), "PATH": "/usr/local/bin:/usr/bin:/bin"},
            stdin=subprocess.DEVNULL,
            capture_output=True,
            timeout=START_PATIENCE,
        )
        taken = sorted(shots.glob("*.png"))
        if done.returncode != 0 or not taken:
            return False
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.move(str(taken[-1]), str(target))
        return True

    def stop(self) -> None:
        if self.alive():
            self.process.terminate()
            try:
                self.process.wait(timeout=STOP_GRACE)
            except subprocess.TimeoutExpired:
                self.process.kill()
                self.process.wait()


def start(runtime: Path, mode: str, clock: Callable[[], float] = time.monotonic) -> Compositor:
    """Start the session's display server and return once a client can
    connect to it. `runtime` is made here, for this user alone."""
    weston = shutil.which("weston")
    if weston is None:
        raise MdkError(
            "E-SIM-DISPLAY",
            "This game's profile gives it a display server, and there is none to start here.",
            "Run the session in the SDK environment, which has one: `mdk sim --container`.",
        )
    arguments = command(mode)
    runtime.mkdir(mode=0o700)
    with open(runtime / "weston.log", "wb") as log:
        process = subprocess.Popen(  # nosec B603: Weston by the full path which() found, no shell, arguments made above
            [weston, *arguments],
            stdin=subprocess.DEVNULL,
            stdout=log,
            stderr=subprocess.STDOUT,
            env={"XDG_RUNTIME_DIR": str(runtime), "HOME": str(runtime), "PATH": "/usr/local/bin:/usr/bin:/bin"},
        )
    compositor = Compositor(process, runtime)
    until = clock() + START_PATIENCE
    while not (runtime / SOCKET).is_socket():
        if not compositor.alive() or clock() >= until:
            said = compositor.log().strip().splitlines()[-6:]
            compositor.stop()
            raise MdkError(
                "E-SIM-DISPLAY",
                "The session's display server did not start.",
                "This is the simulator's own; the game was not started. Its last words follow.",
                "\n".join(said),
            )
        time.sleep(0.02)
    return compositor
