# Copyright 2026 Iván Moreno Mendoza
# SPDX-License-Identifier: Apache-2.0

"""The session's save service: the socket a game asks its saves of, as MUN OS's
launcher serves it (docs/saves.md). One request a connection, the checks in the
console's order, one save at a time, the bounds on a line and on a payload,
and the answers a run asks for by name (`--fail`). The card that holds the
save is simcard.py."""

import functools
import json
import os
import selectors
import socket
import threading
import time
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, cast

from .errors import MdkError
from .simcard import CARD_FAULTS, SAVE_MAX_BYTES, TOO_LARGE, SimCard

# The request line the console accepts: the payload may spell every
# character as a \uXXXX escape, six bytes for one.
SAVE_LINE_MAX = 6 * SAVE_MAX_BYTES + 4096
JSON_MAX_DEPTH = 64                      # a line nested deeper is not read
SAVE_REQUEST_TIMEOUT = 10.0              # a connection that asks nothing for this long is closed
SAVE_CLIENTS_MAX = 8                     # connections held at once
SAVE_SERVICE_BOUND = 2.0                 # how long the save service is given to stop once its session is over
# Answered by the launcher before the card is asked.
LAUNCHER_FAULTS = {"reader_unavailable": "El lector de tarjetas no está disponible",
                   "save_failed": "El lanzador no pudo atender el guardado"}
# Answered by the launcher when the card service took the save and gave no answer in its time (20 s on a
# console). The save may be on the card or not: neither a refusal nor a loss (docs/saves.md).
SAVE_TIMEOUT = "save_timeout"
SILENCE = {SAVE_TIMEOUT: "No se pudo hablar con el lector de tarjetas"}
# Not a code: the console closes the connection without an answer, as it does
# when the session ends while a save is being asked.
CLOSED = "closed"
ANSWERED_FAULTS = {**CARD_FAULTS, **LAUNCHER_FAULTS, **SILENCE}       # code -> the console's sentence
FAULTS = {**ANSWERED_FAULTS, CLOSED: "(the connection is closed without an answer)"}


def _too_deep(line: bytes, limit: int = JSON_MAX_DEPTH) -> bool:
    """Whether the JSON in `line` nests arrays and objects deeper than `limit`."""
    depth, inside, escaped = 0, False, False
    for byte in line:
        if inside:
            if escaped:
                escaped = False
            elif byte == 0x5C:
                escaped = True
            elif byte == 0x22:
                inside = False
        elif byte == 0x22:
            inside = True
        elif byte in b"[{":
            depth += 1
            if depth > limit:
                return True
        elif byte in b"]}":
            depth -= 1
    return False


class _LineReader:
    """Newline-delimited JSON as the console's launcher reads it: a malformed
    line, one nested too deep or one that is not an object is skipped without
    an answer; a line over the limit, finished or not, is a protocol break
    (OverflowError)."""

    def __init__(self, limit: int):
        self.buffer = bytearray()
        self.limit = limit

    def feed(self, data: bytes) -> List[dict]:
        self.buffer.extend(data)
        messages: List[dict] = []
        while True:
            newline = self.buffer.find(b"\n")
            if newline < 0:
                break
            if newline + 1 > self.limit:            # the line with its newline, as MUN OS's LineReader counts it
                self.buffer.clear()
                raise OverflowError("line over the limit")
            line = bytes(self.buffer[:newline])
            del self.buffer[:newline + 1]
            if _too_deep(line):
                continue
            try:
                message = json.loads(line)
            except ValueError:
                continue
            if isinstance(message, dict):
                messages.append(message)
        # With its newline still to come, a line already at the limit cannot end within it.
        if len(self.buffer) >= self.limit:
            self.buffer.clear()
            raise OverflowError("unfinished line over the limit")
        return messages


