# Copyright 2026 Iván Moreno Mendoza
# SPDX-License-Identifier: Apache-2.0

"""A session simulator: run a game on a development computer with the
contracts a MUN console gives it, and nothing more.

What it reproduces, following MUN OS's documents (docs/runtime.md,
docs/saves.md) and the behaviour of its launcher and card service:

- the session's layout: a copy of the entry run with no arguments, `work/`
  as working directory and HOME, the facts in the environment;
- single-object saves: the restore rules, the request checks in their order,
  the stable codes with the console's sentences, one request per connection,
  one save at a time, the bounds on a line and on a payload and how they are
  measured, the envelope on the "card", the previous copy;
- the end of a session: SIGTERM, a grace period, SIGKILL; the result as the
  console words it (exited, failed, crashed).

It follows the MUN OS release named in mun-os.lock.json. An earlier console
may differ in a detail (the previews before v0.1.0-dev.5 measured a payload
with every character outside ASCII escaped, and read a shorter line).

What it does not reproduce, and therefore says nothing about: the sandbox
(user, device rules, read-only system, `noexec` content, memory and task
limits), a screen, sound and input devices, a GPU, the real card and its
failures, the shell. A game that passes here follows the contracts; whether
it runs on a console is established on a console.

Faults are injected by name (`fail`): the simulated console then answers a
save with that code, as the console would word it, or, for `closed`, closes
the connection without an answer. `no_space` here is an injected answer, not
a full file system."""

import errno
import functools
import os
import shutil
import signal
import subprocess  # nosec B404: starts the game a session is simulated for
import sys
import tempfile
import time
import uuid
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Callable, Dict, List, NamedTuple, Optional, Tuple, cast

from . import dirsaves
from . import display as display_server
from . import ended
from . import frontpanel
from . import interrupt
from . import loaded
from . import osrepo
from . import presentation
from .errors import MdkError
from .project import profile_record
from .report import describe, result_of, saving_notes, status
from .savegate import (ANSWERED_FAULTS, FAULTS, LAUNCHER_FAULTS, SAVE_LINE_MAX, SAVE_REQUEST_TIMEOUT, SILENCE, SaveGate,
                       parse_fail)
from .simcard import SAVE_MAX_BYTES, SimCard

# What a caller finds here: the session, and the parts of it that have modules of their own: the card
# (simcard.py), its save service (savegate.py) and what is told of the record (report.py).
__all__ = [
    "ANSWERED_FAULTS", "FAULTS", "LAUNCHER_FAULTS", "SAVE_LINE_MAX", "SAVE_MAX_BYTES", "SAVE_REQUEST_TIMEOUT", "SILENCE",
    "Display", "Language", "Launch", "SaveFaults", "SaveGate", "SimCard", "StopPolicy", "console_language", "describe", "parse_fail",
    "refuse_session_variables", "run_session", "saving_notes", "simulate", "status",
]

STOP_GRACE = ended.STOP_GRACE            # seconds between SIGTERM and SIGKILL (docs/runtime.md)
# How often a console's launcher looks at the display server of a running game, in seconds (its session_display.py).
# A game that loses its display has up to that long to end in its own way before it is asked to: here it is always
# given all of it, so that a run shows what the game does by itself.
DISPLAY_LOOK = 2.0
# When --lose-display takes the display server away: once the game says it is ready, or as soon as it has started.
LOSE_WHEN = ("ready", "start")


# What a session can be stopped at (`mdk sim --stop-when`): a state of its
# saves, read from the service, or the game's own word that it is ready: it
# creates the file whose path the simulator gives it in READY_VARIABLE. The
# path is the session's own and outside the game's working directory, so no
# file of the game's can be taken for it, and only a regular file counts. A
# console sets no such variable: this is the simulator's, so that a game
# that does not save can be stopped at a known moment and not after a guess
# of how long it takes to start.
READY_VARIABLE = "MUN_SIM_READY_FILE"
# What a console sets for a session (MUN OS's docs/runtime.md, *The game's environment*), and the
# simulator's own variable above. A run may add variables of the game's (--env), never one of these:
# a game that passes with a card ID, a home or a socket the run invented has shown nothing about a
# console, which gives it no say in them. Those a session of this kind leaves absent are kept absent.
# The console's language is told as MUN_LANGUAGE, and as the LANG and LANGUAGE an engine reads, by a
# MUN OS whose launcher has languages (osrepo.game_languages), and only with --language here: a run
# that set any of the three would pass its own language off as the console's.
SESSION_VARIABLES = ("MUN_CARD_ID", "MUN_CONTENT_VERSION", "MUN_SESSION", "MUN_RUNTIME_PROFILE", "MUN_CONTENT_DIR",
                     "MUN_SAVE_FILE", "MUN_SAVE_SOCKET", "MUN_DISPLAY_MODE", "MUN_MENU_ENTRY", "MUN_DISPLAY_SOCKET",
                     "MUN_LANGUAGE", "LANG", "LANGUAGE", "HOME", READY_VARIABLE)
# The option that chooses what the console would set, where the simulator has one.
SESSION_OPTIONS = {"MUN_DISPLAY_MODE": "--display WIDTHxHEIGHT", "MUN_MENU_ENTRY": "--menu-entry ID",
                   "MUN_LANGUAGE": "--language CODE", "LANG": "--language CODE", "LANGUAGE": "--language CODE"}
# Where the console gives the session a display server, it also sets where the game finds it, the folder of
# its own and the cache it keeps its compiled shaders in, and the graphics driver is the console's. All of
# that is told by variables of these families, which Wayland, the Vulkan loader, Mesa and the dynamic loader
# read: a run that set one could give the game another display, another driver or another cache and still
# read as a console's session. --lab-env sets them for a trial, and the record then says so.
DISPLAY_SESSION_FAMILIES = ("WAYLAND_", "XDG_", "VK_", "MESA_", "GALLIUM_", "LIBGL_", "LP_", "LVP_", "TU_", "FD_", "IR3_",
                            "LD_")


