# Copyright 2026 Iván Moreno Mendoza
# SPDX-License-Identifier: Apache-2.0

"""mdk: the MUN Devkit host tool.

    mdk doctor          what this computer has and lacks for each step
    mdk os fetch        get the MUN OS revision this devkit is pinned to
    mdk env build       build the SDK build environment (once; needs the network)
    mdk new NAME        start a project from one of the devkit's samples
                        (--engine c, the default, godot3 or godot4)
    mdk build           build the project inside that environment
    mdk check           inspect the build against its runtime profile
    mdk pack            make the game's image (NAME.mun, or NAME.img with v0.1.0-dev.5)
                        with MUN OS's card tool, and record it
    mdk sim             run the game in the session simulator

Run it in a project directory (one with mun-project.toml), or name one with
--project. Packing and the simulator use MUN OS's own tools from a checkout:
--mun-os, MUN_OS_DIR, the copy `mdk os fetch` makes, or ../mun-os beside the
devkit."""

import argparse
import contextlib
import json
import os
import shlex
import shutil
import signal
import subprocess  # nosec B404: only names CalledProcessError, a failed tool's error; this module starts nothing
import sys
from pathlib import Path
from typing import Dict, List, Optional

from . import __version__, checks, container, dirsaves, edition, engines, frontdisplay, frontpanel, interrupt, menu, new, osrepo, pack, project, sim
from .errors import MdkError


def _project(args) -> "tuple[project.Project, Path]":
    mun_os = osrepo.require(args.mun_os, quiet=getattr(args, "json", False))
    return project.load(Path(args.project), mun_os), mun_os


def cmd_doctor(args) -> int:
    rows: List["tuple[str, str, str]"] = []
    missing = False
    version = sys.version_info
    ok = version >= (3, 9)
    rows.append(("ok" if ok else "MISSING", "Python", f"{version.major}.{version.minor}.{version.micro}"
                 + ("" if ok else " (3.9 or later is needed)")))
    missing |= not ok
    try:
        mun_os = osrepo.find(args.mun_os)
        found = osrepo.identity(mun_os)
        rows.append(("ok" if found["pin"] != "differs" else "differs", "MUN OS tools", osrepo.describe(found)[14:]))
        try:
            image = osrepo.mun_card(mun_os).image
            for name in pack.IMAGE_TOOLS:
                tool = image.find_tool(name)
                rows.append(("ok", name, f"{image.tool_version(tool)} ({tool})"))
        except osrepo.mun_card(mun_os).errors.CardError:
            rows.append(("MISSING", "e2fsprogs", f"{name} was not found; needed to make the game's image. {pack.E2FSPROGS}"))
            missing = True
    except MdkError as exc:
        rows.append(("MISSING", "MUN OS tools", exc.message + " " + exc.remedy.splitlines()[0]))
        missing = True
    compiler = shutil.which("cc")
    rows.append(("ok" if compiler else "absent", "C compiler", compiler or "only needed for the devkit's own host tests"))
    try:
        container.docker()
    except MdkError as exc:
        rows.append(("absent", "container runtime", exc.message + " Needed for `mdk build`."))
    else:
        try:
            built = container.image_exists()
            rows.append(("ok" if built else "not built", "SDK environment",
                         container.image_tag() + ("" if built else "; run `mdk env build` (needed for `mdk build`)")))
        except MdkError as exc:      # installed and not answering: nothing to build, something to start
            rows.append(("stopped", "container runtime", f"{exc.message} {exc.remedy} Needed for `mdk build`."))
    for state, name, text in rows:
        print(f"{state:9} {name:16} {text}")
    return 1 if missing else 0


def cmd_os(args) -> int:
    if args.action == "fetch":
        root = osrepo.fetch(args.source)
        print(f"fetched  {root}")
    elif args.action == "reference":
        root = osrepo.find(args.mun_os)
        made = osrepo.write_reference(root)
        print(f"reference  {osrepo.REFERENCE_FILE}\n"
              f"           {made['release']} ({made['commit'][:12]}), from {root}\n"
              f"next       {osrepo.REFERENCE_VARIABLE}={osrepo.DEVELOPMENT} MDK_STRICT_PIN=1 mdk check "
              f"--mun-os {shlex.quote(str(root))}\n"
              "           The variable chooses what to check against, and --mun-os (or MUN_OS_DIR) the MUN OS to read. "
              "Without the variable\n"
              "           the published pin is used, as always.")
        return 0
    else:
        root = osrepo.find(args.mun_os)
    found = osrepo.identity(root)
    print(osrepo.describe(found))
    for line in found["differences"]:
        print("  " + line)
    return 0 if found["pin"] != "differs" else 2