class SaveGate:
    """The session's save socket. One thread accepts connections and reads
    requests; each accepted save is written by a worker, and answered only if
    the session is still running when the card has answered.

    A slow card is simulated in two ways. `save_delay` makes each save take
    that long. `hold` keeps each save in the card until release() or the end
    of the session: for whoever needs the save to be in flight while
    something else happens, and to know it (wait_saving()), not to guess it
    from the time passed. Either way a save the card has taken is written
    when the session ends, as a console's card service finishes a write
    that is under way.

    A card that does not answer (`fail` with "save_timeout") has the save
    all the same: it is written, and the game is told that no answer came.
    That is the worse of the two outcomes a console leaves open, for a game
    that would take it for a save that was lost. The answer comes when the
    save is done, not after the 20 s a console waits.

    `clock` is the time the service reads to close a connection that asks
    nothing: monotonic seconds."""

    def __init__(self, path: Path, card: SimCard, session: str, fail: Optional[Dict[str, int]] = None,
                 save_delay: float = 0.0, log: Callable[[str], None] = lambda line: None,
                 request_timeout: float = SAVE_REQUEST_TIMEOUT, hold: bool = False,
                 clock: Callable[[], float] = time.monotonic):
        self.path, self.card, self.session, self.log = Path(path), card, session, log
        self.request_timeout = request_timeout
        self.clock = clock
        self.fail = dict(fail or {})        # code -> how many more saves fail with it (-1: all)
        self.save_delay = save_delay
        self.hold = hold
        self.running = True                 # the session's state, as the launcher sees it
        self.saving = False
        self.saves: List[Dict[str, Any]] = []       # in the order the answers came
        # The same, in the order the game asked: an answer belongs to its request (asked()). A request is
        # entered when it is refused, or when the card is asked for it; one the card has not answered yet
        # is an empty entry here, and none in `saves`.
        self._requests: List[Dict[str, Any]] = []
        self._lock = threading.Lock()
        self._state = threading.Condition(self._lock)      # told when `saving` or `saves` change
        self._release = threading.Event()
        self._stop = threading.Event()
        self._listener = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        self._listener.bind(str(self.path))
        os.chmod(self.path, 0o600)
        self._listener.listen(8)
        self._listener.setblocking(False)
        self._thread = threading.Thread(target=self._serve, name="save-gate", daemon=True)
        self._thread.start()

    # -- the launcher's checks, in its order -------------------------------
    def _take_fault(self, codes) -> Optional[str]:
        with self._lock:
            for code in codes:
                left = self.fail.get(code, 0)
                if left:
                    if left > 0:
                        self.fail[code] = left - 1
                    return code
        return None

    def _record(self, save: Dict[str, Any], saving: Optional[bool] = None,
                asked: Optional[Dict[str, Any]] = None) -> None:
        """Note the answer to a request: to `asked`, its entry among the
        requests, or to a new one for a request refused as it was checked."""
        with self._state:
            if asked is None:
                self._requests.append(save)
            else:
                asked.update(save)
                save = asked
            self.saves.append(save)
            if saving is not None:
                self.saving = saving
            self._state.notify_all()

    def request(self, message: dict, reply: Callable[[Optional[dict]], None]) -> None:
        def refuse(code: str, text: str) -> None:
            self._record({"ok": False, "code": code})
            reply({"type": "saved", "ok": False, "error": {"code": code, "message": text}})
        if not self.running:
            return refuse("no_session", "No hay una sesión de juego en curso")
        if self._take_fault((CLOSED,)):
            self._record({"ok": False, "code": CLOSED})
            return reply(None)
        # `save_failed` is the launcher's own: it could not attend the save, or
        # (MUN OS after v0.1.0-dev.5) could not hand it to the card service.
        # Nothing was written and the session is not left busy: the next save
        # is attended.
        fault = self._take_fault(LAUNCHER_FAULTS)
        if fault:
            return refuse(fault, LAUNCHER_FAULTS[fault])
        if message.get("type") != "save" or not isinstance(message.get("data"), dict):
            return refuse("save_invalid", "La petición de guardado no es válida")
        schema = message.get("schema")
        if not isinstance(schema, int) or isinstance(schema, bool) or schema < 1:
            return refuse("save_invalid", "La versión del esquema de guardado no es válida")
        # Measured as the card will hold it: compact, in UTF-8, every
        # character as itself however the line spelt it. Text UTF-8 cannot
        # carry (half of a surrogate pair, which JSON can spell) is no save.
        try:
            size = len(json.dumps(message["data"], separators=(",", ":"), ensure_ascii=False).encode("utf-8"))
        except UnicodeEncodeError:
            return refuse("save_invalid", "La partida contiene texto que no se puede guardar")
        if size > SAVE_MAX_BYTES:
            return refuse("save_too_large", TOO_LARGE)
        # The session may have ended while the request was checked: whether it is
        # taken is decided under the lock end_session() takes, so a save is either
        # taken before the end (and written, and waited for) or refused once.
        with self._state:
            running, busy = self.running, self.saving
            if running and not busy:
                # Taken: the card is asked for it from now on. Until here it was only being checked,
                # which is no write sent, and no request left unanswered.
                asked: Dict[str, Any] = {}
                self._requests.append(asked)
                self.saving = True
                self._state.notify_all()
        if not running:
            return refuse("no_session", "No hay una sesión de juego en curso")
        if busy:
            return refuse("save_busy", "Ya hay un guardado en curso")

        def work() -> None:
            if self.hold or self.save_delay:
                # The card has the save and has not answered: until it is
                # released (or the session ends), or for as long as it takes.
                self._release.wait(None if self.hold else self.save_delay)
            fault = self._take_fault(CARD_FAULTS)
            if fault:
                outcome: Dict[str, Any] = {"ok": False, "error": {"code": fault, "message": CARD_FAULTS[fault]}}
            else:
                outcome = self.card.write(self.session, schema, message["data"])
            # Only simulate a missing answer to a completed write. Keep a
            # refusal visible and leave the silence for the next write.
            if outcome.get("ok") and self._take_fault(SILENCE):
                outcome = {"ok": False, "error": {"code": SAVE_TIMEOUT, "message": SILENCE[SAVE_TIMEOUT]}}
            self._record({"ok": bool(outcome.get("ok")), **({"bytes": outcome["bytes"]} if outcome.get("ok")
                                                             else {"code": outcome["error"]["code"]})},
                         saving=False, asked=asked)
            if not self.running:
                self.log("save answered after the session ended; not delivered")
                return
            reply({"type": "saved", "ok": bool(outcome.get("ok")),
                   **({"bytes": outcome.get("bytes")} if outcome.get("ok") else {"error": outcome.get("error")})})
        try:
            threading.Thread(target=work, name="save", daemon=True).start()
        except (RuntimeError, OSError):
            # The save was taken and no writer exists to give the slot back: it is given back here, once, as
            # the launcher's own failure (nothing was written), so the session can end and the next save be
            # attended. A writer that did start is left to finish, as always.
            self._record({"ok": False, "code": "save_failed"}, saving=False, asked=asked)
            if self.running:
                reply({"type": "saved", "ok": False,
                       "error": {"code": "save_failed", "message": LAUNCHER_FAULTS["save_failed"]}})

    # -- what the session can be asked about, and told ---------------------
    def release(self) -> None:
        """The held card answers: the save in it, and every later one, goes on."""
        self._release.set()

    def wait_saving(self, timeout: Optional[float] = None) -> bool:
        """Wait until a save is in the card and unanswered. False if `timeout` passed first."""
        with self._state:
            return self._state.wait_for(lambda: self.saving, timeout)

    def wait_saves(self, count: int, timeout: Optional[float] = None) -> bool:
        """Wait until `count` requests have had their outcome (written, refused or closed)."""
        with self._state:
            return self._state.wait_for(lambda: len(self.saves) >= count, timeout)

    def wait_idle(self, timeout: Optional[float] = None) -> bool:
        """Wait until no save is in the card: what it took is written, or
        refused, and recorded. One that is held stays held: release it, or
        end the session, first. False if `timeout` passed first."""
        with self._state:
            return self._state.wait_for(lambda: not self.saving, timeout)

    def asked(self) -> List[Dict[str, Any]]:
        """Every request the service read, in the order the game asked, each
        with its answer as in `saves`, or empty while it has none. A line
        too long to be read is in `saves` alone."""
        with self._state:
            return [dict(request) for request in self._requests]

    @property
    def has_written(self) -> bool:
        """The card holds a save of this session, even if the game got no confirmation."""
        return any(save["ok"] or save.get("code") == SAVE_TIMEOUT for save in list(self.saves))

    # -- the socket --------------------------------------------------------
    def _serve(self) -> None:
        selector = selectors.DefaultSelector()
        selector.register(self._listener, selectors.EVENT_READ, None)
        # Per connection: its reader until it has asked (then None), and the
        # time by which a connection that has asked nothing is closed.
        readers: Dict[socket.socket, Optional[_LineReader]] = {}
        deadlines: Dict[socket.socket, float] = {}

        def drop(connection: socket.socket) -> None:
            readers.pop(connection, None)
            deadlines.pop(connection, None)
            try:
                selector.unregister(connection)
            except (KeyError, ValueError):
                pass
            connection.close()

        def send(connection: socket.socket, message: Optional[dict]) -> None:
            if message is None:             # closed without an answer
                return drop(connection)
            try:
                connection.setblocking(True)
                connection.settimeout(2.0)
                connection.sendall((json.dumps(message, ensure_ascii=False) + "\n").encode("utf-8", "replace"))
            except OSError:
                pass

        while not self._stop.is_set():
            for key, _ in selector.select(timeout=0.05):
                if key.fileobj is self._listener:
                    try:
                        connection, _ = self._listener.accept()
                    except OSError:
                        continue
                    if len(readers) >= SAVE_CLIENTS_MAX:
                        # Room is made by the connection silent for longest;
                        # one waiting for its answer stays.
                        silent = [held for held, reader in readers.items() if reader is not None]
                        if not silent:
                            connection.close()
                            continue
                        drop(min(silent, key=lambda held: deadlines[held]))
                    connection.setblocking(False)
                    readers[connection] = _LineReader(SAVE_LINE_MAX)
                    deadlines[connection] = self.clock() + self.request_timeout
                    selector.register(connection, selectors.EVENT_READ, None)
                    continue
                # Only the listener and the connections it accepted are registered.
                connection = cast(socket.socket, key.fileobj)
                reader = readers.get(connection)
                try:
                    data = connection.recv(65536)
                    # Anything after the request line is read and dropped.
                    requests = reader.feed(data) if (data and reader) else []
                except OverflowError:
                    # No save needs a line that long: the game is told, then dropped. It is an answer (`saves`)
                    # to no request: a console never read one, and what its result says counts none (asked()).
                    with self._state:
                        self.saves.append({"ok": False, "code": "save_too_large"})
                        self._state.notify_all()
                    send(connection, {"type": "saved", "ok": False,
                                      "error": {"code": "save_too_large", "message": TOO_LARGE}})
                    drop(connection)
                    continue
                except OSError:
                    data, requests = b"", []
                if not data:
                    drop(connection)
                    continue
                for message in requests[:1]:            # one request per connection
                    readers[connection] = None
                    self.request(message, functools.partial(send, connection))
            now = self.clock()
            for connection in [held for held, reader in readers.items()
                               if reader is not None and now > deadlines[held]]:
                drop(connection)
        for connection in list(readers):
            drop(connection)
        selector.close()

    def end_session(self) -> None:
        """The game has stopped: no new saves, pending answers undelivered.
        A save the card already has is written."""
        with self._state:
            self.running = False
        self._release.set()

    @property
    def stopped(self) -> bool:
        """Whether the thread that reads requests has stopped. Until it has, a
        request it is refusing can still be added to `saves` (an answer it is
        sending to a game that does not read it holds it for a while); no
        save can be taken once the session is over."""
        return not self._thread.is_alive()

    def close(self) -> None:
        """Stop the service: the session ends if it had not, the thread that
        reads requests is told to stop and waited for up to
        SAVE_SERVICE_BOUND (`stopped` says whether it did), the socket goes."""
        self.end_session()
        self._stop.set()
        self._thread.join(timeout=SAVE_SERVICE_BOUND)
        self._listener.close()
        try:
            self.path.unlink()
        except OSError:
            pass


def parse_fail(values: Optional[List[str]]) -> Dict[str, int]:
    """`CODE` (every save) or `CODE:N` (the next N saves)."""
    plan: Dict[str, int] = {}
    for value in values or []:
        code, _, count = value.partition(":")
        if code not in FAULTS:
            raise MdkError("E-FAULT", f"Unknown save fault {code!r}.", "Known: " + ", ".join(sorted(FAULTS)) + ".")
        try:
            plan[code] = int(count) if count else -1
        except ValueError:
            raise MdkError("E-FAULT", f"{value!r}: the count after ':' must be a number.")
    return plan
