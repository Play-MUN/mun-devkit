# Copyright 2026 Iván Moreno Mendoza
# SPDX-License-Identifier: Apache-2.0

"""A session's record, told: the game's result and its saves in the console's
words, the exit status of `mdk sim`, and the lines a person reads. Nothing
here runs a session or changes what its record says (sim.py makes it)."""

import signal
from typing import Any, Dict, List

from . import dirsaves, frontpanel, interrupt, loaded, savegate
from .savegate import SAVE_TIMEOUT


# What became of the save the card offered, among a console's notes.
RESTORE_NOTES = {"save_damaged": "restore_damaged", "save_other_generation": "save_other_generation"}


def saving_notes(restore: Dict[str, Any], requests: List[Dict[str, Any]]) -> List[str]:
    """The notes a console's result carries for a game that saves through
    the session (MUN OS's docs/saves.md, "What the player is told"), from
    what this session's card was asked and answered (SaveGate.asked()):
    what was restored, then the last save the game asked for, in the order
    it asked. As the console's launcher does, a request answered save_busy,
    or no_session once the session is over, is not counted. The last one
    confirmed is `saved`; refused, `not_saved`; never answered, or answered
    that the card said nothing in its time, `save_unconfirmed`. Beside
    either of those two, an earlier confirmed save is `saved_earlier`. What
    the simulator does not do (take a card out, lose a reader, restart a
    launcher) has no note here."""
    notes = ["restored_previous"] if restore.get("recovered") else []
    refused = restore.get("error", {}).get("code")
    if refused in RESTORE_NOTES:
        notes.append(RESTORE_NOTES[refused])
    counted = [request for request in requests if request.get("code") not in ("save_busy", "no_session")]
    if not counted:
        return notes + ["no_save_asked"]
    if counted[-1].get("ok"):
        return notes + ["saved"]
    refused_outright = "ok" in counted[-1] and counted[-1].get("code") != SAVE_TIMEOUT
    notes.append("not_saved" if refused_outright else "save_unconfirmed")
    if any(request.get("ok") for request in counted[:-1]):
        notes.append("saved_earlier")
    return notes


def result_of(returncode: int) -> Dict[str, Any]:
    """A session's result in the console's words (docs/runtime.md)."""
    if returncode == 0:
        return {"result": "exited", "exit_code": 0}
    if returncode > 0:
        return {"result": "failed", "exit_code": returncode}
    try:
        name = signal.Signals(-returncode).name
    except ValueError:
        name = str(-returncode)
    return {"result": "crashed", "signal": name}


def status(record: Dict[str, Any]) -> int:
    """The exit status of `mdk sim` for a session's record: 0 when the game
    exited with 0 by itself or on a stop, and the simulator's own parts held;
    3 when the game failed, crashed or had to be killed; 4 when the game's
    own result is good and the session is still not one to trust: its display
    server was lost under it (asked for with --lose-display or not), it
    showed no picture in the time a console gives it for one, or
    something the run asked of the simulator was not done: a picture not
    taken, a loss of the display never tried, a --stop-when whose moment
    never came, the game's processes not all seen to end, the save service
    not seen to stop (its count of saves may be short), or the directory
    saves of a game that declares them not copied (the capture was refused,
    or the session was not seen to end).
    The record has each apart.

    A session a person stopped (Ctrl-C, SIGTERM or a closed terminal; the
    record's `stop.interrupt`) ends with 128 + that signal's number, 130 for
    Ctrl-C, whatever the rest of the record says."""
    if record["stop"].get("interrupt"):
        return interrupt.status(signal.Signals[record["stop"]["interrupt"]])
    if record["result"] != "exited" or record["stop"].get("killed"):
        return 3
    shown = record.get("display", {})
    unmet = (not shown.get("screenshot", {"taken": True})["taken"]         # a picture asked for and not taken
             or not shown.get("loss", {"triggered": True})["triggered"]    # a loss asked for and never tried
             or not record.get("stop_when", {"reached": True})["reached"])  # a moment waited for that never came
    over = (record.get("ended", {"verified": True})["verified"]
            and record.get("save_service", {"stopped": True})["stopped"])
    ended_by_console = record["stop"].get("reason") == "no_image"
    if shown.get("lost") or ended_by_console or unmet or not over or not dirsaves.trusted(record.get("directory_saves")):
        return 4
    if not frontpanel.trusted(record.get("front_display")):     # asked of the panel and not done
        return 4
    return 0


