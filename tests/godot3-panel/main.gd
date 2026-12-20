# Copyright 2026 Iván Moreno Mendoza
# SPDX-License-Identifier: Apache-2.0

extends Node
# The front display through the Godot 3 adapter, one case a run
# (tests/test_godot3_front_display.py): it takes the place of the sample's
# main.gd in a copy of the sample. MUN_PANEL_CASE names the case. Every
# case prints what each call answered, then tells the simulator it is
# ready (`mdk sim --stop-when ready` stops it then).
#
# The pictures are the test's: `ramp`, one byte a pixel, every pixel of
# column x at the value x (0 to 255); `stripes`, the panel's own layout,
# every pixel of row y at the level y % 16.

var _case := OS.get_environment("MUN_PANEL_CASE")
# What a game is given, typed as the adapter gives it.
var _panel: Reference


func _ready() -> void:
	_panel = Mun.front_display()
	var said := PoolStringArray()
	if _case == "busy":
		said = _flood()
	else:
		said = _calls()
	print("panel-probe: ", said.join("; "))
	var mark := File.new()
	if mark.open(OS.get_environment("MUN_SIM_READY_FILE"), File.WRITE) == OK:
		mark.close()


func _constant(name: String) -> int:
	if ClassDB.class_exists("MunFrontDisplay"):
		return ClassDB.class_get_integer_constant("MunFrontDisplay", name)
	return _panel.get_script().get_script_constant_map()[name] if _panel.get_script() != null else -1


func _ramp() -> PoolByteArray:
	var picture := PoolByteArray()
	picture.resize(_constant("PICTURE_BYTES"))
	var width := _constant("WIDTH")
	for at in picture.size():
		picture[at] = at % width
	return picture


func _stripes() -> PoolByteArray:
	var frame := PoolByteArray()
	frame.resize(_constant("FRAME_BYTES"))
	var row_bytes := _constant("WIDTH") / 2
	for at in frame.size():
		var level: int = (at / row_bytes) % 16
		frame[at] = (level << 4) | level
	return frame


# `bytes` without its first byte.
func _shorter(bytes: PoolByteArray) -> PoolByteArray:
	return bytes.subarray(1, bytes.size() - 1)


# `bytes` with one byte more.
func _longer(bytes: PoolByteArray) -> PoolByteArray:
	var more := PoolByteArray(bytes)
	more.append(0)
	return more


func _calls() -> PoolStringArray:
	var said := PoolStringArray()
	said.append("constants %d %d %d %d %d %d" % [_constant("WIDTH"), _constant("HEIGHT"), _constant("LEVELS"),
			_constant("PICTURE_BYTES"), _constant("FRAME_BYTES"), _constant("EXPIRY_MAX_MS")])
	said.append("class " + _panel.get_class() + (" " + str(ClassDB.class_exists("MunFrontDisplay"))))
	said.append("open " + _panel.open())
	said.append("again " + _panel.open())
	said.append("rate %d" % _panel.rate())
	var ramp := _ramp()
	said.append("short " + _panel.show(_shorter(ramp), 0))
	said.append("long " + _panel.show(_longer(ramp), 0))
	said.append("negative " + _panel.show(ramp, -1))
	said.append("beyond " + _panel.show(ramp, _constant("EXPIRY_MAX_MS") + 1))
	said.append("short-levels " + _panel.show_levels(_shorter(_stripes()), 0))
	if _case == "stripes":
		said.append("ramp " + _panel.show(ramp, 0))
		said.append("stripes " + _panel.show_levels(_stripes(), 0))
	elif _case == "clear":
		said.append("ramp " + _panel.show(ramp, 0))
		said.append("clear " + _panel.clear())
	elif _case == "close":
		said.append("ramp " + _panel.show(ramp, 0))
		_panel.close()
		said.append("after-close " + _panel.show(ramp, 0) + " " + _panel.clear() + " " + str(_panel.rate()))
	else:
		said.append("stripes " + _panel.show_levels(_stripes(), 0))
		said.append("ramp " + _panel.show(ramp, 0))
	return said


# A panel that does not read: every picture is handed over or dropped at
# once, and none is waited for.
func _flood() -> PoolStringArray:
	var said := PoolStringArray()
	said.append("open " + _panel.open())
	var ramp := _ramp()
	var answers := {}
	var slowest := 0
	for _i in 200:
		var started := OS.get_ticks_usec()
		var answer: String = _panel.show(ramp, 2000)
		slowest = int(max(slowest, OS.get_ticks_usec() - started))
		answers[answer] = answers.get(answer, 0) + 1
	var words := answers.keys()
	words.sort()
	for word in words:
		said.append("%s %d" % [word, answers[word]])
	said.append("slowest-us %d" % slowest)
	return said
