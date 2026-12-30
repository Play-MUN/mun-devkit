# Copyright 2026 Iván Moreno Mendoza
# SPDX-License-Identifier: Apache-2.0
#
# An editor plugin of tests/test_godot_stable_ids.py that reads a 3D format
# of its own, as a game's may: a text file with the name of a node a line.
# Godot's scene importer makes the scene, and no list of 3D file names has
# the format: only the record of its import says what it is.
@tool
extends EditorPlugin


class Boxes extends EditorSceneFormatImporter:
	func _get_extensions() -> PackedStringArray:
		return PackedStringArray(["box"])

	func _import_scene(path: String, _flags: int, _options: Dictionary) -> Object:
		var root := Node3D.new()
		for line in FileAccess.get_file_as_string(path).split("\n", false):
			var part := Node3D.new()
			part.name = line
			root.add_child(part)
			part.owner = root
		return root


var boxes := Boxes.new()


func _enter_tree() -> void:
	add_scene_format_importer_plugin(boxes)


func _exit_tree() -> void:
	remove_scene_format_importer_plugin(boxes)
