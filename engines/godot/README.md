# Godot

For Godot 4.7, in **beta**: a Godot 4 game needs a display server, which
only a runtime profile MUN OS does not have yet would give, so what is here
may change and no game package is made yet (see below). Checked with
exactly one build: 4.7.2-stable, the official Linux ARM64 editor, which
`fetch.sh` downloads and verifies by its SHA-512.
No other version has been tried; a report of one that works, or does not,
is welcome.

| Part | State |
| --- | --- |
| `addons/mun/mun.gd`: session facts (the option of the game's menu included), restored save, acknowledged saves, in GDScript | Tested with the pinned engine build against the session simulator |
| `samples/hello-mun-godot`: the sample (count, sound, save, exit) | Builds with `mdk build`: the engine as entry, the exported pack as content. In the simulator it draws through the session's display server with the engine's Vulkan renderer on a software device, and the server's own screenshot shows it; never on a real display |
| `template/`: the MUN build of the engine | Built from the release's source archive in the SDK environment. In the simulator it starts the game's pack from the card's content with no arguments, saves, and ends cleanly on SIGTERM; `mdk check` finds it hardened |
| A game package for a console | **Not yet**: a Godot 4 game needs a display server, and the profile that would give one is a beta, the devkit's own reading of a profile MUN OS does not have yet. See below |

## The adapter

Copy or link `addons/mun` into the project and add the autoload. The
add-on is under MIT No Attribution: it becomes part of your project with
nothing to include.

```ini
[autoload]
Mun="*res://addons/mun/mun.gd"
```

```gdscript
func _ready() -> void:
    var loaded := Mun.save_load()
    if loaded["status"] == Mun.Status.OK and loaded["schema"] == SAVE_SCHEMA:
        apply(loaded["data"])

func save_progress() -> void:
    var result: Dictionary = await Mun.save_write(state(), SAVE_SCHEMA)
    if result["status"] == Mun.Status.OK:
        hud.show_saved()                      # only now: the card holds it
    elif result["status"] != Mun.Status.UNAVAILABLE:
        hud.show_not_saved(result.get("code", ""))
```

No native code is involved: Godot 4.7's `StreamPeerUDS` (part of the engine
core, so a reduced export template keeps it) speaks the console's save
socket, and `save_write` waits across frames instead of blocking one. In
the editor and in desktop builds every call reports `UNAVAILABLE`.

Numbers come back from a save as floating point, as JSON has one number
type in the engine: convert with `int()` what was saved as an integer.

A game that offers options of its own menu (the main README's
[*The card*](../../README.md#the-card)) reads the one it was started from
in `Mun.menu_entry`: the option's ID, or empty for Play.

## The MUN build of the engine

```sh
./mdk env build                    # the SDK environment, once
engines/godot/template/build.sh    # the Vulkan renderers; `build.sh gl` for OpenGL without Vulkan
```

It leaves `mun-godot4` (or `mun-godot4-gl`) in `.local/godot/<version>/mun/`,
with the engine's licence texts and a record of what was built. It is the
release's own source archive, built for size without what a console game
cannot use, with three things added:

- **The game's pack taken from the card's content.** A console starts the
  entry with no arguments. Started that way in a session, this build is
  given `--main-pack $MUN_CONTENT_DIR/game.pck`, the engine's own option.
  (`template/modules/mun`; the same as in the Godot 3 build.)
- **A console's stop as the engine's own quit.** The stock engine installs
  no handler for SIGTERM and dies by it. With the module the scene tree is
  asked to quit with status 0, nodes get their notifications, and the
  process exits by itself: 0.04 s in the simulator.
- **A fix for an exit that never ends under Wayland**
  (`template/patches/`): the engine's thread that waits on the display
  could be left waiting for ever when the game closed. It follows the change
  proposed to the engine (godotengine/godot#123946) and goes when a release
  carries it. In the simulator, under its display server, the sample was
  stopped four times and quit four times in a row, each ending with status 0.

and the devkit's hardening options. The program links against `libm.so.6`
and `libc.so.6` only; everything else the engine opens by name once it
runs.

## A game

To start one of your own, `./mdk new NAME --engine godot4` copies the sample
below under your name, with the adapter as the project's own copy;
[Your first MUN game](../../docs/first-game.md) walks through it.

[`samples/hello-mun-godot`](../../samples/hello-mun-godot) is the model:
the Godot project in `game/` with one export preset, and beside it a
`mun-project.toml` whose entry is the engine and whose content is the pack.
`mdk build` exports the pack with the pinned editor
(`template/export-pack.sh`) and checks the result.

```sh
cd samples/hello-mun-godot
../../mdk build
../../mdk sim --container --env "MUN_HELLO_SCRIPT=up up save wait quit"
../../mdk sim --container --stop-when ready --screenshot build/screen.png \
    --env "MUN_HELLO_SCRIPT=up up idle:20 ready idle:100000"
```

The simulator gives the session a display server of its own, as a console
would, and the second line leaves the server's picture of the screen in
`build/screen.png`.

The editor keeps its own state in `game/.godot/` (its caches, and after an
export the export's credentials). It belongs to one computer: the sample
and a project made by `mdk new` leave it out of Git, and `mdk new` does not
copy it. The identifiers it writes beside scripts (`*.uid`) are files of the
game.

## Not settled

- **The profile.** A Godot 4 game draws through a display server, which
  `linux-arm64-gl-v0` does not have. The sample names
  `linux-arm64-wayland-v0`, a **beta**: the devkit's own early reading of a
  profile with a compositor and Vulkan 1.3, which MUN OS does not have yet;
  its name and what it promises may change. `mdk check` says so
  (`W-PROFILE-BETA`) and `mdk pack` makes no game package for it yet.
- **What the engine opens when it runs.** With a real display it loads the
  Wayland client libraries, `libxkbcommon.so.0`, `libvulkan.so.1` or
  `libEGL.so.1` with `libGLESv2.so.2`, and a sound library.
  `mdk sim --container --libraries` lists what a run did load and what of
  it the profile does not promise. With the headless display used in the
  simulator the list is short and says little about a console.
- **A real display, a GPU, sound and a controller**: not tried here. The
  simulator's display server has no screen and its Vulkan device is
  software.

## Fetching the engine

`engines/godot/fetch.sh` downloads the pinned release into `.local/godot/`
and verifies it by SHA-512; `fetch.sh source` also fetches the source, for
building export templates.