class Language(NamedTuple):
    """The console's language, as a MUN OS tells it to a game."""
    code: str       # MUN_LANGUAGE and LANGUAGE
    locale: str     # LANG


def console_language(mun_os: Path, asked: Optional[str]) -> Optional[Language]:
    """The language `--language` asks the session to tell the game, as the
    MUN OS at `mun_os` tells it; None when none is asked. Refused before any
    session when that MUN OS tells games no language, or not that one: a
    run never tells a game what its console would not."""
    if asked is None:
        return None
    languages = osrepo.game_languages(mun_os)
    if languages is None:
        raise MdkError("E-SIM-LANGUAGE", f"--language {asked}: the MUN OS in use ({mun_os}) tells games no language.",
                       "Without --language the session tells none, as that MUN OS does: a game then shows its own "
                       "default. A MUN OS that tells games the console's language takes it. No session was run and "
                       "the save is as it was.")
    if asked not in languages:
        raise MdkError("E-SIM-LANGUAGE", f"--language {asked}: the MUN OS in use does not have that language.",
                       "It has: " + ", ".join(sorted(languages)) + ". No session was run and the save is as it was.")
    return Language(asked, languages[asked])


def refuse_display_variables(extra_env: Dict[str, str]) -> None:
    """Refuse, for a session with a display server, a variable of the game's
    own that would change its display, its graphics driver or its cache."""
    asked = [name for name in extra_env if name.startswith(DISPLAY_SESSION_FAMILIES)]
    if asked:
        raise MdkError("E-SIM-ENV", f"--env {', '.join(name + '=...' for name in asked)}: on a console the session's "
                       "display, its graphics driver and its cache are the console's, and a game that ran with others "
                       "has shown nothing about one.",
                       "For a trial that is not taken for a console's session, use --lab-env NAME=VALUE: the record "
                       "says what it changed. No session was run and the save is as it was.")


def refuse_session_variables(extra_env: Dict[str, str]) -> None:
    """Refuse a run that asks for a variable of the session's own."""
    asked = [name for name in extra_env if name in SESSION_VARIABLES]
    if not asked:
        return
    instead = [f"{SESSION_OPTIONS[name]} for {name}" for name in asked if name in SESSION_OPTIONS]
    raise MdkError("E-SIM-ENV", f"--env {', '.join(name + '=...' for name in asked)}: the session sets "
                   f"{'that variable' if len(asked) == 1 else 'those variables'}, as a console does, and a run "
                   "cannot change or add one.",
                   ("Use " + ", ".join(instead) + ". " if instead else "") + "--env is for the game's own "
                   "variables. No session was run and the save is as it was.")
# A game that saves by directory has no save service (gate None): neither state about its saves is asked of it.
STOP_STATES: Dict[Optional[str], Callable[[Optional[SaveGate], Path], bool]] = {
    None: lambda gate, ready: False,
    "saving": lambda gate, ready: gate is not None and gate.saving,
    "saved": lambda gate, ready: gate is not None and gate.has_written,
    "ready": lambda gate, ready: ready.is_file() and not ready.is_symlink(),
}
# A game's first picture, which MUN OS's launcher notes where it can tell it (`first_image`,
# docs/runtime.md), is noted here only where the console's own module tells it (presentation.py): the
# game's word that it is ready, or a picture taken of a display server's output, is not one. Why it is
# not, by how the profile's games draw; with a display server, presentation.build() says it.
FIRST_IMAGE_UNSEEN = {
    "kms": "MUN OS tells it from the buffer the display card shows, and the simulator has no display card",
    "framebuffer": "nothing tells it for this profile, on a console either",
}


@dataclass(frozen=True)
class Display:
    """What a run asks of the game's display."""
    mode: Optional[str] = "1920x1080"   # MUN_DISPLAY_MODE, and the size of the display server's one output
    screenshot: Optional[Path] = None   # where to write the display server's picture once the game says it is ready
    lose: Optional[str] = None          # stop the display server at that moment (LOSE_WHEN): what does the game do?


@dataclass(frozen=True)
class Launch:
    entry: Path
    profile: str
    content: Optional[Path] = None
    display: Display = Display()
    extra_env: Optional[Dict[str, str]] = None
    lab_env: Optional[Dict[str, str]] = None    # set over everything else, for a trial the record tells apart
    console_env: bool = False
    root: Optional[Path] = None
    libraries: bool = False        # ask the loader what the game loads (loaded.py)
    game_output: Optional[Any] = None   # where the game's standard output goes; None: this process's own
    menu_entry: Optional[str] = None    # the option of the game's menu chosen (menu.chosen); None: Play
    panel: Optional[str] = None         # the front display's API the game declares (frontdisplay.declared), or None
    panel_state: Optional[str] = None   # what the panel does this session (frontpanel.STATES) or "absent"; None: present
    panel_pictures: Optional[Path] = None   # the folder to write the game's pictures in (--front-display)
    panel_within: Optional[Path] = None     # the project that folder must be inside
    mun_os: Optional[Path] = None       # the MUN OS whose list says what the profile promises (project.profile_record)
                                        # and whose module tells the game's first picture (presentation.build)
    cache: Optional[Path] = None        # the game's cache, kept between its sessions; None: none this time
    language: Optional[Language] = None     # the console's language to tell (console_language); None: none told


@dataclass(frozen=True)
class StopPolicy:
    """Relative times in seconds. A requested stop takes precedence over a simultaneous timeout."""
    after: Optional[float] = None
    timeout: Optional[float] = None
    when: Optional[str] = None


@dataclass(frozen=True)
class SaveFaults:
    fail: Optional[Dict[str, int]] = None
    delay: float = 0.0
    hold: bool = False