def cmd_new(args) -> int:
    mun_os = osrepo.require(args.mun_os)
    made = new.create(args.name, Path(args.directory or args.name), args.title, args.card_id, mun_os, args.engine)
    print(f"created  {made}")
    for line in new.notes(project.load(made, mun_os)):
        print(f"note     {line}")
    for count, line in enumerate(new.next_steps(made, Path.cwd(), mun_os)):
        print(("next     " if count == 0 else "         ") + line)
    return 0


def cmd_env(args) -> int:
    if args.action == "build":
        container.build_image()
    container.require_image()
    for name, value in container.describe().items():
        print(f"{name:16} {value}")
    return 0


def cmd_build(args) -> int:
    found, mun_os = _project(args)
    print(found.build["run"], flush=True)
    done = container.run(["sh", "-c", found.build["run"]], found.directory, mun_os, tee=True)
    # The build's own commands, kept: some of what a program was built with
    # (stack-clash protection) leaves no mark in the program itself. A build
    # that compiled nothing leaves the record of the one that did.
    log = found.build["run"] + "\n" + done.stdout
    found.write_output("build.log", log)
    commands = checks.compiler_commands(log)
    if commands:
        found.write_output(checks.COMMANDS_FILE,
                           json.dumps({"format": "mdk-compile-commands/1", "commands": commands}, indent=2) + "\n")
    if done.returncode != 0:
        raise MdkError("E-BUILD", f"The build command failed (exit code {done.returncode}).", "Its output is above.")
    if not found.entry.is_file():
        raise MdkError("E-BUILD", f"The build finished without producing {found.build['entry']}.",
                       "Check build.entry in mun-project.toml.")
    record = {"format": "mdk-build-record/1", "mdk": __version__, "environment": container.describe(),
              "entry": found.build["entry"], "entry_sha256": checks.sha256_file(found.entry)}
    found.write_output("BUILD-INFO.json", json.dumps(record, indent=2) + "\n")
    report = checks.check_project(found, mun_os)
    print(checks.render(report))
    return 0 if report["ok"] else 2


def cmd_check(args) -> int:
    found, mun_os = _project(args)
    report = checks.check_project(found, mun_os)
    if args.json:
        print(json.dumps({**report, "errors": [e.to_dict() for e in report["errors"]],
                          "warnings": [w.to_dict() for w in report["warnings"]]}, indent=2))
    else:
        print(checks.render(report))
    return 0 if report["ok"] else 2


def cmd_pack(args) -> int:
    """With --json, standard output carries one JSON object and nothing
    else: how the pack ended (pack.RESULT_FORMAT). Everything a person
    reads, the card tool's own lines included, goes to standard error.

    The answer is given after the package and its record are in place, and
    giving it can fail (the reader closed the pipe): the package then
    stays, the command ends with E-PACK-RESULT and status 1, and a tool
    that reads the answer has none to take a package from. Nothing is
    undone: the pair in build/ is a good one, and the next pack replaces
    it. When a pack fails and the answer cannot be given either, the
    pack's own error is the one said."""
    if not args.json:
        found, mun_os = _project(args)
        pack.pack(found, mun_os)
        return 0
    answers = sys.stdout
    try:
        with contextlib.redirect_stdout(sys.stderr):
            found, mun_os = _project(args)
            result = pack.made(found, pack.pack(found, mun_os))
    except MdkError as refused:
        try:
            pack.answer(answers, {"outcome": "failed", "error": refused.to_dict()})
        except (OSError, ValueError):
            _no_more_answers()
        raise
    try:
        pack.answer(answers, result)
    except (OSError, ValueError) as exc:
        _no_more_answers()
        raise MdkError("E-PACK-RESULT", f"The package and its record are in place ({result['package']} in "
                       f"{result['directory']}), and how the pack ended could not be written to standard output "
                       f"({getattr(exc, 'strerror', None) or exc}).",
                       "A tool reading that answer takes no package from this run: run it again.") from exc
    return 0


def _no_more_answers() -> None:
    """Standard output is gone (a closed pipe): point it at nothing, so that
    the interpreter's last flush of it does not fail in its turn and change
    the command's status."""
    try:
        os.dup2(os.open(os.devnull, os.O_WRONLY), sys.stdout.fileno())
    except (OSError, ValueError):
        pass


