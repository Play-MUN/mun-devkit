# Copyright 2026 Iván Moreno Mendoza
# SPDX-License-Identifier: Apache-2.0

"""Start a project: a copy of the native sample under a new name, ready for
`mdk build`, `mdk check`, `mdk pack` and `mdk sim`.

The copy is the project's own from then on: nothing links it back to the
devkit's sample, and a later change to the sample does not reach it. It
records the devkit revision it was started from (mun-devkit.lock.json)."""

import json
import os
import re
import shlex
import shutil
import subprocess  # nosec B404: asks Git for the devkit's own revision, once
from pathlib import Path
import tempfile
from typing import Callable, List, Optional, Union

from . import __version__, osrepo, placing, project
from .errors import MdkError

TEMPLATE = osrepo.DEVKIT_ROOT / "samples" / "hello-mun"
# What a project starts with; build outputs and the sample's own README stay behind.
COPIED = ("Makefile", "mun-project.toml", "content", "src", "tests", "tools")
NAME = re.compile(r"[a-z][a-z0-9-]{1,39}")
README = """# {title}

A MUN game, started from the MUN Devkit's native sample.

Run these from this folder. `{mdk}` is the devkit's tool, where it is from
here; with the devkit's folder on your `PATH`, write `mdk` instead.

```sh
{mdk} build      # compile for a console, inside the SDK environment
{mdk} check      # the build against its runtime profile
{mdk} sim --container --env MUN_HELLO_HEADLESS=1 --env "MUN_HELLO_SCRIPT=up up save wait quit"
{mdk} pack       # build/{name}.img
make test      # the game's own logic, on this computer
```

`mun-project.toml` says what the card will say. `src/game.c` is the game;
`src/main.c` holds the session, the save and the loop. `MUN_DEVKIT` names
the devkit this project builds with (`{devkit}` from here).
"""


def devkit_revision() -> Optional[str]:
    try:
        done = subprocess.run(  # nosec B603, B607: no shell, fixed arguments and the devkit's own path; git from PATH on purpose: the developer's
            ["git", "-C", str(osrepo.DEVKIT_ROOT), "rev-parse", "HEAD"], capture_output=True,
            text=True, check=False, env=osrepo._git_environment())
    except OSError:
        return None
    return done.stdout.strip() if done.returncode == 0 else None


def create(name: str, directory: Path, title: Optional[str], card_id: Optional[str], mun_os: Path) -> Path:
    """Make the project `name` in `directory` (which must not exist or be empty)."""
    validate = osrepo.mun_card(mun_os).validate
    if not NAME.fullmatch(name):
        raise MdkError("E-NEW-NAME", f"{name!r} cannot be a project name.",
                       "Use 2 to 40 lowercase letters, digits or '-', starting with a letter: star-well.")
    title = title or name.replace("-", " ").title()
    card_id = card_id or "game." + name.replace("-", "")
    if not validate.ID_PATTERN.fullmatch(card_id):
        raise MdkError("E-CARD-ID", f"card.id {card_id!r} is not valid.",
                       "3 to 64 characters: lowercase letters, digits, '.', '-' or '_'. It names the game's save "
                       "on every disk: choose it once (for example org.example.star-well).")
    if not title.strip() or len(title) > validate.TITLE_MAX_CHARS or '"' in title or "\\" in title or "\n" in title:
        raise MdkError("E-CARD-TITLE", "The title is empty, too long, or has a quote, backslash or line break.")
    destination = Path(directory)
    try:
        return _publish(destination, lambda staged: _fill(staged, destination, name, title, card_id, mun_os))
    except OSError as exc:
        raise _not_written(destination, exc, "Check that the folder and the one that holds it can be written to and "
                           "have room, then give the same command again: nothing of this attempt was left behind.")


def _not_written(destination: Path, exc: OSError, remedy: str) -> MdkError:
    return MdkError("E-NEW-WRITE", f"The project could not be written at {destination}: {exc.strerror or exc}.", remedy)


def _publish(destination: Path, fill: Callable[[Path], None]) -> Path:
    """Make the project whole in a folder of its own and only then put it at
    `destination`: a failure half way leaves nothing of this attempt behind,
    so the same command can simply be given again.

    The destination may be a folder a terminal stands in and an editor has
    open, so it is never removed, renamed or replaced, and neither is
    anything in it. A destination that does not exist is made at the last
    moment; one that exists must be empty and stays the folder it was, with
    its own permissions. The project's entries are then made one by one,
    each refused if its name was taken meanwhile (`placing`). If the work
    stops, what this attempt put there and nobody touched is taken back;
    what someone edited, saved over or added is kept and named."""
    if os.path.lexists(destination) and not destination.is_dir():
        raise MdkError("E-NEW-EXISTS", f"{destination} already exists and is not a folder.", "Name another directory.")
    if destination.exists():
        _require_empty(destination)
        beside = destination                         # staged inside: where the folder can be written, its parent may not be
    else:
        destination.parent.mkdir(parents=True, exist_ok=True)
        beside = destination.parent
    staged = Path(tempfile.mkdtemp(prefix=".mdk-new-", dir=str(beside)))
    placed = placing.Placement(staged, destination)
    made = False
    try:
        fill(staged)
        try:
            os.mkdir(destination)                    # as `mkdir` makes it; fails if someone made it meanwhile
            made = True
        except FileExistsError:
            if not destination.is_dir():
                raise MdkError("E-NEW-EXISTS", f"{destination} appeared while the project was being made and is not "
                               "a folder.", "Name another directory.") from None
        _require_empty(destination, but=staged)
        try:
            placed.place()
        except placing.Occupied as taken:            # it is not ours to replace
            raise MdkError("E-NEW-EXISTS", f"{taken.target} appeared while the project was being made.",
                           "Nothing of the project was left there. Name another directory, or empty this one.") from None
    except BaseException as cause:
        kept = placed.take_back()
        shutil.rmtree(staged, ignore_errors=True)
        if made and not kept:
            try:
                os.rmdir(destination)                # only if still empty
            except OSError:
                pass
        if kept and isinstance(cause, (MdkError, OSError)):
            raise _kept(destination, cause, kept) from cause
        raise
    shutil.rmtree(staged, ignore_errors=True)
    return destination


