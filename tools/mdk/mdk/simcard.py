# Copyright 2026 Iván Moreno Mendoza
# SPDX-License-Identifier: Apache-2.0

"""The simulated card: the save it holds for a game, as MUN OS's card service
keeps one (docs/saves.md): what a session is given back, how a write is made
whole, the previous copy, and the console's sentence for each way a card can
refuse one. What asks it is the session's save service (savegate.py)."""

import errno
import json
import os
import time
import uuid
from pathlib import Path
from typing import Any, Dict, List, Optional

from .edition import UNTOLD, Edition

SAVE_MAX_BYTES = 64 * 1024               # a game's payload, measured as compact JSON in UTF-8 (docs/saves.md)
SAVE_FORMATS = {"earlier": "neptune-save/1", "mun": "mun-save/1"}
# The console's sentence for each code a card answers a save with.
CARD_FAULTS = {
    "no_space": "No hay espacio en la tarjeta para guardar la partida",
    "sync_failed": "La tarjeta devolvió un error al escribir",
    "write_failed": "No se pudo escribir la partida",
    "card_removed": "La tarjeta se retiró mientras se guardaba",
    "card_unavailable": "La tarjeta ya no está disponible",
    "card_mismatch": "La tarjeta activa no es la de la sesión",
    "save_path_unsafe": "La ruta de partidas de la tarjeta contiene un enlace o no es una carpeta",
}
# The card's code for a write that failed, by the system's error (an OSError may carry none): write_failed otherwise.
WRITE_FAILURES: Dict[Optional[int], str] = {errno.ENOSPC: "no_space", errno.EIO: "sync_failed"}
TOO_LARGE = "La partida supera el tamaño permitido"


