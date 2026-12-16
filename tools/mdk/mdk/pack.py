# Copyright 2026 Iván Moreno Mendoza
# SPDX-License-Identifier: Apache-2.0

"""Make a project's game package, or its disk image, with MUN OS's own card
tool, and record what went into it.

mdk does not write a manifest or build a file system: `mun-card create` does,
with the validator the console runs, and `mun-card inspect` reads the result
back the way a console would. mdk adds the checks before, and a record after.

What it makes is the one the MUN OS in use reads: the game package
`build/NAME.mun` when its card tool writes them, the disk image
`build/NAME.img` otherwise (up to v0.1.0-dev.5). Either is made and read
back in a folder of its own beside the place it goes (`build/.mdk-pack-*`,
on the same file system), and put there, with its record
(`build/NAME.card.json`), only once it is the card that was checked: a pack
that is refused or fails leaves the last one and its record as they were."""

import hashlib
import json
import os
import shutil
import stat
import subprocess  # nosec B404: runs MUN OS's card tool from the pinned checkout
import sys
import tempfile
from pathlib import Path
from typing import Any, Dict, Optional

from . import __version__, checks, osrepo
from .errors import MdkError
from .project import Project


def pack(project: Project, mun_os: Path) -> Dict[str, Any]:
    if project.shape is None:
        return _pack(project, mun_os, None)
    # The Shape package is judged and packed from one private copy (checks.check_shape), gone with the pack.
    with tempfile.TemporaryDirectory(prefix="mdk-shape-") as private:
        return _pack(project, mun_os, Path(private) / "shape")


