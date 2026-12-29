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
from .errors import MdkError
from .project import Project


class Edition(NamedTuple):
    """A build's edition, 64 hexadecimal digits, or None and why it has
    none here.

    None is said of two different things. The MUN OS in use may give this
    build no edition: its saves are kept by the ID, as that MUN OS keeps
    them. Or it gives one that could not be read (`failed`): what is kept by
    the ID alone is then another build's or an official title's, and never
    stands in for this one's."""
    digest: Optional[str]
    why: str = ""
    failed: bool = False

    def folder(self, card_id: str) -> str:
        """The name of the folder a game's save and its cache are kept in:
        `ID@EDITION`, as a console names a cache; the ID alone with a MUN OS
        that gives no edition. An ID holds no `@`, so no game's folder is
        another's. An edition that could not be read names none: MdkError."""
        if self.failed:
            raise self.refusal()
        return card_id if self.digest is None else f"{card_id}@{self.digest}"

    def refusal(self) -> MdkError:
        """What is said in place of a session whose save cannot be told from
        the others."""
        return MdkError("E-SIM-EDITION", "The edition of this build, by which its save and its cache are kept, could "
                        "not be read.",
                        "No session was run, and every save and cache is as it was. Put that right (`mdk check` "
                        "inspects the build) and run it again. `--as-official` runs it with the save kept by the "
                        "game's ID, one for all its builds, and no cache.", self.why)


UNTOLD = Edition(None, "none was given")


def of_build(project: Project, mun_os: Path) -> Edition:
    """The edition a console would give the build as it is now. None, and
    why, when the MUN OS in use gives it none; None, why and `failed` when it
    gives one and this could not read it: MUN OS's card tool makes no package
    of the build, or the copy it is read from could not be made or taken away
    (no space, no permission). A declaration that no console accepts raises,
    as everywhere."""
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
    try:
        with tempfile.TemporaryDirectory(prefix="mdk-edition-") as private:
            staging = Path(private)
            tools.image.stage_card(
                staging, tools.image.CardSpec(variant=variant, title=card["title"], card_id=card["id"], version=card["version"]),
                tools.image.GameFiles(binary=project.entry, directory=project.content), art,
                {name: saves[f"saves_{name}"] for name in ("directory", "units", "checks", "max_bytes")} if saves else None)
            if project.shape is not None:
                _stage_shape(tools, project, staging)
            seen = tools.validate.validate_card(tools.source.DirectorySource(staging))
            digest = names.of_mount(staging, tools.validate.MANIFEST_NAMES[seen.naming], seen.root, seen.entry, seen.cover)
    except tools.errors.CardError as refused:
        said = refused.to_dict()
        return Edition(None, f"MUN OS's card tool makes no package of this build: [{said.get('code')}] "
                       f"{said.get('message')}", failed=True)
    except OSError as exc:              # the temporary folder's too, to its removal: a full disk is said, not left behind
        return Edition(None, "the copy of the build it is read from, in this computer's temporary folder, could not be "
                       f"made or taken away: {exc}", failed=True)
    return Edition(digest)


def _stage_shape(tools, project: Project, staging: Path) -> None:
    """The project's Shape package where the card tool puts it, refused as
    the tool refuses one a console would not use whole."""
    result = tools.shapetools.stage_package(project.shape, staging / "content" / tools.shape.PACKAGE_DIR)
    if result.state != "ready" and not project.card.get("shape_partial"):
        raise tools.errors.CardError("shape_not_ready", "El paquete no se usaría entero")
