# Copyright 2026 Iván Moreno Mendoza
# SPDX-License-Identifier: MIT-0

extends Node
# What a MUN console gives a game session, for Godot 3: the session's facts
# and the save the console restored (MUN OS docs/runtime.md and
# docs/saves.md).
#
# Add it as an autoload named `Mun`:
#
#     [autoload]
#     Mun="*res://addons/mun/mun.gd"
#
# Saving is not here yet. The console takes a save over a UNIX socket, and
# Godot 3 has no stream for one: `save_write` answers UNAVAILABLE until the
# engine build carries that stream. Its shape is the final one, so a game
# written against it now needs no change then.
#
# Outside a MUN session (the editor, a desktop build) every fact is empty
# and the save functions report UNAVAILABLE; nothing fails.

enum Status {
	OK,
	UNAVAILABLE, # Not in a MUN session, this card has no such feature, or the engine build cannot do it.
	NO_SAVE,     # The card holds no save for this game: a new game.
	DAMAGED,     # A save file exists and is not a save this game can read.
	REFUSED,     # The console answered with an error; see `code`.
	TIMEOUT,     # No answer in time; the save may or may not be on the card.
	IO,          # The save could not be read, or the console closed without answering.
	PROTOCOL,    # An answer that cannot be read.
	ARGUMENT,    # A schema below 1, or data that cannot be written as JSON.
	TOO_LARGE,   # The payload exceeds SAVE_MAX_BYTES.
}

# The console's bound on a save's payload, measured as compact JSON in
# UTF-8, which is how a save is written.
const SAVE_MAX_BYTES := 65536
const SAVE_FORMAT := "mun-save/1"
const _SAVE_FILE_MAX_BYTES := 112 * 1024

# True inside a MUN game session.
var in_session := false
var card_id := ""
var content_version := ""
var session := ""
var runtime_profile := ""
# The card's content, read-only; empty unless the card mounts its content.
var content_dir := ""
# "WIDTHxHEIGHT": the display's mode as the game starts, when the console says.
var display_mode := ""

var _save_file := ""
var _save_socket := ""
var _said_no_stream := false


func _init() -> void:
	session = OS.get_environment("MUN_SESSION")
	in_session = session != ""
	card_id = OS.get_environment("MUN_CARD_ID")
	content_version = OS.get_environment("MUN_CONTENT_VERSION")
	runtime_profile = OS.get_environment("MUN_RUNTIME_PROFILE")
	content_dir = OS.get_environment("MUN_CONTENT_DIR")
	display_mode = OS.get_environment("MUN_DISPLAY_MODE")
	_save_file = OS.get_environment("MUN_SAVE_FILE")
	_save_socket = OS.get_environment("MUN_SAVE_SOCKET")


# The path of a file in the card's content, or "" when there is no content
# or `relative` is not a plain relative path (no leading "/", no "." or
# ".." segment).
func content_path(relative: String) -> String:
	if content_dir == "" or relative == "" or relative.begins_with("/") or relative.ends_with("/"):
		return ""
	for segment in relative.split("/"):
		if segment == "" or segment == "." or segment == "..":
			return ""
	return content_dir.plus_file(relative)


# Reads the save the console restored for this session. Returns a
# Dictionary: `status` (a Status); and on OK, `schema` (the save schema the
# game declared), `recovered` (true when the console handed out the previous
# save because the current one was missing) and `data` (the game's own
# Dictionary, as saved). On DAMAGED, start without it and do not save over
# it unasked: the console keeps it until the player saves on purpose.
#
# Numbers come back as floating point, as JSON has one number type in the
# engine: convert with `int()` what was saved as an integer.
func save_load() -> Dictionary:
	if _save_file == "":
		return {"status": Status.UNAVAILABLE}
	var file := File.new()
	if not file.file_exists(_save_file):
		return {"status": Status.NO_SAVE}
	if file.open(_save_file, File.READ) != OK:
		return {"status": Status.IO}
	if file.get_len() > _SAVE_FILE_MAX_BYTES:
		file.close()
		return {"status": Status.DAMAGED}
	var text := file.get_as_text()
	file.close()
	var parsed := JSON.parse(text)
	if parsed.error != OK or typeof(parsed.result) != TYPE_DICTIONARY:
		return {"status": Status.DAMAGED}
	var envelope: Dictionary = parsed.result
	var format = envelope.get("format")
	var schema = envelope.get("schema")
	# Each type is looked at before its value. A save's content is not to be
	# trusted, and comparing values of two types is a script error: a debug
	# build stops there, and a release build goes on with no defined result.
	if typeof(format) != TYPE_STRING or format != SAVE_FORMAT or typeof(envelope.get("payload")) != TYPE_DICTIONARY \
			or typeof(schema) != TYPE_REAL or schema < 1 or schema != floor(schema):
		return {"status": Status.DAMAGED}
	return {"status": Status.OK, "schema": int(schema), "recovered": envelope.has("recovered_from"),
			"data": envelope["payload"]}


# Asks the console to save `data` under the game's save `schema` (1 or
# more). It never blocks a frame and always answers on a later one, so call
# it with `yield`, from a node in the scene tree:
#
#     var result = yield(Mun.save_write(state(), SAVE_SCHEMA), "completed")
#
# Returns a Dictionary: `status`; on OK, `bytes` (what the card now holds);
# on REFUSED, `code` (the console's stable code: "no_space", "card_removed",
# "save_busy", ...) and `message` (its sentence). Show "saved" only after
# OK: the console answers only once the card holds the save.
#
# With an engine build that has no UNIX-socket stream, which is every build
# today, the answer inside a session is UNAVAILABLE and nothing is written.
# `timeout_ms` bounds the wait for the console's answer once there is one.
# warning-ignore:unused_argument
func save_write(data: Dictionary, schema: int, timeout_ms: int = 25000):
	yield(get_tree(), "idle_frame")
	if schema < 1:
		return {"status": Status.ARGUMENT}
	var payload := JSON.print(data)
	if payload == "" or not payload.begins_with("{"):
		return {"status": Status.ARGUMENT}
	if payload.to_utf8().size() > SAVE_MAX_BYTES:
		return {"status": Status.TOO_LARGE}
	if _save_socket != "" and not _said_no_stream:
		_said_no_stream = true
		printerr("mun: this engine build has no UNIX-socket stream; the console's save service cannot be reached")
	return {"status": Status.UNAVAILABLE}


# A short name for a status, for logs.
func status_name(status: int) -> String:
	return Status.keys()[status].to_lower() if status >= 0 and status < Status.size() else "unknown"
