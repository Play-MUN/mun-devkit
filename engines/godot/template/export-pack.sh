#!/bin/sh
# Copyright 2026 Iván Moreno Mendoza
# SPDX-License-Identifier: Apache-2.0
# Export a Godot 4 project's pack with the pinned editor, inside the SDK
# environment (`mdk build` runs it there):
#
#   export-pack.sh PROJECT_DIR OUT.pck [PRESET]
#
# The project is exported from a copy, links followed, so the editor's
# import cache is never written into the game's folder. PRESET is the name
# of a preset in the project's export_presets.cfg (default: MUN).
set -eu
project=${1:?usage: export-pack.sh PROJECT_DIR OUT.pck [PRESET]}
out=${2:?usage: export-pack.sh PROJECT_DIR OUT.pck [PRESET]}
preset=${3:-MUN}
here=$(cd "$(dirname "$0")" && pwd)
version=$(sed -n 's/^version=//p' "$here/../fetch.sh")
editor=$here/../../../.local/godot/$version/Godot_v${version}_linux.arm64
[ -x "$editor" ] || { echo "export-pack.sh: the pinned editor is not there: run engines/godot/fetch.sh" >&2; exit 1; }
work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT
cp -RL "$project" "$work/game"
mkdir -p "$(dirname "$out")"
target=$(cd "$(dirname "$out")" && pwd)/$(basename "$out")
# The editor says a great deal while it imports; its words are kept for a failure.
"$editor" --headless --path "$work/game" --export-pack "$preset" "$target" > "$work/export.log" 2>&1 ||
    { tail -30 "$work/export.log" >&2; exit 1; }
[ -s "$target" ] || { tail -30 "$work/export.log" >&2; echo "export-pack.sh: no pack was written" >&2; exit 1; }
echo "$out: exported with Godot $version"