def run_session(entry: Path, card: SimCard, profile: str, content: Optional[Path] = None,
                display: Optional[str] = "1920x1080", extra_env: Optional[Dict[str, str]] = None,
                console_env: bool = False, stop_after: Optional[float] = None, timeout: Optional[float] = None,
                fail: Optional[Dict[str, int]] = None, save_delay: float = 0.0,
                root: Optional[Path] = None, log: Callable[[str], None] = print,
                stop_when: Optional[str] = None, hold_saves: bool = False) -> Dict[str, Any]:
    """Run one session of `entry` against `card` and return its record.

    The game is ended as the console ends it (SIGTERM, then SIGKILL after
    the grace period) `stop_after` seconds from its start, or when what
    `stop_when` names has happened: "saving" (a save is in the card,
    unanswered), "saved" (the card holds a save of this session) or "ready"
    (the game has created the file named in its READY_VARIABLE).
    `hold_saves` makes the card keep each save unanswered while the session
    lasts. `timeout` is the simulator's own bound for a run nobody stops,
    after which the game is ended the same way and the record says so."""
    launch = Launch(entry, profile, content=content, display=Display(display), extra_env=extra_env,
                    console_env=console_env, root=root)
    return simulate(card, launch, StopPolicy(after=stop_after, timeout=timeout, when=stop_when),
                    SaveFaults(fail=fail, delay=save_delay, hold=hold_saves), log)


def simulate(card: SimCard, launch: Launch, policy: StopPolicy = StopPolicy(),
             faults: SaveFaults = SaveFaults(), log: Callable[[str], None] = print,
             fresh: bool = False) -> Dict[str, Any]:
    """Run one session, draining pending writes before returning the record.

    `fresh` starts it from a card with no save. What the card held is given
    up only once the game has been started: a session that is refused, or
    whose game or display server cannot start, leaves the card as it was.

    A card that declares directory saves gets the session dirsaves.py
    describes: no save file and no save service, its units given back before
    the game starts and one capture once every process of the game is gone."""
    plan = _judge(card, launch, policy, faults)
    session = _Session(card, launch, plan, log)
    # From here a person's stop (Ctrl-C, SIGTERM or a closed terminal) is noted rather than obeyed at
    # once: the game is stopped as a console stops it, the session is accounted for as any other, and
    # the record says so (interrupt.py). Before the game starts, nothing is run.
    with interrupt.Taken(session.asked.append):
        try:
            environment = session.prepare(fresh, faults)
            stop = session.run(environment, policy)
            session.account(stop)
        finally:
            # Whatever ended this function (an error, an interruption), no game is
            # left running, no display server, no socket and no folder.
            session.close()
    return session.record


def _edition_of(card: SimCard) -> Dict[str, Any]:
    """What the record says of the build's edition, and of the saves this
    game has here under others."""
    told = card.edition
    return {"digest": told.digest, **({"why": told.why} if told.digest is None else {}),
            "save_kept_by": card.kept_by, "other_saves": card.others()}


@dataclass(frozen=True)
class _Plan:
    """What a session may be, found by _judge before anything is touched."""
    by_directory: bool              # the card declares directory saves (dirsaves.py)
    tracked: bool                   # every process of the game is followed to its end (ended.py)
    no_panel: str                   # why a game that declares the front display gets none, or ""
    record_of: Dict[str, Any]       # the runtime profile's record (project.profile_record)


def _judge(card: SimCard, launch: Launch, policy: StopPolicy, faults: SaveFaults) -> _Plan:
    """Refuse a session that cannot be run as asked, before anything is
    touched: the save, the card and this computer stay as they were."""
    profile, stop_when = launch.profile, policy.when
    if stop_when not in STOP_STATES:
        raise MdkError("E-ARGUMENT", f"Unknown state to stop at: {stop_when!r}.",
                       "Known: " + ", ".join(state for state in STOP_STATES if state) + ".")
    by_directory = bool(card.info.get("saves_directory"))
    tracked = _ends_tracked(by_directory, policy, faults, launch)
    refuse_session_variables({**(launch.extra_env or {}), **(launch.lab_env or {})})
    no_panel = _front_display_asked(launch)
    record_of = profile_record(profile, launch.mun_os)
    session_of = record_of["session"]
    entry = Path(launch.entry)
    if not entry.is_file():
        raise MdkError("E-ENTRY", f"The entry {entry} does not exist.", "Build the project first (`mdk build`).")
    if session_of["display"] == "wayland":
        refuse_display_variables(launch.extra_env or {})
    if launch.display.lose not in (None, *LOSE_WHEN):
        raise MdkError("E-ARGUMENT", f"Unknown moment to lose the display at: {launch.display.lose!r}.",
                       "Known: " + ", ".join(LOSE_WHEN) + ".")
    if launch.display.lose and session_of["display"] != "wayland":
        raise MdkError("E-SIM-DISPLAY", f"The profile {profile} has no display server to lose.",
                       "--lose-display is for a profile whose games draw through one.")
    if launch.display.screenshot is not None:
        if session_of["display"] != "wayland":
            raise MdkError("E-SIM-SCREENSHOT", f"The profile {profile} has no display server to take a picture from.",
                           "--screenshot is for a profile whose games draw through one.")
        display_server.screenshot_target(Path(launch.display.screenshot))
    if card.edition.failed and not card.official:
        # Last, so that a project that is not built, or an option that cannot be met, is told as that.
        raise card.edition.refusal()
    return _Plan(by_directory, tracked, no_panel, record_of)


