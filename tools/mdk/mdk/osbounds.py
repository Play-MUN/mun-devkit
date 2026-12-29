# Copyright 2026 Iván Moreno Mendoza
# SPDX-License-Identifier: Apache-2.0

"""How large an entry the MUN OS in use takes, and the store it is copied to.

Both figures are MUN OS's and belong to a revision of it: one revision may
take a larger executable than another. They are read from the checkout mdk
works with, where that revision sets them, so what `mdk check` allows is what
that console copies, on any computer and whatever memory it has free. The
devkit's record of a profile has them too, for a copy of MUN OS that brings
neither file.

What is read is the text of those files: nothing of MUN OS is run. A figure
is taken when that text sets it once, as a number, and the two agree; anything
else is refused, never guessed. Text cannot say what a service does as it
runs: one that changed its own limit without naming it (through another
module, or a name put together) would be read as it was written."""

import ast
import re
from pathlib import Path
from typing import Dict, List, Optional

from .errors import MdkError

# The card service, which copies the entry and refuses a larger one, and the mount it copies it to.
CARD_SERVICE = "services/mun-cardd/cardd.py"
ENTRY_NAME = "STAGE_MAX_BYTES"
LAUNCH_STORE = "services/mun-launchd/deploy/run-mun-launch.mount"
SOURCES = (CARD_SERVICE, LAUNCH_STORE)

UNITS = {"": 1, "k": 1 << 10, "m": 1 << 20, "g": 1 << 30}


def stated(root: Path) -> Dict[str, int]:
    """The bounds the MUN OS at `root` states, under the names a profile's
    record has them by: both, or none when it brings neither file (a partial
    copy). One without the other is refused: completed from the record, it
    would describe a console nobody has. So is a store with no room left
    beside the largest entry, where a game that large could keep nothing."""
    entry, store = _entry(root), _store(root)
    if entry is None and store is None:
        return {}
    if entry is None or store is None:
        there, missing = SOURCES if store is None else reversed(SOURCES)
        raise _refused(
            root, f"has {there} and not {missing}: it states one of the two bounds of an entry without the other"
        )
    if entry >= store:
        raise _refused(
            root,
            f"takes an entry of {entry} bytes ({CARD_SERVICE}) into a store of {store} ({LAUNCH_STORE}), which leaves it no room",
        )
    return {"entry_max_bytes": entry, "launch_store_bytes": store}


def _refused(root: Path, why: str) -> MdkError:
    return MdkError(
        "E-OS-TOOLS",
        f"The MUN OS at {root} {why}.",
        "Run `mdk doctor` to see which MUN OS is in use; `mdk os fetch` brings a whole released one. "
        "If that is the one in use, please report it.",
    )


def _unreadable(root: Path, source: str, what: str) -> MdkError:
    return _refused(root, f"has a {source} from which mdk cannot read {what}")


def _text(root: Path, source: str, what: str) -> Optional[str]:
    try:
        return (root / source).read_text(encoding="utf-8")
    except FileNotFoundError:
        return None
    except (OSError, UnicodeDecodeError) as exc:
        raise _unreadable(root, source, what) from exc


def _product(node: ast.expr) -> Optional[int]:
    """A whole number written as one, or as a product of them (64 * 1024 * 1024)."""
    if isinstance(node, ast.Constant) and type(node.value) is int:
        return node.value
    if isinstance(node, ast.BinOp) and isinstance(node.op, ast.Mult):
        left, right = _product(node.left), _product(node.right)
        return None if left is None or right is None else left * right
    return None


def _sets_the_entry(node: ast.AST) -> bool:
    """Whether `node` names ENTRY_NAME to give it a value or take it away: an
    assignment of any kind (`=`, `*=`, a loop's, under a condition or in a
    function), an import, or a function or class of that name."""
    if isinstance(node, ast.Name):
        return node.id == ENTRY_NAME and not isinstance(node.ctx, ast.Load)
    return ENTRY_NAME in (getattr(node, "name", None), getattr(node, "asname", None))


def _entry(root: Path) -> Optional[int]:
    """The largest entry the card service copies: the number its source
    assigns at the top level, when nothing else in that source sets it."""
    what = f"the largest entry it takes ({ENTRY_NAME})"
    text = _text(root, CARD_SERVICE, what)
    if text is None:
        return None
    try:
        source = ast.parse(text)
    except (SyntaxError, ValueError) as exc:
        raise _unreadable(root, CARD_SERVICE, what) from exc
    values = [
        node.value for node in source.body if isinstance(node, ast.Assign) and any(map(_sets_the_entry, node.targets))
    ]
    size = _product(values[0]) if len(values) == 1 and sum(map(_sets_the_entry, ast.walk(source))) == 1 else None
    if size is None or size <= 0:
        raise _unreadable(root, CARD_SERVICE, what)
    return size


def _mount_options(text: str) -> Optional[str]:
    """The `Options` of a mount unit's [Mount], when one line sets them.
    systemd takes the name with spaces around it, and the last such line
    replaces the whole list of the ones before, whether it has a size or not.
    So a unit that sets them twice gives None, like one with a line that goes
    on in the next (a backslash at its end), which is not put together here."""
    section = ""
    found: List[str] = []
    for line in (raw.strip(" \t") for raw in text.split("\n")):
        if line.startswith(("#", ";")):
            continue
        if line.endswith("\\"):
            return None
        if line.startswith("["):
            section = line
        name, _, value = line.partition("=")
        if section == "[Mount]" and name.rstrip(" \t") == "Options":
            found.append(value)
    return found[0] if len(found) == 1 else None


def _store(root: Path) -> Optional[int]:
    """The size of the launch store, as its mount's options give it."""
    what = "the launch store's size (size= in its only Options)"
    text = _text(root, LAUNCH_STORE, what)
    if text is None:
        return None
    options = _mount_options(text) or ""
    sizes = [option.partition("=")[2] for option in options.split(",") if option.strip().startswith("size=")]
    amount = re.fullmatch(r"([1-9][0-9]*)([kmg]?)", sizes[0].strip().lower()) if len(sizes) == 1 else None
    if amount is None:
        raise _unreadable(root, LAUNCH_STORE, what)
    return int(amount.group(1)) * UNITS[amount.group(2)]
