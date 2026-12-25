# Copyright 2026 Iván Moreno Mendoza
# SPDX-License-Identifier: Apache-2.0

"""How large an entry the MUN OS in use takes, and the store it is copied to.

Both figures are MUN OS's and belong to a revision of it: one revision may
take a larger executable than another. They are read from the checkout mdk
works with, where that revision sets them, so what `mdk check` allows is what
that console copies, on any computer and whatever memory it has free. The
devkit's record of a profile has them too, for a copy of MUN OS that does not
bring these files."""

import ast
import re
from pathlib import Path
from typing import Dict, Optional

from .errors import MdkError

# The card service, which copies the entry and refuses a larger one, and the mount it copies it to.
CARD_SERVICE = "services/mun-cardd/cardd.py"
ENTRY_NAME = "STAGE_MAX_BYTES"
LAUNCH_STORE = "services/mun-launchd/deploy/run-mun-launch.mount"
SOURCES = (CARD_SERVICE, LAUNCH_STORE)

UNITS = {"": 1, "k": 1 << 10, "m": 1 << 20, "g": 1 << 30}


def stated(root: Path) -> Dict[str, int]:
    """The bounds the MUN OS at `root` states, under the names a profile's
    record has them by. A file that is not there (a partial copy) states
    none; one that is there and cannot be read with certainty is refused,
    since any figure would be a guess."""
    found = {"entry_max_bytes": _entry(root), "launch_store_bytes": _store(root)}
    return {name: value for name, value in found.items() if value is not None}


def _unreadable(root: Path, source: str, what: str) -> MdkError:
    return MdkError(
        "E-OS-TOOLS",
        f"The MUN OS at {root} has a {source} from which mdk cannot read {what}.",
        "Run `mdk doctor` to see which MUN OS is in use; if it is a released one, please report it.",
    )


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


def _entry(root: Path) -> Optional[int]:
    """The largest entry the card service copies, read as the number its
    source assigns, never by running the service."""
    what = f"the largest entry it takes ({ENTRY_NAME})"
    text = _text(root, CARD_SERVICE, what)
    if text is None:
        return None
    try:
        body = ast.parse(text).body
    except (SyntaxError, ValueError) as exc:
        raise _unreadable(root, CARD_SERVICE, what) from exc
    values = [
        node.value
        for node in body
        if isinstance(node, ast.Assign)
        and any(isinstance(target, ast.Name) and target.id == ENTRY_NAME for target in node.targets)
    ]
    size = _product(values[0]) if len(values) == 1 else None
    if size is None or size <= 0:
        raise _unreadable(root, CARD_SERVICE, what)
    return size


def _store(root: Path) -> Optional[int]:
    """The size of the launch store, as its mount's options give it."""
    what = "the launch store's size (size= in Options)"
    text = _text(root, LAUNCH_STORE, what)
    if text is None:
        return None
    sizes = [
        option.partition("=")[2]
        for line in text.splitlines()
        if line.startswith("Options=")
        for option in line.partition("=")[2].split(",")
        if option.strip().startswith("size=")
    ]
    amount = re.fullmatch(r"([1-9][0-9]*)([kmg]?)", sizes[0].strip().lower()) if len(sizes) == 1 else None
    if amount is None:
        raise _unreadable(root, LAUNCH_STORE, what)
    return int(amount.group(1)) * UNITS[amount.group(2)]