def _kept(destination: Path, cause: Union[MdkError, OSError], kept: List[placing.Kept]) -> MdkError:
    """The failure `cause`, said again for a folder that could not be left as
    it was found: no promise that the same command will now work."""
    def said(found: placing.Kept) -> str:
        origin, where = (os.path.relpath(path, destination) for path in found)
        # One that could not be put back under its own name is where it was examined, at the same path.
        return origin if where == origin else f"{origin} (it could not be put back: it is now at {where})"

    names = ", ".join(said(found) for found in kept)
    remedy = (f"These were changed or added in {destination} while the project was being made, and were kept as they "
              f"are: {names}. Everything else of this attempt was taken back. The folder is not empty now: look at "
              "them, then empty it or name another directory.")
    if isinstance(cause, MdkError):
        return MdkError(cause.code, cause.message, remedy)
    return _not_written(destination, cause, remedy)


def _require_empty(destination: Path, but: Optional[Path] = None) -> None:
    # By name: the staging folder may be given back as a whole path where the destination was named as `.`.
    others = [path.name for path in destination.iterdir() if but is None or path.name != but.name]
    if others:
        raise MdkError("E-NEW-EXISTS", f"{destination} already exists and is not empty.", "Name another directory.")


def mdk_from(directory: Path) -> str:
    """The devkit's tool as a command typed in `directory`, quoted for a shell."""
    relative = os.path.relpath(osrepo.DEVKIT_ROOT, Path(directory).resolve())
    # Beside or near the devkit, the short way there; from far away, the whole path reads better.
    near = relative.split(os.sep).count("..") <= 2
    return shlex.quote(os.path.join(relative if near else str(osrepo.DEVKIT_ROOT), "mdk"))


def next_steps(made: Path, here: Path) -> List[str]:
    """What to type after `mdk new`, from `here`: each line works as printed,
    with no mdk on the PATH and whatever the folders are called."""
    mdk = mdk_from(made)
    # Both as the system names them: a folder reached through a link is still the one a terminal stands in.
    return [f"cd {shlex.quote(os.path.relpath(Path(made).resolve(), Path(here).resolve()))}",
            f"{mdk} build",
            f'{mdk} sim --container --env MUN_HELLO_HEADLESS=1 --env "MUN_HELLO_SCRIPT=up up save wait quit"',
            f"{mdk} pack"]


def _fill(directory: Path, destination: Path, name: str, title: str, card_id: str, mun_os: Path) -> None:
    """Write the project into `directory`, as it will stand at `destination`."""
    for item in COPIED:
        source = TEMPLATE / item
        if source.is_dir():
            shutil.copytree(source, directory / item)
        else:
            shutil.copy(source, directory / item)
    relative = os.path.relpath(osrepo.DEVKIT_ROOT, destination.resolve())

    def rewrite(path: str, replacements, wording=()) -> None:
        """`replacements` are settings the project cannot start without;
        `wording` is prose of the sample's, replaced where it still reads so."""
        target = directory / path
        text = target.read_text(encoding="utf-8")
        for old, new in wording:
            text = text.replace(old, new)
        for old, new in replacements:
            if old not in text:
                raise MdkError("E-NEW-TEMPLATE", f"The sample's {path} no longer has {old!r}.",
                               "The devkit's project template and `mdk new` disagree: report it.")
            text = text.replace(old, new)
        target.write_text(text, encoding="utf-8")

    rewrite("mun-project.toml", [
        ('name = "hello-mun"', f'name = "{name}"'), ('id = "mun.hello"', f'id = "{card_id}"'),
        ('title = "MUN Hello"', f'title = "{title}"'), ('entry = "build/hello-mun"', f'entry = "build/{name}"'),
        ('run = "make"', f'run = "make NAME={name}"')],
        wording=[("# MUN Hello: the devkit's native sample. `mdk build`, `mdk check`, `mdk pack`\n"
                  "# and `mdk sim` read this file.", "# `mdk build`, `mdk check`, `mdk pack` and `mdk sim` read this file.")])
    rewrite("Makefile", [("MUN_DEVKIT ?= ../..", f"MUN_DEVKIT ?= {relative}"), ("NAME       ?= hello-mun", f"NAME       ?= {name}")])
    rewrite("content/hello.cfg", [("title = MUN HELLO", f"title = {title.upper()}")])
    (directory / "README.md").write_text(
        README.format(title=title, name=name, devkit=relative, mdk=mdk_from(destination)), encoding="utf-8")
    (directory / ".gitignore").write_text("build/\n", encoding="utf-8")
    lock = {"_comment": "The MUN Devkit revision this project was started from or last checked with.",
            "repository": "https://github.com/Play-MUN/mun-devkit", "commit": devkit_revision() or "unknown",
            "mdk": __version__, "profile": project.load(directory, mun_os).card["profile"]}
    (directory / "mun-devkit.lock.json").write_text(json.dumps(lock, indent=2) + "\n", encoding="utf-8")