def _sim_arguments(args) -> List[str]:
    """The simulator's own options, to repeat inside the environment."""
    passed: List[str] = []
    for name in ("stop_after", "stop_when", "timeout", "save_delay", "display", "screenshot", "menu_entry",
                 "front_display", "front_display_state", "language", "lose_display"):
        value = getattr(args, name)
        if value is not None:
            passed += ["--" + name.replace("_", "-"), str(value)]
    for value in args.fail or []:
        passed += ["--fail", value]
    for value in args.env or []:
        passed += ["--env", value]
    for value in args.lab_env or []:
        passed += ["--lab-env", value]
    for flag in ("console_env", "json", "fresh", "hold_saves", "libraries", "no_cache", "as_official"):
        if getattr(args, flag):
            passed.append("--" + flag.replace("_", "-"))
    return passed


def _variables(option: str, items: Optional[List[str]]) -> Dict[str, str]:
    """The variables an option names, each as NAME=VALUE."""
    found = {}
    for item in items or []:
        name, separator, value = item.partition("=")
        if not separator or not name:
            raise MdkError("E-ARGUMENT", f"{option} needs NAME=VALUE, not {item!r}.")
        found[name] = value
    return found


def cmd_sim(args) -> int:
    found, mun_os = _project(args)
    if not container.inside() and found.entry.is_file():        # inside, the one who asked for the container said it
        for warning in engines.check(checks.sha256_file(found.entry)):
            print(warning.render(), file=sys.stderr, flush=True)
    if args.container:
        done = container.run(["python3", "/opt/mun-devkit/mdk", "sim", "--project", "/work", *_sim_arguments(args)],
                             found.directory, mun_os)
        return done.returncode
    extra, laboratory = _variables("--env", args.env), _variables("--lab-env", args.lab_env)
    # The game's menu, as a console would take it: a menu it refuses refuses the card, Play included; an
    # option it does not declare is never started; its variable is the console's alone to set.
    menu.refuse_variable({**extra, **laboratory})
    entry = menu.chosen(menu.declared(found.menu, mun_os), args.menu_entry)
    # The console's language, told only as the MUN OS in use tells one.
    language = sim.console_language(mun_os, args.language)
    # The front display: a declaration a console would not take is refused as `mdk check` refuses it.
    panel = frontdisplay.declared(found.front_display, mun_os)
    mun_card = osrepo.mun_card(mun_os)
    # A declaration of directory saves chooses the kind of session by itself; one a console would not
    # accept is refused here, before anything of the card is read.
    declared = dirsaves.declared(found.saves, mun_card)
    # A console keeps a game's save and its cache by the edition of what it opens: so does the simulator, which
    # runs no session of a build whose edition could not be read (sim._judge), unless --as-official asks for it.
    build = edition.of_build(found, mun_os)
    card = sim.SimCard(found.output / "sim-card", found.card["id"], found.card["version"], mun_card.saves,
                       declared=declared, edition=build, official=args.as_official)
    log = (lambda line: print(line, file=sys.stderr)) if args.json else print
    shown = sim.Display(mode=args.display, lose=args.lose_display,
                        screenshot=(found.directory / args.screenshot) if args.screenshot else None)
    launch = sim.Launch(found.entry, found.card["profile"], content=found.content, display=shown,
                        extra_env=extra, lab_env=laboratory, console_env=args.console_env, libraries=args.libraries,
                        # With --json, standard output is the record and nothing else: what the game
                        # prints goes with the rest of what is said to a person, on standard error.
                        game_output=sys.stderr if args.json else None,
                        menu_entry=entry, panel=panel,
                        panel_state=args.front_display_state,
                        panel_pictures=(found.directory / args.front_display) if args.front_display else None,
                        panel_within=found.directory, mun_os=mun_os, language=language,
                        # Beside the card's folder, never in it: --fresh gives up the saves, not the cache. By the
                        # edition always: one that could not be read has none, whoever's the save is.
                        cache=(None if args.no_cache or build.failed else
                               found.output / "sim-cache" / build.folder(found.card["id"])))
    policy = sim.StopPolicy(after=args.stop_after, timeout=args.timeout, when=args.stop_when)
    faults = sim.SaveFaults(fail=sim.parse_fail(args.fail), delay=args.save_delay or 0.0, hold=args.hold_saves)
    # --fresh is the simulator's to carry out, once nothing else can refuse the session.
    record = sim.simulate(card, launch, policy, faults, log, fresh=args.fresh)
    print(json.dumps(record, indent=2) if args.json else sim.describe(record))
    return sim.status(record)