class _Session:
    """One session, from the folder it is given to its record. Each step
    keeps what it makes on the object (the game's copy, the save set aside,
    the save service, the panel, the display server, the game's processes),
    so that close() takes all of it away whatever ended the session: an
    error, an interruption or its end. Used once, from one thread."""

    def __init__(self, card: SimCard, launch: Launch, plan: _Plan, log: Callable[[str], None]):
        self.card, self.launch, self.plan, self.log = card, launch, plan, log
        self.session_of = plan.record_of["session"]
        # A short path: a UNIX socket's name is limited to about 100 bytes.
        self.holder = tempfile.mkdtemp(prefix="mun-", dir=str(launch.root) if launch.root else None)
        self.name = "s" + uuid.uuid4().hex[:10]
        self.dest = Path(self.holder) / self.name
        self.work = self.dest / "work"
        self.dest.mkdir()
        self.work.mkdir(mode=0o700)                 # as a console's: the game's alone
        self.ready = self.dest / "ready"
        self.record: Dict[str, Any] = {"session": self.name, "profile": launch.profile, "card": card.info["id"],
                                       "edition": _edition_of(card), "menu_entry": launch.menu_entry,
                                       "language": launch.language.code if launch.language else None}
        if launch.lab_env:
            self.record["laboratory"] = {"environment": dict(launch.lab_env)}
        # The steps the simulator takes, in seconds from here, named as the console's launch record names
        # the same steps (docs/runtime.md). The game's word that it is ready is kept apart.
        self.begun = time.monotonic()
        self.started = self.begun                   # the game's start, once run() has started it
        self.stages: Dict[str, float] = {}
        self.record.update(stages=self.stages, ready=None,
                           first_image={"seen": False, "watched": False,
                                        "why": FIRST_IMAGE_UNSEEN.get(self.session_of["display"], "")})
        self.gate: Optional[SaveGate] = None
        self.panel: Optional[frontpanel.Panel] = None
        self.compositor: Optional["display_server.Compositor"] = None
        self.told = False                                       # the console's module is in it: a first picture is told
        self.picture: Optional[presentation.FirstImage] = None  # and is waited for, once the game has started
        self.lost_at: Optional[float] = None                    # when the display server was found gone, the game running
        self.process: Optional["subprocess.Popen[bytes]"] = None
        self.earlier: Optional[Path] = None                     # what the card held, while it can still be given back
        self.kept: Optional[dirsaves.DirectorySaves] = None     # the directory saves of a card that declares them
        self.processes: Optional[ended.Session] = None          # and the processes of its game
        self.taken: Dict[str, Any] = {}                         # what was done of the display server, as asked
        self.asked: List[int] = []                              # the signals of a person's stop, as they came
        self.asked_at = self.begun                              # when the game was asked to stop, if it was
        self.reached_state = False                              # what --stop-when names happened

    def said(self, line: str) -> None:
        self.log(f"session {self.name}: {line}")

    def reached(self, stage: str) -> None:
        self.stages[stage] = round(time.monotonic() - self.begun, 3)

    def prepare(self, fresh: bool, faults: SaveFaults) -> Dict[str, str]:
        """Stage the game and what a console gives its session, and return the
        game's environment. A fresh session's save is set aside here and given
        up only once the game has started (run())."""
        game = self.dest / "game"
        shutil.copyfile(Path(self.launch.entry), game)
        os.chmod(game, 0o500)                       # the console's copy is read-only; here, the user's alone
        self.reached("staged")
        if fresh:
            try:
                self.earlier = self.card.set_aside(self.name)
            except OSError as exc:
                raise MdkError("E-SIM-FRESH", f"The save in {self.card.directory} could not be set aside to start from "
                               f"none: {exc.strerror or exc}.", "It was left as it was. Check that the folder that "
                               "holds it can be written to, or run without --fresh to go on from that save.")
        environment = self._environment(self._facts())
        self._services(environment, faults)
        return environment

    def _facts(self) -> Dict[str, str]:
        """What the console tells the game (MUN_*, without the prefix), with
        the save it gives it: a save file and the save service, or the game's
        directory saves."""
        card, launch, work = self.card, self.launch, self.work
        facts = {"CARD_ID": card.info["id"], "CONTENT_VERSION": card.info["version"], "SESSION": self.name,
                 "RUNTIME_PROFILE": launch.profile}
        if self.plan.by_directory:
            # Said before the game runs, and kept in the record: what this session does not show.
            self.said(dirsaves.LIMITS)
            self.kept = dirsaves.DirectorySaves(card, self.said)
            self.record["directory_saves"] = {"mode": dirsaves.MODE, "limits": dirsaves.LIMITS,
                                              "directory": card.info["saves_directory"],
                                              "restore": self.kept.prepare(work)}
        else:
            self.record["restore"] = card.restore(work / "save.json")
            facts.update(SAVE_FILE=str(work / "save.json"), SAVE_SOCKET=str(self.dest / "save.sock"))
        if launch.content is not None:
            facts["CONTENT_DIR"] = str(Path(launch.content).resolve())
        if launch.display.mode and self.session_of["display_mode"]:
            facts["DISPLAY_MODE"] = launch.display.mode
        if launch.menu_entry is not None:           # Play sets no such variable, not even an empty one
            facts["MENU_ENTRY"] = launch.menu_entry
        if launch.language is not None:             # none told sets none, as a MUN OS that tells no language
            facts["LANGUAGE"] = launch.language.code
        return facts

    def _environment(self, facts: Dict[str, str]) -> Dict[str, str]:
        """The game's whole environment from the console's facts, and the
        display server a profile whose games draw through one gives them."""
        launch, work = self.launch, self.work
        environment = {"MUN_" + name: value for name, value in facts.items()}
        environment["HOME"] = str(work)
        if launch.language is not None:
            # As MUN OS's launcher tells it, also in the variables an engine reads (Godot's OS.get_locale()).
            environment.update(LANG=launch.language.locale, LANGUAGE=launch.language.code)
        environment[READY_VARIABLE] = str(self.ready)
        environment["PATH"] = "/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin"
        if launch.console_env:
            environment.update(self.session_of["environment"])
        for name, value in _silent_sound(self.dest, self.record).items():
            environment.setdefault(name, value)             # what the console's session says stays
        environment.update(launch.extra_env or {})          # the game's own, and what it reads of SDL's or OpenAL's
        if launch.libraries:
            environment.update(loaded.environment(self.dest))
        if self.session_of["display"] == "wayland":
            environment.update(self._display_session())
        environment.update(launch.lab_env or {})
        return environment

    def _display_session(self) -> Dict[str, str]:
        """The display server of a session whose games draw through one, as a
        console gives them one, and what the game is told with it: the
        server's socket by its absolute path, for XDG_RUNTIME_DIR a folder of
        the game's own (its HOME) and never the server's, and its cache."""
        module = presentation.build(self.launch.mun_os, self.dest)
        self.told = module.path is not None
        self.record["first_image"]["why"] = module.why
        self.compositor = display_server.start(self.dest / "runtime", self.launch.display.mode or "1920x1080",
                                               module=module.path, session=self.name)
        environment = self.compositor.environment()
        environment["XDG_RUNTIME_DIR"] = str(self.work)
        cache, why = self._cache()
        self.record["cache"] = {"given": cache is not None, **({"why": why} if cache is None else {})}
        if cache is not None:
            environment["XDG_CACHE_HOME"] = str(cache)
        else:
            # As a console that has none to give: Mesa would fall back to HOME, which is the game's memory.
            environment["MESA_SHADER_CACHE_DISABLE"] = "true"
        return environment

    def _cache(self) -> Tuple[Optional[Path], str]:
        """The game's cache, for a profile whose games draw through a display
        server: the folder the run names, kept between the game's sessions as
        a console keeps one (the engine's shaders, the graphics driver's); or
        None, and why the session has none. Never inside the card's folder: a
        cache is regenerable and no save, and --fresh gives up the saves, not
        it. Made before the game starts, as a console gives it.

        A named cache that cannot be used (a file where it or a folder above
        it should be, or a folder this user cannot write to) costs the game
        nothing but the time to compile again: the session says so and goes
        on without one, as a console does, and whatever is at that path is
        left as it was."""
        named = self.launch.cache
        if named is None:
            return None, ("the edition it is kept by could not be read" if self.card.edition.failed else
                          "the run gives it none")
        try:
            named.mkdir(mode=0o700, parents=True, exist_ok=True)
            if os.access(named, os.W_OK | os.X_OK):
                return named, ""
            why = "this user cannot write to it"
        except OSError as exc:
            why = exc.strerror or str(exc)
        self.said(f"the cache {named} cannot be used ({why}); this session has none, as on a console that cannot "
                  "give one, and what is at that path was left as it was")
        return None, f"{named} cannot be used: {why}"

    def _services(self, environment: Dict[str, str], faults: SaveFaults) -> None:
        """The save service, the front display and the following of the game's
        processes, each added to `environment` as it needs."""
        if self.kept is None:
            self._save_service(faults)
        if self.launch.panel:
            self._front_display(environment)
        if self.plan.tracked:
            self._follow_processes()

    def _save_service(self, faults: SaveFaults) -> None:
        """The session's save service, for a game that saves through it."""
        try:
            self.gate = SaveGate(self.dest / "save.sock", self.card, self.name, fail=faults.fail,
                                 save_delay=faults.delay, hold=faults.hold, log=self.said)
        except OSError as exc:
            # The session's folder is made under the temporary folder this computer names (TMPDIR).
            # Python refuses a path past a UNIX socket's limit itself, with no error number; the
            # system's own refusals (no permission, a file system without sockets) carry one, and
            # a shorter path would not help them.
            remedy = ("A UNIX socket's path is limited to about 100 bytes: point TMPDIR at a folder "
                      "with a shorter path" if exc.errno is None else
                      "Point TMPDIR at a folder where this user may make a UNIX socket")
            raise MdkError("E-SIM-TEMPORARY", f"The session's save socket could not be made at "
                           f"{self.dest / 'save.sock'} ({exc.strerror or exc}).",
                           f"{remedy} and run it again. No session was run.") from exc

    def _front_display(self, environment: Dict[str, str]) -> None:
        """The panel of a game that declares one, or the record of why it has
        none this session."""
        launch, no_panel = self.launch, self.plan.no_panel
        if no_panel:
            # A console without a panel, or one that gives this game none: no variable at all.
            self.said(f"front display: none this session ({no_panel}); the game runs as on a console without one")
            self.record["front_display"] = {"api": launch.panel, "given": False, "state": "absent", "why": no_panel}
            return
        try:
            self.panel = frontpanel.Panel(self.dest / "display.sock", launch.panel_state or "present",
                                          _pictures_folder(launch))
        except OSError as exc:
            raise MdkError("E-SIM-FRONT-DISPLAY", f"The session's front display could not be made "
                           f"({exc.strerror or exc}).", "No session was run and the save is as it was. Check "
                           "that the folder for the pictures can be written to.") from exc
        environment.update(self.panel.environment())

    def _follow_processes(self) -> None:
        """Begin following the game's processes: everything already running
        (the display server) is not the game's."""
        self.processes = ended.Session()
        try:
            self.processes.begin()
        except OSError as exc:
            raise MdkError("E-SIM-PROCESSES", f"The game's processes cannot be told apart from the others: "
                           f"the process table could not be read before the game started ({exc}).",
                           "No session was run and the save is as it was. Run it again once the process "
                           "table can be read.") from exc

    def run(self, environment: Dict[str, str], policy: StopPolicy) -> Dict[str, Any]:
        """Start the game and wait for it to end, stopping it as `policy` says;
        return how it was stopped. Once the game has started, the save a fresh
        session set aside is given up."""
        entry = Path(self.launch.entry)
        if self.asked:                              # stopped while it was being prepared: close() puts the save back
            raise interrupt.Interrupted(self.asked[0])
        self.started = time.monotonic()
        try:
            # In a session of its own, as a console starts a game (a service with no terminal): the
            # terminal's Ctrl-C reaches mdk alone, which stops the game as a console does.
            process = subprocess.Popen(  # nosec B603: the developer's own entry, no arguments, no shell: running it is what a session is
                [str(self.dest / "game")], cwd=str(self.work), env=environment, stdin=subprocess.DEVNULL,
                stdout=self.launch.game_output, start_new_session=True)
        except OSError as exc:
            if exc.errno == errno.ENOEXEC:
                raise MdkError("E-HOST-ARCH", f"{entry} cannot run on this computer.",
                               "A MUN game is an AArch64 Linux program; run it in the SDK's environment "
                               "with `mdk sim --container`.", str(exc))
            raise MdkError("E-START", f"The game could not be started: {exc}.")
        self.process = process
        self.reached("running")
        if self.told and self.compositor is not None:
            self.picture = presentation.FirstImage(self.started, self.compositor.first_image)
        if self.compositor is not None and self.launch.display.lose == "start":
            self._lose()
        if self.earlier is not None:                # the session has begun: the earlier save is given up
            shutil.rmtree(self.earlier, ignore_errors=True)
        return self._wait(process, policy, self._when_ready())

    def _when_ready(self) -> Callable[[], None]:
        """What is done once, when the game says it is ready: the moment noted,
        and the picture taken, the display server or the panel lost, as the
        run asked."""
        launch, compositor = self.launch, self.compositor
        shot: Optional[Callable[[], Any]] = None
        if compositor is not None and launch.display.screenshot is not None:
            shot = functools.partial(_take_picture, compositor, Path(launch.display.screenshot), self.taken)
        if launch.display.lose == "ready":
            shot = functools.partial(_then, shot, self._lose)

        def when_ready() -> None:
            self.record["ready"] = round(time.monotonic() - self.begun, 3)
            if shot is not None:
                shot()
            if self.panel is not None and self.panel.state == "lost":
                self.panel.lose()
        return when_ready

    def _lose(self) -> None:
        """Stop the display server under the running game because the run
        asked for it, and note it: `triggered` in the record only when the
        server was still there to stop."""
        if self.compositor is not None:
            self.taken["lost_on_request"] = self.compositor.stop()
            self.lost_at = time.monotonic()

    def _wait(self, process: "subprocess.Popen[bytes]", policy: StopPolicy,
              when_ready: Optional[Callable[[], Any]]) -> Dict[str, Any]:
        """Wait for the game to end, stopping it as `policy` says. `when_ready`
        is called once, when the game has said it is ready (the file is looked
        for every 20 ms while the game runs) and before any stop. One look a
        round serves both: a stop at that word (`--stop-when ready`) never
        comes without what the word asks for, whenever in a round it came.

        A session's display server is watched while the game runs. If it is
        lost, the session is over whatever the game goes on doing: one that
        does not end by itself in the time a console takes to look
        (DISPLAY_LOOK) is ended as on any stop, with the reason
        "display_lost", and never waited for longer than the grace period.
        Where a first picture is told, a
        game that shows none within the console's bound is ended with the
        reason "no_image".

        A person's stop (interrupt.py) comes before any other reason, and
        the game is ended as on any stop. A second one does not cut the
        grace period short: a console gives it in full."""
        stop: Dict[str, Any] = {"requested": False}
        while process.poll() is None:
            now = time.monotonic()
            said = STOP_STATES["ready"](self.gate, self.ready)
            if when_ready is not None and said:
                when_ready()
                when_ready = None
            self.reached_state = self.reached_state or self._reached(policy.when, said)
            reason = self._why(policy, now)
            if reason is None:
                time.sleep(0.02)
                continue
            self.asked_at = now
            stop = {"requested": True, "reason": reason, "signal": "SIGTERM"}
            if reason == "interrupted":
                stop["interrupt"] = signal.Signals(self.asked[0]).name
            asked = time.monotonic()
            stop["killed"] = _end(process)
            if not stop["killed"]:
                stop["seconds_to_end"] = round(time.monotonic() - asked, 3)
        if policy.when is not None:
            # A game may do what was waited for and leave by itself between two looks: looked at once more,
            # unless it was stopped, as what a game does on being stopped is not what the run waited for.
            if not stop["requested"] and not self.reached_state:
                self.reached_state = self._reached(policy.when, STOP_STATES["ready"](self.gate, self.ready))
            self.record["stop_when"] = {"state": policy.when, "reached": self.reached_state}
        return stop

    def _reached(self, state: Optional[str], said: bool) -> bool:
        """Whether the state a stop waits for has come. `said` is this round's
        one look at the game's word that it is ready: looked at a second time,
        a word said meanwhile would stop the game before its picture."""
        return said if state == "ready" else STOP_STATES[state](self.gate, self.ready)

    def _why(self, policy: StopPolicy, now: float) -> Optional[str]:
        """Why the game is to be stopped at `now`, if it is: a person's stop,
        a lost display server, a stop `policy` asks for, a first picture that
        did not come in its time, then the run's own time limit."""
        if self.asked:
            return "interrupted"
        if self.compositor is not None and self.lost_at is None and not self.compositor.alive():
            self.lost_at = now
        if self.lost_at is not None:            # the session is over: nothing else ends it, only the look that finds it so
            return "display_lost" if now >= self.lost_at + DISPLAY_LOOK else None
        if (policy.after is not None and now >= self.started + policy.after) or self.reached_state:
            return "stop"
        if self.picture is not None and self.picture.check(now) == "absent":
            return "no_image"
        if policy.timeout is not None and now >= self.started + policy.timeout:
            return "timeout"
        return None

    def account(self, stop: Dict[str, Any]) -> None:
        """Write the session's record once the game has ended: its result and
        stop, then each part the simulator gave it, every part judged only
        once nothing of the game can still change it."""
        record, launch = self.record, self.launch
        if self.panel is not None:
            self.panel.finish()             # the game has ended: what it left in the socket is counted too
            record["front_display"] = self.panel.record(self.panel.since())
        if self.gate is not None:
            # The session is over: a save asked for from now on is refused, and one the card has already
            # taken goes on, as on a console.
            self.gate.end_session()
        record.update(result_of(cast("subprocess.Popen[bytes]", self.process).returncode))
        if self.picture is not None:
            self._account_picture(self.picture)
        record["console_reason"] = self._console_reason(stop)
        self.reached("result")
        record["seconds"] = round(time.monotonic() - self.started, 3)
        record["stop"] = stop
        if self.processes is not None:
            # What the game left running is ended as a console ends it, before anything of the session
            # is accounted for: nothing of the game outlives the run.
            record["ended"] = self.processes.end()
            self.processes = None
        if self.gate is not None:
            self.gate.wait_idle()                   # a write under way finishes, as the console accounts for it
        if self.kept is not None:
            # The game's own result is above and stays as it is, whatever it was: what becomes of its
            # files is judged apart, and only once nothing of the game can still be writing them.
            part = record["directory_saves"]
            over = record["ended"]
            part["capture"] = self.kept.capture(self.name) if over["verified"] else dirsaves.unverified(over)
            record["notes"] = part["notes"] = dirsaves.notes(part)
        if launch.libraries:
            record["libraries"] = loaded.judge(loaded.read(self.dest), self.plan.record_of)
        if self.compositor is not None:
            record["display"] = self._display(self.compositor)

    def _account_picture(self, picture: presentation.FirstImage) -> None:
        """The game's first picture, looked for once more now that the game is
        gone: one shown just before the end was shown."""
        picture.check(time.monotonic())
        report, seen = picture.report, picture.state == "shown"
        told: Dict[str, Any] = {"seen": seen, "watched": True}
        if report is not None and report.at is not None:
            told.update(game_seconds=round(report.at - picture.since, 3), error=report.error)
        if seen and report is not None:
            told["size"] = f"{report.width}x{report.height}"
            if report.at is not None:
                self.stages["first_image"] = round(report.at - self.begun, 3)
        elif picture.state == "absent":
            told["why"] = f"none in the {presentation.FIRST_IMAGE_TIMEOUT:g} s a console waits for it"
        else:
            told["why"] = "the game ended before it showed one"
        self.record["first_image"] = told

    def _console_reason(self, stop: Dict[str, Any]) -> Optional[str]:
        """The reason a console would give for the end of this session
        (docs/runtime.md, "Session results"), for every profile. It is kept
        beside how the game's process ended, and neither is made from the
        other: a game stopped before its first picture is `cancelled` whatever
        its process did then, one that failed by itself is `failed`, and one
        whose display server fell under it lost its display (`display_lost`),
        however it took it, by a signal of its own too.

        None when a console would tell it from something this session did not
        see: a stop is `closed_by_player` once the first picture has been
        shown and `cancelled` before, and only the console sees the picture
        of a game that has the display card to itself. Never `gpu_lost`: a
        console says that from its kernel's own report."""
        reason = stop.get("reason")
        if reason in ("display_lost", "no_image"):
            return reason
        if not stop["requested"]:
            return "display_lost" if self.lost_at is not None else self.record["result"]
        # A stop by the run, which stands here for the player.
        if self.picture is not None:
            return "closed_by_player" if self.picture.shown_by(self.asked_at) else "cancelled"
        # A framebuffer game's first picture is told by nothing, on a console either: stopping it is closing it.
        return "closed_by_player" if self.session_of["display"] == "framebuffer" else None

    def _display(self, compositor: "display_server.Compositor") -> Dict[str, Any]:
        """The display server's part of the record."""
        asked = self.launch.display
        # Lost: gone while the game ran (the session was then ended), or found gone at its end.
        shown: Dict[str, Any] = {"server": "weston, headless", "mode": asked.mode or "1920x1080",
                                 "lost": self.lost_at is not None or not compositor.alive()}
        if asked.lose:
            # Asked for and done are two things: a game that ends before it
            # says it is ready leaves the loss asked for and never tried.
            shown["loss"] = {"requested": True, "when": asked.lose, "triggered": bool(self.taken.get("lost_on_request"))}
        if asked.screenshot is not None:
            # Asked for by name: it is there, whole and new, or the record says why it is not.
            failed = self.taken["failed"] if self.taken.get("asked") else "the game ended before it said it was ready"
            shown["screenshot"] = {"file": str(asked.screenshot), "taken": failed is None,
                                   **({} if failed is None else {"reason": failed})}
        return shown

    def close(self) -> None:
        """Take away what the session made: the game if it still runs, the
        display server, the panel, the save service (its count goes into the
        record), what the game left running, and the session's folder. A
        fresh session's save goes back on the card when the game never
        started."""
        process, record = self.process, self.record
        if process is not None and process.poll() is None:
            _end(process)
        if self.compositor is not None:
            self.compositor.stop()
        if self.panel is not None:
            self.panel.close()
        if self.gate is not None:
            # The saves are counted once the service has stopped: a request it was still refusing is
            # among them. If it was not seen to stop, the count may be short, and the record says so.
            self.gate.close()
            record["save_service"] = {"stopped": self.gate.stopped}
            record["saves"] = list(self.gate.saves)
            record["notes"] = saving_notes(record["restore"], self.gate.asked())
        if self.processes is not None and process is not None:
            self.processes.end()                    # nothing of the game outlives an interrupted session either
        if self.kept is not None:
            self.kept.close()
        if self.earlier is not None and process is None:
            try:
                self.card.put_back(self.earlier)
            except OSError as exc:                  # said, and never in the place of what ended the session
                self.log(f"session {self.name}: the save the card held could not be put back ({exc}); "
                         f"it is in {self.earlier}")
        shutil.rmtree(self.holder, ignore_errors=True)