def _pack(project: Project, mun_os: Path, snapshot: Optional[Path]) -> Dict[str, Any]:
    report = checks.check_project(project, mun_os, snapshot)
    print(checks.render(report))
    if not report["ok"]:
        raise MdkError("E-CHECK", "The game's image was not made: the build does not pass mdk's checks.",
                       "Fix the errors above and run `mdk pack` again.")
    if project.profile["stage"] != "accepted":
        raise MdkError("E-PROFILE-BETA", f"No image of the game can be made for the profile {project.profile['profile']} yet: "
                       f"{project.profile['status']}.",
                       "Build, check and simulate against it meanwhile; the image comes when a released MUN OS has it.")
    target = output_file(project, mun_os)
    project.output.mkdir(parents=True, exist_ok=True)
    record_path = project.output / f"{project.name}.card.json"
    work = Path(tempfile.mkdtemp(prefix=".mdk-pack-", dir=str(project.output)))
    aside = work / "earlier"
    superseded = _superseded(record_path, target)
    try:
        made = work / target.name
        record = _create(project, mun_os, report, made, snapshot)
        written = work / record_path.name
        written.write_text(json.dumps(record, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        _put_in_place(made, written, target, record_path, aside)
    finally:
        # Gone with the pack, unless it holds the earlier disk: one that could not be put back (the error
        # says so) or not removed once the new pair was in place (the W-CARD-CLEANUP remark says so).
        if not os.path.lexists(aside):
            shutil.rmtree(work, ignore_errors=True)
    if superseded is not None:
        _drop_superseded(superseded)
    print(f"{'package' if target.suffix == '.mun' else 'card':<8} {target}")
    print(f"         sha256 {record['image_sha256']}")
    print(f"         a console reads it as: {record['card']['title']} ({record['card']['id']}) "
          f"v{record['card']['version']}, {record['card']['profile']}, entry {record['card']['entry']}")
    if "edition" in record:
        print(f"         edition {record['edition']}")
    if "shape" in record:
        print(f"         Shape {record['shape'].get('format')}, {record['shape']['state']}")
    print(f"record   {record_path}")
    return record


def output_file(project: Project, mun_os: Path) -> Path:
    """What `mdk pack` makes of `project` with the MUN OS at `mun_os`: the
    game package `build/NAME.mun` when that MUN OS's card tool writes them,
    which it shows by judging the name under the rule the console's library
    reads; otherwise the disk image `build/NAME.img`. A name the rule
    refuses is refused here, with one that would do, before anything is
    written."""
    judged = osrepo.package_name(mun_os, f"{project.name}.mun")
    if judged is None:
        return project.image
    if not judged["valid"]:
        suggested = judged.get("suggested")
        raise MdkError("E-PACKAGE-NAME", f"The game package of this project cannot be called {judged['name']}: "
                       f"{judged['problem']}.", "Rename the project (`name` under [project] in mun-project.toml) to one "
                       "the console reads" + (f"; for instance {Path(suggested).stem}." if suggested else "."))
    return project.output / judged["name"]


def _superseded(record_path: Path, target: Path) -> Optional[Path]:
    """The earlier pack's file when it is of the other kind than `target`:
    the disk image `NAME.img` a MUN OS without game packages made, before a
    `NAME.mun`, or back. Taken only as the earlier record names it, in the
    same folder, a regular file with the bytes that record gives: anything
    else (no record, another name, a link, a file changed since) is not
    this pack's to remove, and is left as it is."""
    try:
        earlier = json.loads(record_path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    name = earlier.get("image") if isinstance(earlier, dict) else None
    if not isinstance(name, str) or name == target.name or Path(name).name != name:
        return None
    if Path(name).stem != target.stem or Path(name).suffix not in (".img", ".mun"):
        return None
    path = target.parent / name
    try:
        if not stat.S_ISREG(path.lstat().st_mode):
            return None
        if checks.sha256_file(path) != earlier.get("image_sha256"):
            return None
    except OSError:
        return None
    return path


def _drop_superseded(path: Path) -> None:
    """Remove the earlier pack's file of the other kind once the new image
    and its record are in place, and say so. Cleanup only, as for the
    earlier disk: a failure undoes nothing and is a warning
    (W-CARD-CLEANUP)."""
    try:
        path.unlink()
    except FileNotFoundError:
        return
    except OSError as exc:
        print(MdkError("W-CARD-CLEANUP", f"The new image and its record are in place; the previous pack's {path.name} "
                       f"could not be removed ({exc.strerror or exc}) and is at {path}.",
                       "Delete it once you no longer need it: the record names the new image.").render(),
              file=sys.stderr)
        return
    print(f"removed  {path} (the previous pack's, made with another MUN OS revision)")


def _put_in_place(made: Path, written: Path, image: Path, record: Path, aside: Path) -> None:
    """Put a checked disk, then its record, where the last ones are. The
    earlier disk is moved aside first and brought back if the record cannot
    follow. Only a regular file at the disk path is taken for an earlier
    disk: anything else there (a folder, a link, whatever it names) is
    refused before anything moves, and left as it is. Once both are in place
    the pack stands: an earlier disk that cannot then be removed is left
    where it was moved, and a warning (W-CARD-CLEANUP) says where. Two moves
    are not one: a computer that stops between them leaves the new disk
    beside the earlier record, which names another image_sha256; and two
    packs of one project at once are not provided for."""
    moved = placed = False
    try:
        if _earlier_disk(image):
            image.replace(aside)
            moved = True
        made.replace(image)
        placed = True
        written.replace(record)
    except OSError as exc:
        try:
            if moved:
                aside.replace(image)
            elif placed:
                image.unlink()
        except OSError as again:
            where = f"the earlier image is in {aside}" if moved else f"the new image is at {image} with no record"
            raise MdkError("E-CARD-WRITE", f"The image was made and checked, and could not be put in place with its "
                           f"record ({exc.strerror or exc}); undoing that failed too ({again.strerror or again}): "
                           f"{where}.", "Put it back by hand, or remove it, then run `mdk pack` again.") from exc
        raise MdkError("E-CARD-WRITE", f"The image was made and checked, and could not be put in place with its "
                       f"record ({exc.strerror or exc}). The last image and its record are as they were.",
                       f"Check that {image.parent} can be written to, then run `mdk pack` again.") from exc
    if moved:
        _drop_earlier(aside)


def _drop_earlier(aside: Path) -> None:
    """Remove the earlier disk once the new one and its record are both in
    place. This is only cleanup: a failure undoes nothing and is not an
    error. It is said on standard error (W-CARD-CLEANUP) with where that
    disk is, and pack() keeps its folder for it."""
    try:
        aside.unlink(missing_ok=True)
    except OSError as exc:
        print(MdkError("W-CARD-CLEANUP", f"The new image and its record are in place; the previous image could not "
                       f"be removed ({exc.strerror or exc}) and is at {aside}.",
                       "Delete it, with the folder that holds it, once you no longer need it.").render(),
              file=sys.stderr)


def _earlier_disk(image: Path) -> bool:
    """Whether an earlier disk is at `image`: a regular file is one, and
    nothing there is none. Anything else (a folder, a link, whatever it
    names) is not a disk a pack made, and is refused (E-CARD-WRITE) so that
    the caller moves nothing. An error reading the path is the caller's
    OSError."""
    try:
        previous = image.lstat()
    except FileNotFoundError:
        return False
    if not stat.S_ISREG(previous.st_mode):
        raise MdkError("E-CARD-WRITE", f"The image's path {image} holds something other than a file (such as a "
                       "folder or a link); mdk does not replace it.",
                       f"Move or rename {image.name} in {image.parent}, then run `mdk pack` again: the image "
                       "always goes to build/, named after the project.")
    return True


def _create(project: Project, mun_os: Path, report: Dict[str, Any], image: Path,
            snapshot: Optional[Path]) -> Dict[str, Any]:
    """Make the disk at `image` with MUN OS's card tool, read it back with
    its inspection, and give the record of what a console reads there.
    `snapshot`: the checked copy of the Shape package, or None."""
    tool = osrepo.card_tool(mun_os)
    card = project.card
    command = tool + ["create", str(image), "--variant", project.profile["card_variant"],
                      "--game", str(project.entry), f"--title={card['title']}", f"--id={card['id']}",
                      f"--version={card['version']}", "--force"]       # =VALUE: a title may start with '-'
    if project.content is not None:
        command += ["--content", str(project.content)]
    if isinstance(card.get("size_mib"), int):
        command += ["--size", str(card["size_mib"])]
    if project.saves is not None:                 # checked above, by MUN OS's own rule
        command += [f"--saves-directory={project.saves['directory']}", f"--saves-max-bytes={project.saves['max_bytes']}"]
        command += [f"--saves-unit={unit}:{check}" for unit, check in zip(project.saves["units"], project.saves["checks"])]
    for option in ("cover", "accent", "background"):
        if card.get(option):
            value = str(project.path(card[option])) if option == "cover" else card[option]
            command.append(f"--{option}={value}")
    if snapshot is not None:                      # the copy checked above, by MUN OS's own rule
        command.append(f"--shape={snapshot}")
        if card.get("shape_partial"):
            command.append("--shape-partial")
    created = subprocess.run(  # nosec B603: this Python and the pinned card tool, no shell; values go as --name=VALUE or absolute paths
        command, capture_output=True, text=True, check=False)
    print(created.stdout, end="")
    if created.returncode != 0:
        raise MdkError("E-CARD-TOOL", "MUN OS's card tool refused to make the game's image.",
                       "Its message is above; the codes are listed in MUN OS's docs/game-cards.md.",
                       (created.stderr or created.stdout).strip())
    inspected = subprocess.run(  # nosec B603: this Python and the pinned checkout's card tool, no shell, on the image just made
        tool + ["inspect", str(image), "--json"], capture_output=True, text=True,
        check=False)
    try:
        seen = json.loads(inspected.stdout)
    except ValueError:
        raise MdkError("E-CARD-TOOL", "The card tool's inspection of the new card could not be read.",
                       detail=(inspected.stderr or inspected.stdout).strip())
    if not seen.get("valid"):
        error = seen.get("error", {})
        raise MdkError("E-CARD-INVALID", f"The card was made, and a console would refuse it: [{error.get('code')}] "
                       f"{error.get('message')}.", "See MUN OS's docs/game-cards.md for that code.",
                       str(error.get("detail") or ""))
    if seen.get("unchanged") is not True:
        raise MdkError("E-CARD-INVALID", "The card changed while MUN OS's card tool was reading it back, so what it "
                       "read is not known to be what the card holds.", "Run `mdk pack` again, with nothing else "
                       "writing in the build folder.")
    _is_the_game_asked_for(project, seen["card"], _files_on(tool, image), report["entry"]["sha256"])
    tool_line = next((line.strip() for line in created.stdout.splitlines() if line.strip().startswith("mke2fs:")), "")
    record = {
        "format": "mdk-card-record/1",
        "image": image.name,
        "image_sha256": seen["sha256"],
        "image_bytes": image.stat().st_size,
        "card": {key: seen["card"].get(key) for key in ("id", "title", "version", "kind", "arch", "profile", "entry",
                                                         "access", "naming")},
        "entry_sha256": report["entry"]["sha256"],
        "entry_bytes": report["entry"]["size"],
        "entry_needs": report["entry"]["needed"],
        "content": report["content"],
        "tools": {"mdk": __version__, "mun_os": osrepo.identity(mun_os), "mke2fs": tool_line.replace("mke2fs: ", "")},
    }
    if seen["card"].get("saves_directory"):       # directory saves, as a console reads them from the card
        record["saves"] = {key: seen["card"].get("saves_" + key) for key in ("directory", "units", "checks", "max_bytes")}
    # The content's own name, the same wherever the game is kept (MUN OS's docs/library.md). A MUN OS that
    # does not tell editions yet says nothing of it, and neither does the record.
    if isinstance(seen.get("edition"), str):
        record["edition"] = seen["edition"]
    if snapshot is not None:
        # The package as a console reads it from the card itself, which must be what was checked: in
        # what a console would use of it, and file by file.
        on_card = seen.get("shape") or {"state": "none"}
        if on_card["state"] != report["shape"]["state"]:
            raise MdkError("E-SHAPE", f"The Shape package reads from the card as {on_card['state']}, and its folder "
                           f"was checked as {report['shape']['state']}: the card does not carry what was checked.",
                           "Run `mdk pack` again; MUN OS's `mun-card shape check` on the image says what it finds.")
        _holds_as_checked(osrepo.mun_card(mun_os), image, seen["card"]["root"], snapshot)
        record["shape"] = on_card
    return record


def _files_on(tool, image: Path) -> Dict[str, str]:
    """Every regular file on the image by its path, with its SHA-256, as
    MUN OS's card tool reads them (`hash --files`)."""
    listed = subprocess.run(  # nosec B603: this Python and the pinned checkout's card tool, no shell, on the image just made
        tool + ["hash", str(image), "--files"], capture_output=True, text=True, check=False)
    if listed.returncode != 0:
        raise MdkError("E-CARD-TOOL", "MUN OS's card tool could not list the files of the image it made.",
                       "Nothing was put in place. Run `mdk pack` again; if it says so again, please report it.",
                       (listed.stderr or listed.stdout).strip())
    return {path: digest for digest, _, path in (line.partition("  ") for line in listed.stdout.splitlines()) if path}


def _is_the_game_asked_for(project: Project, card: Dict[str, Any], files: Dict[str, str], entry_sha256: str) -> None:
    """The image as a console reads it, against what the card tool was asked
    to make: a game (`kind` "game", runnable) with the project's identity,
    version and exact profile, whose entry is the build that was checked,
    byte for byte. Where the tool puts the entry is its own rule; that the
    file there is this build is the devkit's to check. A tool that made
    something else (a test card, which a console describes and never runs)
    still made a valid image, which no other check here refuses: it is
    refused before anything is put in place."""
    wanted = {"kind": "game", "runnable": True, "id": project.card["id"], "title": project.card["title"],
              "version": project.card["version"], "profile": project.profile["profile"]}
    differ = [f"{key} is {card.get(key)!r}, not {value!r}" for key, value in wanted.items() if card.get(key) != value]
    entry = card.get("entry")
    if not isinstance(entry, str) or files.get(entry) != entry_sha256:
        differ.append(f"its entry ({entry!r}) is not the build that was checked")
    if differ:
        raise MdkError("E-CARD-INVALID", "The image was made, and a console would read it as something other than "
                       "the game asked for: " + "; ".join(differ) + ".",
                       "Nothing was put in place: the last image and its record are as they were. The MUN OS tools "
                       "in use made it (`mdk doctor` names their revision): please report it.")


def _holds_as_checked(tools, image: Path, root: str, snapshot: Path) -> None:
    """The card's package, against the copy that was checked and handed to
    the card tool: the same files and folders, each file the same bytes. The
    package is read off the card in one pass, with the debugfs MUN OS's tools
    use (`rdump`), rather than a reader started for every file."""
    package = tools.shape.PACKAGE_DIR
    with tempfile.TemporaryDirectory(prefix="mdk-readback-") as held:
        subprocess.run(  # nosec B603: the debugfs MUN OS's tools use, no shell, reading the image just made
            [tools.image.find_tool("debugfs"), "-R", f'rdump "/{root.strip("/")}/{package}" "{held}"', str(image)],
            capture_output=True, check=False)
        on_card = _inventory(Path(held) / package)
    checked = _inventory(snapshot)
    differ = sorted(name for name in set(on_card) | set(checked) if on_card.get(name) != checked.get(name))
    if differ:
        raise MdkError("E-SHAPE", "The Shape package on the card is not the copy that was checked: "
                       + ", ".join(differ[:8]) + (f" and {len(differ) - 8} more" if len(differ) > 8 else "") + ".",
                       "Nothing was put in place. Run `mdk pack` again; if it says so again, please report it.")


def _inventory(folder: Path) -> Dict[str, str]:
    """Every entry under `folder` by its path inside it: a file by its
    SHA-256, a folder as such, anything else (a link) as neither. Links are
    never followed. Nothing at all when there is no folder."""
    found: Dict[str, str] = {}
    for top, folders, files in os.walk(folder):
        for name in folders + files:
            path = Path(top) / name
            kind = os.lstat(path).st_mode
            found[path.relative_to(folder).as_posix()] = (
                "folder" if stat.S_ISDIR(kind) else
                hashlib.sha256(path.read_bytes()).hexdigest() if stat.S_ISREG(kind) else "not a file")
    return found