def _whose_end(record: Dict[str, Any]) -> str:
    """Whether a game that did not end with 0 was asked to end, said beside
    what its process did, which the record keeps as it was. A status other
    than 0 after a stop (in the MUN build of Godot, 70 when the stop could not
    be finished within its bound, as while the game still loads) is the game's
    answer to that stop, not a failure of its own accord; a status or a signal
    with no stop asked is one. Neither is ever taken for a clean end."""
    if record["result"] == "exited":
        return ""
    stop = record.get("stop", {})
    if not stop.get("requested"):
        return ", by itself: no stop was asked"
    if stop.get("killed"):
        return ""                       # the kill is said in the line already
    return ": that status came after the stop it was asked for, not by itself"


def _edition(record: Dict[str, Any], by_itself: bool) -> List[str]:
    """What is told of the build's edition, by which its save is kept, and,
    when the session found no save (`by_itself`), of the ones this game has
    under others: a build made again starts without them."""
    told = record.get("edition")
    if told is None:
        return []
    named = f"edition {told['digest']}" if told["digest"] else f"edition: not known here ({told['why']})"
    if told["save_kept_by"] == "edition":
        lines = [f"  {named}: its save is its own, and another build is another edition"]
    else:
        lines = [f"  {named}: the save is kept by the game's ID, one for all its builds"]
    if by_itself and told["other_saves"]:
        lines.append(f"  this game has a save here that this session did not use: {', '.join(told['other_saves'])} "
                     "(build/sim-card/saves). A console starts a rebuilt game without the earlier build's save, unless "
                     "both are official; --as-official keeps one for all, in the folder with the ID alone")
    return lines


def _first_image(record: Dict[str, Any]) -> List[str]:
    """What is told of the game's first picture, of the reason a console
    would give for the end of its session, and of a cache it did not have."""
    told = record.get("first_image")
    lines: List[str] = []
    if told is None:
        return lines
    if told["seen"]:
        when = (f"{told['game_seconds']} s after the game started" if "game_seconds" in told
                else "at a time the display server could not tell")
        lines.append(f"  first picture: presented {when}. The display server has no screen: this says that a picture came, "
                     "not how soon a console shows one")
    elif record["stop"].get("reason") == "no_image":
        lines.append(f"  E-SIM-NO-IMAGE the game showed no picture: {told['why']}, and the session was ended as a console "
                     "ends it")
    else:
        lines.append(f"  first picture: {'none' if told['watched'] else 'not observed'}: {told['why']}")
    lines.append("  the reason a console would give for this end: "
                 + (record["console_reason"] or "closed_by_player, or cancelled had its first picture not come yet, which "
                    "was not observed here"))
    if not record.get("cache", {"given": True})["given"]:
        lines.append(f"  cache: none this session ({record['cache']['why']}); what the game compiled is not kept")
    return lines