def _front_display_asked(launch: Launch) -> str:
    """Why this session has no front display, or "" when it has one or the
    game declares none. What the run asks of a panel that cannot be there is
    refused before anything is touched: a game that declares none has no
    panel on a console either, and elsewhere than Linux there is no socket
    of the kind to give it."""
    asked = launch.panel_state is not None or launch.panel_pictures is not None
    if launch.panel is None:
        if asked:
            raise MdkError("E-SIM-FRONT-DISPLAY", "The project declares no front display, so a console gives its "
                           "game none and there is nothing to capture or to change the state of.",
                           'Declare it in mun-project.toml ([front_display] api = "mun-display/1"), or run '
                           "without --front-display and --front-display-state. No session was run.")
        return ""
    if launch.panel_state is not None and launch.panel_state != "absent" and launch.panel_state not in frontpanel.STATES:
        raise MdkError("E-ARGUMENT", f"Unknown state of the front display: {launch.panel_state!r}.",
                       "Known: " + ", ".join(frontpanel.STATES) + ", absent.")
    if launch.panel_state == "absent":
        if launch.panel_pictures is not None:
            raise MdkError("E-SIM-FRONT-DISPLAY", "--front-display with --front-display-state absent: a session "
                           "without a panel has no pictures to write.", "Ask for one or the other.")
        return "asked for with --front-display-state absent"
    if launch.panel_pictures is not None:
        _pictures_folder(launch)
    why = frontpanel.unavailable()
    if why and asked:
        raise MdkError("E-SIM-FRONT-DISPLAY", f"The front display cannot be simulated on this computer: {why}.",
                       "Run it with --container: the SDK environment is Linux, where a console's panel socket "
                       "exists. No session was run and the save is as it was.")
    return why


