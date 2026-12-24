# Copyright 2026 Iván Moreno Mendoza
# SPDX-License-Identifier: Apache-2.0

"""The edition of a build: MUN OS's name for one content of a game
(docs/library.md there), which `mdk pack` reads from the package it made and
which a simulated session needs before there is any package.

A console keeps a game's save and its cache by edition: a build that differs
in one byte of its manifest or of its content is another game to it, unless
its catalogue says that both are official. The simulator names its folders
the same way, so that what a session finds there is what a console would
have found.

Nothing here says what an edition is. The card's tree is prepared by the
function MUN OS's card tool prepares it with, judged by its validator and
read by its own `mun_card.edition`; only the image is not made, so this
needs no program of e2fsprogs. What `mdk pack` records of the same build is
the same edition, and a test holds the two together."""

import tempfile
from pathlib import Path
from typing import NamedTuple, Optional

from . import dirsaves, frontdisplay, menu, osrepo
from .project import Project


class Edition(NamedTuple):
    """A build's edition, 64 hexadecimal digits, or None and why it has
    none here."""
    digest: Optional[str]
    why: str = ""

    def folder(self, card_id: str) -> str:
        """The name of the folder a game's save and its cache are kept in:
        `ID@EDITION`, as a console names a cache; the ID alone when the
        edition is not known. An ID holds no `@`, so no game's folder is
        another's."""
        return card_id if self.digest is None else f"{card_id}@{self.digest}"


UNTOLD = Edition(None, "none was given")


def of_build(project: Project, mun_os: Path) -> Edition:
    """The edition a console would give the build as it is now. None, and
    why, for a build MUN OS's card tool would not make a package of: that is
    for `mdk check` and `mdk pack` to refuse, and a session can still be
    simulated. A declaration that no console accepts raises, as everywhere."""
    if not osrepo.tells_editions(mun_os):
        return Edition(None, "the MUN OS in use gives a game no edition")
    tools = osrepo.mun_card(mun_os)
    import mun_card.edition as names       # the submodule a MUN OS without editions lacks
    variant = project.profile["card_variant"]
    if variant not in tools.image.VARIANTS:
        return Edition(None, f"the MUN OS in use makes no package for {project.profile['profile']}")
    card = project.card
    saves = dirsaves.declared(project.saves, tools)
    art = tools.image.Presentation(
        cover=project.path(card["cover"]) if card.get("cover") else None,
        accent=card.get("accent"), background=card.get("background"),
        menu=tuple((option["id"], option["label"], option["icon"]) for option in menu.declared(project.menu, mun_os)),
        front_display=frontdisplay.declared(project.front_display, mun_os))
    with tempfile.TemporaryDirectory(prefix="mdk-edition-") as private:
        staging = Path(private)
        try:
            tools.image.stage_card(
                staging, tools.image.CardSpec(variant=variant, title=card["title"], card_id=card["id"], version=card["version"]),
                tools.image.GameFiles(binary=project.entry, directory=project.content), art,
                {name: saves[f"saves_{name}"] for name in ("directory", "units", "checks", "max_bytes")} if saves else None)
            if project.shape is not None:
                _stage_shape(tools, project, staging)
            seen = tools.validate.validate_card(tools.source.DirectorySource(staging))
            return Edition(names.of_mount(staging, tools.validate.MANIFEST_NAMES[seen.naming], seen.root, seen.entry, seen.cover))
        except tools.errors.CardError as refused:
            said = refused.to_dict()
            return Edition(None, f"MUN OS's card tool makes no package of this build: [{said.get('code')}] {said.get('message')}")
        except OSError as exc:
            return Edition(None, f"the build could not be read whole: {exc.strerror or exc}")


def _stage_shape(tools, project: Project, staging: Path) -> None:
    """The project's Shape package where the card tool puts it, refused as
    the tool refuses one a console would not use whole."""
    result = tools.shapetools.stage_package(project.shape, staging / "content" / tools.shape.PACKAGE_DIR)
    if result.state != "ready" and not project.card.get("shape_partial"):
        raise tools.errors.CardError("shape_not_ready", "El paquete no se usaría entero")
