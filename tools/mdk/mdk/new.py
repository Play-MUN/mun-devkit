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
from typing import Callable, List, Optional

from . import __version__, osrepo, project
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
        raise MdkError("E-NEW-WRITE", f"The project could not be written at {destination}: {exc.strerror or exc}.",
                       "Check that the folder and the one that holds it can be written to and have room, then give "
                       "the same command again: nothing of this attempt was left behind.")


def _publish(destination: Path, fill: Callable[[Path], None]) -> Path:
    """Make the project whole in a folder of its own and only then put it at
    `destination`: a failure half way leaves nothing of this attempt behind,
    so the same command can simply be given again.

    A destination that does not exist is the staged folder itself, renamed.
    One that exists (and is empty) is kept as it is, the folder a terminal
    may be standing in, with its own permissions: the project is staged
    inside it and its files are moved up, and never over anything that
    appeared there meanwhile."""
    if os.path.lexists(destination) and not destination.is_dir():
        raise MdkError("E-NEW-EXISTS", f"{destination} already exists and is not a folder.", "Name another directory.")
    if not destination.exists():
        destination.parent.mkdir(parents=True, exist_ok=True)
        staged = Path(tempfile.mkdtemp(prefix=".mdk-new-", dir=str(destination.parent)))
        try:
            fill(staged)
            staged.chmod(0o777 & ~_umask())          # a folder as `mkdir` would have made it, not the staging's private one
            os.rename(staged, destination)
        except BaseException:
            shutil.rmtree(staged, ignore_errors=True)
            raise
        return destination
    _require_empty(destination)
    staged = Path(tempfile.mkdtemp(prefix=".mdk-new-", dir=str(destination)))
    moved: List[Path] = []
    try:
        fill(staged)
        _require_empty(destination, but=staged)
        for item in sorted(staged.iterdir()):
            target = destination / item.name
            if os.path.lexists(target):              # it appeared since the look above: it is not ours to replace
                raise MdkError("E-NEW-EXISTS", f"{target} appeared while the project was being made.",
                               "Nothing of the project was left there. Name another directory, or empty this one.")
            os.rename(item, target)
            moved.append(target)
        staged.rmdir()
    except BaseException:
        for target in moved:                         # only what this attempt put there
            if target.is_dir() and not target.is_symlink():
                shutil.rmtree(target, ignore_errors=True)
            else:
                target.unlink()
        shutil.rmtree(staged, ignore_errors=True)
        raise
    return destination


def _require_empty(destination: Path, but: Optional[Path] = None) -> None:
    # By name: the staging folder may be given back as a whole path where the destination was named as `.`.
    others = [path.name for path in destination.iterdir() if but is None or path.name != but.name]
    if others:
        raise MdkError("E-NEW-EXISTS", f"{destination} already exists and is not empty.", "Name another directory.")


def _umask() -> int:
    current = os.umask(0)
    os.umask(current)
    return current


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