def _pictures_folder(launch: Launch) -> Optional[Path]:
    """The folder --front-display names, resolved and judged (inside the
    project, a folder or the name of one to make), or None when none was
    asked for."""
    if launch.panel_pictures is None:
        return None
    if launch.panel_within is None:
        raise MdkError("E-SIM-FRONT-DISPLAY", "The front display's pictures need the project they belong to.",
                       "Give the project's folder with the folder for the pictures.")
    return frontpanel.pictures_target(Path(launch.panel_pictures), Path(launch.panel_within))


def _ends_tracked(by_directory: bool, policy: StopPolicy, faults: SaveFaults, launch: Launch) -> bool:
    """Whether this session's end is established for every process of the
    game (ended.py). On Linux it always is: a Linux that does not allow it
    (no process table to read, or the kernel refusing to hand the simulator
    what the game leaves running) has the session refused before anything is
    touched, as a session that cannot be judged must not give up the save
    --fresh sets aside. Elsewhere a session follows the game's own process,
    as it always has, except one with directory saves: its files may be
    copied only when the session is over, so it is refused, before anything
    is touched, as is one asked for with what belongs to the save service of
    other games."""
    if by_directory:
        dirsaves.refuse_options(policy.when, {"--fail": faults.fail, "--save-delay": faults.delay,
                                              "--hold-saves": faults.hold}, launch.extra_env or {})
    why = ended.unavailable() or ended.adopt_descendants()
    if why and sys.platform.startswith("linux"):
        raise MdkError("E-SIM-PROCESSES", f"The game's processes cannot be followed on this Linux: {why}.",
                       "No session was run and the save is as it was. The simulator reads the process table "
                       "(/proc) and is handed what the game leaves running (PR_SET_CHILD_SUBREAPER), which "
                       "Linux allows an ordinary user; run it where both are allowed, as the SDK's environment "
                       "does.")
    if why and by_directory:
        raise MdkError("E-SIM-SAVES", "This project declares directory saves ([saves]), and such a session cannot "
                       f"be simulated on this computer: {why}.",
                       "Its files are copied only once every process of the game has ended, which the simulator "
                       "establishes on Linux. Run it in the SDK's environment: `mdk sim --container`.")
    return why is None