class SimCard:
    """The save area of a console for one game, as a directory:
    `<root>/saves/<id>@<edition>/save.json` and its previous copy, written
    and read by the console's rules.

    A console keeps the save of a game that is not official by its edition
    (MUN OS's docs/library.md): a rebuilt game starts without the save of
    the build before, and going back to that build finds it again. The save
    of an official title is one for all its editions, `<root>/saves/<id>/`
    here: what `official` asks for, and where a game is kept with a MUN OS
    that gives it no edition. That folder is also where the simulator kept
    every game's save before it knew of editions: whatever it holds is never
    taken for the save of any one edition, nor for that of a build whose
    edition could not be read."""

    def __init__(self, root: Path, card_id: str, version: str, saves_rules, naming: str = "mun",
                 declared: Optional[Dict[str, Any]] = None, edition: Edition = UNTOLD, official: bool = False):
        """`declared` is the card's declaration of directory saves, as MUN
        OS's rules name its parts (dirsaves.declared), for a card that has
        one. `edition` is the build's (edition.of_build)."""
        self.root = Path(root)
        self.info = {"id": card_id, "version": version, **(declared or {})}
        self.format = SAVE_FORMATS[naming]
        self.rules = saves_rules            # mun_card.saves, from the MUN OS checkout
        self.insertion = uuid.uuid4().hex[:16]
        self.edition, self.official = edition, official

    @property
    def directory(self) -> Path:
        """The folder this game's save is in. For a build whose edition could
        not be read there is none (MdkError, E-SIM-EDITION), unless it goes
        as an official title's."""
        card_id = self.info["id"]
        return self.root / "saves" / (card_id if self.official else self.edition.folder(card_id))

    @property
    def kept_by(self) -> str:
        """What the save is kept by: "edition", or "title" for one that every
        edition of the game shares."""
        return "title" if self.official or self.edition.digest is None else "edition"

    def others(self) -> List[str]:
        """The folders of this game's other saves here: other editions', and
        the one all of them share (what an earlier mdk kept is there too)."""
        saves, card_id = self.root / "saves", self.info["id"]
        try:
            names = sorted(path.name for path in saves.iterdir() if (path / "save.json").exists())
        except OSError:
            return []
        return [name for name in names
                if name != self.directory.name and (name == card_id or name.startswith(card_id + "@"))]

    # -- starting from no save --------------------------------------------
    def set_aside(self, tag: str) -> Optional[Path]:
        """Leave this game with no save, keeping what it had under a name of
        this session's beside the card's folder; gives that place, or None
        when it had none. One rename: the save is whole or gone, never half.
        Nothing else in the card is touched, another edition's save least of
        all."""
        aside = self.root.with_name(f"{self.root.name}.before-{tag}")
        try:
            os.rename(self.directory, aside)
        except FileNotFoundError:
            return None
        return aside

    def put_back(self, aside: Path) -> None:
        """Undo `set_aside`, for a session that never began: nothing can have
        saved since, so the save's folder is at most an empty one."""
        if self.directory.exists():
            self.directory.rmdir()
        os.rename(aside, self.directory)

    # -- reading ---------------------------------------------------------
    def _read(self, name: str) -> Optional[bytes]:
        path = self.directory / name
        if path.is_symlink() or not path.is_file():
            return None
        _, limit = self.rules.save_bounds(self.info)
        with open(path, "rb") as stream:
            return stream.read(limit + 1)

    def _is_envelope(self, data: Optional[bytes]) -> bool:
        _, limit = self.rules.save_bounds(self.info)
        if data is None or len(data) > limit:
            return False
        try:
            document = self.rules.parse_envelope(data)
        except (ValueError, RecursionError):
            return False
        if not isinstance(document, dict) or document.get("format") != self.format:
            return False
        if document.get("payload_kind") == "files" or self.info.get("saves_directory"):
            # What a console restores and nothing less (docs/saves.md): this card's game, the schema and
            # the declared units, each with its size, its hash and its check. MUN OS's own rule.
            try:
                return self.rules.envelope_problem(document, self.info, self.format) is None
            except (ValueError, RecursionError):
                return False
        return True

    def _other_generation(self, data: Optional[bytes]) -> Optional[str]:
        try:
            document = self.rules.parse_envelope(data) if data is not None else None
        except (ValueError, RecursionError):
            return None
        found = document.get("format") if isinstance(document, dict) else None
        return found if found in SAVE_FORMATS.values() and found != self.format else None

    def offered(self) -> "tuple[Dict[str, Any], Optional[bytes]]":
        """The save a session is given, by the console's restore rules, and
        what is said of it: nothing when there is none; the previous copy,
        marked, when the current one is missing or of the other naming
        generation and the previous one is a valid envelope. A save that is
        not intact is still handed to a single-object game, which reports
        it; a directory-save game cannot, so for it such a save falls back
        to the previous copy too, and is said to be damaged when there is
        none."""
        if not self.directory.is_dir():
            return {"present": False}, None
        data = self._read("save.json")
        other = self._other_generation(data)
        recovered = False
        if data is None or other or (self.info.get("saves_directory") and not self._is_envelope(data)):
            marked = self._marked_recovered(self._read("save.json.prev"))
            if marked is None:
                if other:
                    return {"present": True, "copied": False, "error": {
                        "code": "save_other_generation",
                        "message": "La partida de la tarjeta no corresponde a este juego"}}, None
                if data is not None:
                    return {"present": True, "copied": False, "error": {
                        "code": "save_damaged", "message": "La partida de la tarjeta está dañada",
                        "detail": "save.json no es una partida íntegra y no hay copia anterior válida"}}, None
                return {"present": False}, None
            data, recovered = marked, True
        return {"present": True, "copied": True, "recovered": recovered, "bytes": len(data)}, data

    def _marked_recovered(self, previous: Optional[bytes]) -> Optional[bytes]:
        """The previous copy carrying the mark that tells the game it is the
        previous save, or None when it is not an envelope the console wrote,
        as MUN OS's card service decides (card_saves._marked_recovered). That
        includes one holding text UTF-8 cannot carry, a lone surrogate
        spelled as a JSON escape: the console refuses to store such text, so
        it did not write this file, and could not write it back marked."""
        if previous is None or not self._is_envelope(previous):
            return None
        document = self.rules.parse_envelope(previous)
        document["recovered_from"] = "save.json.prev"
        try:
            return (json.dumps(document, ensure_ascii=False) + "\n").encode("utf-8")
        except UnicodeEncodeError:
            return None

    def restore(self, target: Path) -> Dict[str, Any]:
        """Give a single-object session its copy of the save it is offered."""
        outcome, data = self.offered()
        if data is not None:
            target.write_bytes(data)
            os.chmod(target, 0o600)
        return outcome

    # -- writing ---------------------------------------------------------
    def write(self, session: str, schema: int, payload: dict, kind: Optional[str] = None) -> Dict[str, Any]:
        """Write a save by the console's protocol: the new envelope under a
        temporary name, synced; the current one kept as save.json.prev (or
        set aside as damaged); one rename onto save.json; the directory
        synced. At every step the directory holds a loadable save. `kind` is
        the envelope's payload kind, for a save that is not one object."""
        envelope = {"format": self.format, "game": self.info["id"], "content_version": self.info["version"],
                    "schema": schema, "saved_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
                    "session": session, "insertion": self.insertion, "payload": payload}
        if kind is not None:
            envelope["payload_kind"] = kind
        data = (json.dumps(envelope, ensure_ascii=False) + "\n").encode("utf-8")
        # The console measures what it is about to write against the bound it
        # reads with: a save it confirms is one it reads back whole.
        _, limit = self.rules.save_bounds(self.info)
        if len(data) > limit:
            return {"ok": False, "error": {"code": "save_too_large", "message": TOO_LARGE}}
        if kind is not None and not self._is_envelope(data):
            # Judged by the rule the next session restores with, before the card is touched: a save that
            # would not be given back is not put in the place of one that would.
            return {"ok": False, "error": {"code": "save_failed", "message": "El lanzador no pudo atender el guardado",
                                           "detail": "the save would not be restored by MUN OS's own rule"}}
        published = False
        temporary = self.directory / "save.json.tmp"
        current = self.directory / "save.json"
        unfinished = []
        try:
            self.directory.mkdir(parents=True, exist_ok=True)
            if temporary.exists() or temporary.is_symlink():
                temporary.unlink()
            fd = os.open(temporary, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o644)
            unfinished.append(temporary)
            try:
                written = 0
                while written < len(data):
                    written += os.write(fd, data[written:])
                os.fsync(fd)
            finally:
                os.close(fd)
            if current.is_symlink() or current.exists():
                intact = current.is_file() and not current.is_symlink() and self._is_envelope(self._read("save.json"))
                keep = self.directory / ("save.json.prev" if intact else
                                         "save.json.damaged-" + time.strftime("%Y%m%dT%H%M%SZ", time.gmtime()))
                if current.is_file() and not current.is_symlink():
                    link = Path(str(keep) + ".tmp")
                    if link.exists() or link.is_symlink():
                        link.unlink()
                    # A failed final rename can leave current and previous pointing at the same file.
                    # Renaming another link to that file over previous would leave the link in place.
                    if not (keep.is_file() and not keep.is_symlink() and keep.samefile(current)):
                        os.link(current, link)
                        unfinished.append(link)
                        os.replace(link, keep)
                        unfinished.remove(link)
                else:
                    os.replace(current, keep)
            os.replace(temporary, current)
            published = True
            unfinished.clear()
            directory_fd = os.open(self.directory, os.O_RDONLY)
            try:
                os.fsync(directory_fd)
            finally:
                os.close(directory_fd)
        except OSError as exc:
            for name in unfinished:
                try:
                    name.unlink()
                except OSError:
                    pass
            code = WRITE_FAILURES.get(exc.errno, "write_failed")
            if published and kind == "files":
                code = "save_unconfirmed"
                message = "No se pudo confirmar el guardado"
            else:
                message = CARD_FAULTS[code]
            return {"ok": False, "error": {"code": code, "message": message, "detail": str(exc)}}
        return {"ok": True, "bytes": len(data)}