def describe(record: Dict[str, Any]) -> str:
    restore = record.get("restore", {})
    by_directory = record.get("directory_saves")
    if by_directory:
        restored = "a game with directory saves"
    elif not restore.get("present"):
        restored = "no save on the card (a new game)"
    elif not restore.get("copied"):
        restored = "the card's save was not used: " + restore.get("error", {}).get("code", "?")
    else:
        restored = "save restored" + (" from the previous copy" if restore.get("recovered") else "")
    if record["result"] == "exited":
        ending = "exited (0)"
    elif record["result"] == "failed":
        ending = f"failed (exit code {record['exit_code']})"
    else:
        ending = f"crashed ({record['signal']})"
    stop = record.get("stop", {})
    if stop.get("requested"):
        ending += ((f"; interrupted ({stop['interrupt']}) and" if stop.get("interrupt") else ";") +
                   " stopped with SIGTERM, " +
                   ("KILLED after the 3 s grace period" if stop.get("killed")
                    else f"ended in {stop.get('seconds_to_end')} s"))
    saves = record.get("saves", [])
    good = sum(1 for save in saves if save["ok"])
    silent = sum(1 for save in saves if save.get("code") == SAVE_TIMEOUT)
    refused = [save["code"] for save in saves if not save["ok"] and save["code"] != SAVE_TIMEOUT]
    nothing = by_directory["restore"]["state"] == "none" if by_directory else not restore.get("present")
    lines = [f"session {record['session']}: {restored}",
             f"  game {ending} after {record['seconds']} s{_whose_end(record)}", *_edition(record, nothing)]
    if record.get("laboratory"):
        set_by_hand = ", ".join(f"{name}={value}" for name, value in record["laboratory"]["environment"].items())
        lines.insert(0, f"LABORATORY session, not one a console gives (--lab-env): {set_by_hand}")
    if record.get("menu_entry"):
        lines.insert(1, f"  started from the menu's option {record['menu_entry']} (MUN_MENU_ENTRY), not Play")
    if record.get("language"):
        lines.insert(1, f"  told the console's language, {record['language']} (MUN_LANGUAGE, LANG and LANGUAGE)")
    if record.get("ready") is not None:
        lines.append(f"  said it was ready at {record['ready']} s: the game's own word, not a sign that a picture "
                     "was on screen")
    if by_directory:
        lines += dirsaves.describe(by_directory)
    else:
        lines.append(f"  saves: {good + silent} written" + (f", {len(refused)} refused ({', '.join(refused)})" if refused else "")
                     + (f", {silent} not confirmed ({SAVE_TIMEOUT}: the simulated card has it)" if silent else ""))
    waited = record.get("stop_when")
    if waited and not waited["reached"]:
        lines.append(f"  E-SIM-NOT-DONE --stop-when {waited['state']}: that moment never came, so the game was not "
                     "stopped at it and this run shows nothing about it. How the game itself ended is above")
    if record.get("notes"):
        lines.append("  notes: " + ", ".join(record["notes"]))
    if not record.get("save_service", {"stopped": True})["stopped"]:
        lines.append(f"  E-SIM-SAVE-SERVICE the save service did not stop within {savegate.SAVE_SERVICE_BOUND:g} s of the "
                     "session's end: a request it was refusing may be missing above, and this run is not one to trust")
    left = record.get("ended", {})
    if left.get("left_running") and left.get("verified"):
        lines.insert(2, f"  {left['left_running']} process(es) of the game were still running when it ended; they "
                        "were ended as a console ends them (SIGTERM" + (", then SIGKILL)" if left.get("killed") else ")"))
    elif left and not left["verified"]:
        lines.insert(2, f"  E-SIM-PROCESSES the game's processes were not all seen to end ({left.get('reason')}): "
                        "some may still be running, and this run is not one to trust")
    shown = record.get("display")
    asked = (shown or {}).get("loss")
    if asked and asked["triggered"]:
        lines.append("  display server: stopped " + ("once the game was ready" if asked["when"] == "ready" else
                                                     "as soon as the game had started")
                     + ", as asked (--lose-display); what the game did then is above")
    elif shown and shown["lost"]:
        lines.append("  E-SIM-DISPLAY-LOST the session's display server was lost while the game ran, and the session "
                     "was ended: this run says nothing good about the game, whatever its own exit")
    if asked and not asked["triggered"]:
        lines.append("  E-SIM-NOT-DONE the simulator could not trigger the requested display loss before the "
                     "game or its display server stopped")
    lines += _first_image(record)
    if record.get("sound"):
        lines.append("  sound: no sound card here, so the session had a silent device: nothing was played")
    picture = (shown or {}).get("screenshot")
    if picture:
        lines.append(f"  screenshot: {picture['file']}" if picture["taken"] else
                     f"  E-SIM-SCREENSHOT the picture asked for was not taken: {picture['reason']}; {picture['file']} "
                     "is as it was")
    if "libraries" in record:
        lines += loaded.describe(record["libraries"], record["profile"])
    if "front_display" in record:
        lines += frontpanel.describe(record["front_display"])
    return "\n".join(lines)