def _end(process) -> bool:
    """End a game as a console does: SIGTERM, then SIGKILL after the grace
    period. Returns whether it had to be killed. The process is waited for."""
    process.send_signal(signal.SIGTERM)
    try:
        process.wait(timeout=STOP_GRACE)
        return False
    except subprocess.TimeoutExpired:
        process.kill()
        process.wait()
        return True


SOUND_CARDS = Path("/proc/asound/cards")
SILENT_SOUND = "pcm.!default { type null }\nctl.!default { type null }\n"


def _silent_sound(dest: Path, record: Dict[str, Any]) -> Dict[str, str]:
    """Where there is no sound card (the SDK environment, most build
    machines) a game that opens the default ALSA device gets a page of
    errors that say nothing about the game. The session is then given a
    default device that takes the sound and plays nothing, and the record
    says so. Where there is a card nothing is changed.

    Two more things keep that session quiet. OpenAL Soft is asked for ALSA,
    as the console asks it, so it goes to that device and does not first try
    sound servers that are not there. And the session gets a runtime folder
    of its own, for it alone: sound libraries look for one before anything
    else and complain of its absence. A session with a display server has
    its HOME for it instead, as on a console (the caller sets it afterwards)."""
    try:
        cards = SOUND_CARDS.read_text(encoding="utf-8", errors="replace")
    except OSError:
        cards = ""
    if cards.strip() and "no soundcards" not in cards:
        return {}
    (dest / "asound.conf").write_text(SILENT_SOUND, encoding="utf-8")
    runtime = dest / "run"
    runtime.mkdir(mode=0o700)
    record["sound"] = {"device": "silent", "reason": "no sound card on this computer"}
    return {"ALSA_CONFIG_PATH": str(dest / "asound.conf"), "ALSOFT_DRIVERS": "alsa", "XDG_RUNTIME_DIR": str(runtime)}


def _then(first: Optional[Callable[[], Any]], second: Callable[[], Any]) -> None:
    if first is not None:
        first()
    second()


def _take_picture(server: "display_server.Compositor", target: Path, taken: Dict[str, Any]) -> None:
    taken["asked"], taken["failed"] = True, server.screenshot(target)