def parser() -> argparse.ArgumentParser:
    top = argparse.ArgumentParser(prog="mdk", description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    top.add_argument("--version", action="version", version=f"mdk {__version__}")
    sub = top.add_subparsers(dest="command", metavar="COMMAND")

    def command(name: str, function, help_text: str) -> argparse.ArgumentParser:
        p = sub.add_parser(name, help=help_text)
        p.set_defaults(function=function)
        p.add_argument("--project", default=".", metavar="DIR", help="the project directory (default: here)")
        p.add_argument("--mun-os", metavar="DIR", help="the MUN OS checkout to use")
        return p

    command("doctor", cmd_doctor, "what this computer has and lacks")
    p = command("os", cmd_os, "the MUN OS revision the devkit works with")
    p.add_argument("action", choices=("fetch", "info", "reference"),
                   help="fetch the pinned revision; say which revision is in use (information only: status 2 when "
                        "the tools mdk reads differ, never a gate on the commit; `mdk check` with MDK_STRICT_PIN=1 is "
                        "that gate); or record the checkout named by --mun-os as this computer's development reference")
    p.add_argument("--from", dest="source", metavar="PATH_OR_URL",
                   help="fetch from this repository instead of the one the lock names (a local clone avoids the network)")
    p = command("new", cmd_new, "start a project from one of the devkit's samples")
    p.add_argument("name", help="the project's name: lowercase letters, digits and '-'")
    p.add_argument("--engine", choices=tuple(new.ENGINES), default="c",
                   help="what the game is made with: " + "; ".join(f"{k}, {v.says}" for k, v in new.ENGINES.items())
                        + " (default: c)")
    p.add_argument("--directory", metavar="DIR", help="where to make it (default: ./NAME)")
    p.add_argument("--title", help="the game's title on the card (default: from the name)")
    p.add_argument("--id", dest="card_id", metavar="ID", help="card.id, which names the save (default: game.NAME, without the hyphens of NAME)")
    p = command("env", cmd_env, "the SDK build environment")
    p.add_argument("action", choices=("build", "info"))
    command("build", cmd_build, "build the project inside the SDK environment")
    p = command("check", cmd_check, "inspect the build against its runtime profile")
    p.add_argument("--json", action="store_true")
    p = command("pack", cmd_pack, "make the game's image (NAME.mun or NAME.img) and record it")
    p.add_argument("--json", action="store_true",
                   help="answer on standard output with one JSON object for a tool to read (the package made, with "
                        "its SHA-256 and its record's, or the error that left the last package as it was); what a "
                        "person reads goes to standard error")
    p = command("sim", cmd_sim, "run the game in the session simulator")
    p.epilog = ("exit status: 0 the game exited with 0 and everything asked of the simulator was done; "
                "1 no session was run (an error, on standard error); "
                "2 the command line was not understood: nothing was run (the usage, on standard error); "
                "3 the game failed, crashed or had to be killed; "
                "4 the game ended well but its display server was lost, a picture or a loss of the display "
                "that was asked for was not done, it showed no picture in the time a console gives it, "
                "the moment --stop-when waits for never came, "
                "the front display's state lost or its pictures asked for "
                "were not done, the simulator could not tell that every process of the game ended or did not "
                "see the save service stop, or the files of a game with directory saves were not copied; "
                "128 + N a person stopped the run with signal N (130 for Ctrl-C): the game was stopped as a "
                "console stops it and the record given, or, before it started, nothing was run (docs/errors.md)")
    p.add_argument("--container", action="store_true",
                   help="run inside the SDK environment (for an AArch64 Linux build on another host)")
    p.add_argument("--stop-after", type=float, metavar="SECONDS",
                   help="end the session as the console does: SIGTERM, then SIGKILL after 3 s")
    p.add_argument("--stop-when", choices=[state for state in sim.STOP_STATES if state], metavar="STATE",
                   help="end it the same way once a save is in the card, unanswered (saving), "
                        "once the card holds a save of this session (saved), or once the game has "
                        f"created the file named in its {sim.READY_VARIABLE} (ready); a game with directory saves "
                        "has no save service, so only ready")
    p.add_argument("--timeout", type=float, metavar="SECONDS", help="the simulator's own bound for the run")
    p.add_argument("--fail", action="append", metavar="CODE[:N]",
                   help="answer saves with this code (every save, or the next N): " + ", ".join(sorted(sim.FAULTS))
                        + ". With save_timeout the simulated card has the save and the game is told that no answer "
                          "came; with any other the save is not written")
    p.add_argument("--save-delay", type=float, metavar="SECONDS", help="how long the simulated card takes to save")
    p.add_argument("--hold-saves", action="store_true",
                   help="the simulated card does not answer a save while the session lasts; "
                        "the save is written when the session ends")
    p.add_argument("--display", default="1920x1080", metavar="WxH", help="MUN_DISPLAY_MODE for a GL-profile game")
    p.add_argument("--env", action="append", metavar="NAME=VALUE", help="add a variable of the game's own to its environment; one the session sets is refused")
    p.add_argument("--front-display", metavar="DIR",
                   help="for a game that declares the front display (experimental): write the pictures it sends "
                        "as PNG files in a new folder of this run, DIR/run-NNNN; DIR is a folder inside the "
                        "project, and nothing already in it is removed or replaced")
    p.add_argument("--front-display-state", choices=[*frontpanel.STATES, "absent"],
                   help="what the front display does this session: present (the default), absent (a console "
                        "without one), busy (it reads nothing), lost (it goes once the game is ready) or asleep "
                        "(frames are taken and not shown)")
    p.add_argument("--menu-entry", metavar="ID",
                   help="start the game from that option of its menu ([menu.ID]), as a console does: MUN_MENU_ENTRY=ID. "
                        "Without it, the session starts as Play does, with no such variable")
    p.add_argument("--language", metavar="CODE",
                   help="tell the game the console's language, as a MUN OS that has languages tells it: "
                        "MUN_LANGUAGE=CODE, with LANG and LANGUAGE. CODE is one of that MUN OS's languages; a MUN OS "
                        "that tells games no language refuses it (E-SIM-LANGUAGE). Without it, none is told")
    p.add_argument("--screenshot", metavar="FILE",
                   help="for a profile with a display server: write the server's own picture of the screen to FILE "
                        "(a PNG, in the project's folder) once the game says it is ready; a picture not taken leaves "
                        "FILE as it was and ends the run with status 4")
    p.add_argument("--lose-display", nargs="?", const="ready", choices=sim.LOSE_WHEN, metavar="WHEN",
                   help="for a profile with a display server: stop the server once the game says it is ready (ready, "
                        "without a WHEN), or as soon as the game has started, while it loads (start), to see "
                        "what the game does. Never status 0: 3 if the game then fails or must be killed, 4 if it "
                        "ends well, including when the game or display server ended before the test ran")
    p.add_argument("--libraries", action="store_true",
                   help="list what the game loads while it runs, and say which of it the profile does not promise")
    p.add_argument("--no-cache", action="store_true",
                   help="for a profile with a display server: give the game no cache this time, as a console that has "
                        "none to give; without it the game's cache is build/sim-cache/<card id>@<edition>, kept between runs "
                        "of the same build, or build/sim-cache/<card id>, one for all its builds, with a MUN OS that "
                        "gives the game no edition")
    p.add_argument("--lab-env", action="append", metavar="NAME=VALUE",
                   help="for a trial that is not a console's session: set a variable of the display server, the "
                        "graphics driver, the loader or the cache, which --env refuses; the record and what is told "
                        "of it say so")
    p.add_argument("--console-env", action="store_true",
                   help="also set the variables a console gives the profile's games for its devices (display, sound and "
                        "controllers)")
    p.add_argument("--fresh", action="store_true",
                   help="start with no save; the one this session would have found is given up once the game has started, "
                        "and no other. Where all the builds share one (--as-official, or a MUN OS that gives the game no "
                        "edition), it is given up for all of them")
    p.add_argument("--as-official", action="store_true",
                   help="keep the save as a console keeps an official title's: one for every edition of the game, so that "
                        "a rebuilt game goes on with it. Without it the save is the build's own, as a console keeps that "
                        "of any other game: a rebuilt game starts with none, and the earlier build's stays with it. With "
                        "a MUN OS that gives the game no edition, the save is one for all either way. A build whose "
                        "edition cannot be read runs only with this option, and with no cache")
    p.add_argument("--json", action="store_true", help="print the session record as JSON: the one value on standard output")
    return top


def main(argv: Optional[List[str]] = None) -> int:
    args = parser().parse_args(argv)
    if not getattr(args, "function", None):
        parser().print_help()
        return 64
    try:
        return args.function(args)
    except interrupt.Interrupted as exc:
        print(exc.render(), file=sys.stderr)
        return exc.status
    except MdkError as exc:
        print(exc.render(), file=sys.stderr)
        return 1
    except KeyboardInterrupt:
        # Ctrl-C anywhere else: what was under way stops, and a person reads one line, not a traceback.
        print("E-INTERRUPTED  Stopped (SIGINT).", file=sys.stderr)
        return interrupt.status(signal.SIGINT)
    except subprocess.CalledProcessError as exc:
        print(f"E-TOOL  {exc}", file=sys.stderr)
        return 1
