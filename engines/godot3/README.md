# Godot 3

For games made with Godot 3, a part of the devkit like the native sample:
everything below was seen in the build environment and the session
simulator, and an earlier build of the same engine version was played on a
console ([*On a console*](#on-a-console)).

A Godot 3 game for MUN is two files. The entry is the engine, the same file
for every game: the **MUN build** of
[FRT](https://github.com/efornara/frt), the Godot 3 platform for
single-board computers. The game itself is its pack, `game.pck`, in the
card's content. (A game may instead carry its pack inside the executable
and keep other data in the content: the engine then starts as it always
does. The sample and this page follow the two-file shape.) One engine build
is used and checked, the one named in [`engine.pin`](engine.pin).

| Part | State |
| --- | --- |
| `addons/mun/mun.gd`: session facts (the option of the game's menu included), restored save, acknowledged saves, in GDScript | Tested with the pinned build against the session simulator |
| `Mun.front_display()`: the console's front display, experimental as it is in MUN OS | The devkit's C client compiled into the MUN build of the engine. Tested in the simulator's panel: its pictures, refusals, a cleared, closed or busy panel, and a game without one. With FRT's own build, also tested, it answers "unavailable" |
| `template/`: the MUN build of the engine | Built from the pinned sources in the SDK environment; `mdk check` finds it hardened and, in what it links against, inside the profile. What it loads to draw is in [*What the engine loads to draw*](#what-the-engine-loads-to-draw) |
| `samples/hello-mun-godot3`: the sample (count, sound, save, exit) | Builds, checks and runs in the simulator, drawn off screen in software |
| On a console | An earlier build drew, took a controller, saved and restored. **Not tried yet**: this build, with the front display's client |

## The adapter

Copy or link `addons/mun` into the project and add the autoload. The
add-on is under MIT No Attribution: it becomes part of your project with
nothing to include.

```ini
[autoload]
Mun="*res://addons/mun/mun.gd"
```

```gdscript
func _ready():
    var loaded = Mun.save_load()
    if loaded["status"] == Mun.Status.OK and loaded["schema"] == SAVE_SCHEMA:
        apply(loaded["data"])

func save_progress():
    var result = yield(Mun.save_write(state(), SAVE_SCHEMA), "completed")
    if result["status"] == Mun.Status.OK:
        hud.show_saved()                      # only now: the card holds it
    elif result["status"] != Mun.Status.UNAVAILABLE:
        hud.show_not_saved(result.get("code", ""))
```

`save_write` waits for the console across frames and always answers on a
later one, so it is called with `yield`. In the editor, in desktop builds
and with an engine that has no `StreamPeerUDS`, a save reports
`UNAVAILABLE` (a wrong argument is still said first).

Numbers come back from a save as floating point, as JSON has one number
type in the engine: convert with `int()` what was saved as an integer.

A game that offers options of its own menu (the main README's
[*The card*](../../README.md#the-card)) reads the one it was started from
in `Mun.menu_entry`: the option's ID, or empty for Play.

`Mun.language` is the console's language, as the console told it: a code
of two lowercase letters (`"en"`, `"es"`), or empty when none was told.
That is outside a session, on a MUN OS that tells games no language (the
revision the devkit is pinned to is one), or when what was told is not
such a code. It is read once, as the game starts. A console tells only
languages it has; which of them the game has, and what it shows for one it
lacks, is the game's to decide. `mdk sim --language CODE` tells it in the
simulator, as the MUN OS in use would.

## The MUN build of the engine

```sh
./mdk env build                      # the SDK environment, once
engines/godot3/template/build.sh     # minutes the first time; less after
```

It leaves, in `.local/godot3/<release>/mun/`:

| File | What it is |
| --- | --- |
| `mun-godot3` | The engine a game ships as its entry |
| `mun-godot3-debug` | The same with script checks, for trying a game |
| `licenses/` | The texts a game that ships the engine includes: Godot's licence and third-party notices, and FRT's licence |
| `build.txt` | What was built: sources, options, the environment's versions, hashes, and one `inputs:` value over everything the build was made from |

The engine is built once and stays there when the devkit is updated. If
what it is made from changed (its module, the C client compiled into it,
the recipe or the pinned sources), `mdk build`, `check`, `pack` and `sim`
say so with the command that builds it again (`W-ENGINE-STALE`): until
then the game goes on with the engine as it was.

The sources are FRT's branch of Godot 3 and FRT itself, each as the archive
of one commit, verified by SHA-512. They are built unchanged, with four
things added:

- **A stream for UNIX sockets** (`StreamPeerUDS`, in
  `template/modules/mun`), which Godot 3 lacks and the console's save
  service needs. A card's content is not executable, so a GDNative library
  there could not be loaded: it has to be inside the engine.
- **The game's pack taken from the card's content.** A console starts the
  entry with no arguments, in the session's working directory. The engine
  looks for its main pack inside the executable, beside it and in the
  working directory, never in the content. Started with no arguments in a
  session, this build is given `--main-pack $MUN_CONTENT_DIR/game.pck`, the
  engine's own ordinary option. With any argument it starts as usual.
- **The front display's client** (`client/c/mun_display.c`, and `mun.c`
  for the names of its statuses, compiled into the module as they are):
  the engine class `MunFrontDisplay`, which the adapter gives scripts
  ([*The front display*](#the-front-display)). The panel is a socket no
  stream of the engine speaks to, and the code that does has to be inside
  the engine, as the stream's does.
- **The devkit's hardening options**, the ones in `mk/hardening.mk`.

The C library's vector math functions are left out, so the program links
against `libSDL2-2.0.so.0`, `libm.so.6`, `libc.so.6` and the loader,
`ld-linux-aarch64.so.1`, and nothing outside the profile's record. The engine is still compiled with its own fast-math
options; what leaving those functions out costs in speed was not measured.

## The front display

A game that declares the console's front display (`[front_display]` in
`mun-project.toml`; [docs/front-display.md](../../docs/front-display.md))
draws on it through `Mun.front_display()`. It is experimental, as the
panel is in MUN OS.

```gdscript
var panel

func _ready():
    panel = Mun.front_display()
    panel.open()                          # waits about 100 ms at most, once

func _process(_delta):
    if time_for_a_picture():              # at most panel.rate() a second (30)
        panel.show(score_picture(), 2000) # "busy": dropped; send the next when it is due

func _exit_tree():
    panel.clear()
    panel.close()
```

- Each call answers a word: `"ok"`, `"busy"`, `"unavailable"`,
  `"argument"`, `"protocol"` or `"no_memory"`. None needs handling: with no
  panel (none declared, a console without one, a panel that went) every
  call is `"unavailable"` and does nothing.
- `show(picture, expiry_ms)` takes a `PoolByteArray` of 16,384 bytes, one
  a pixel from the top row, 0 dark to 255 full (a pixel's level is its
  value divided by 16); `show_levels(frame, expiry_ms)` the panel's own
  layout, 8,192 bytes, two pixels a byte. A picture of another size or an
  expiry outside 0 to 600,000 ms is `"argument"`, and nothing is sent.
- One object a session: `open()` connects once, and a second `open()` is
  `"argument"`. A picture still up after `close()` stays until its expiry
  or the end of the session: `clear()` first takes it down at once.
- In the MUN build the object is the engine class `MunFrontDisplay`, the
  devkit's C client (`client/c/mun_display.h` documents it). With FRT's
  own build, in the editor or in a desktop export it is the adapter's own
  stand-in, which runs the same checks of its arguments and answers
  `"unavailable"` to the rest.

What is established: every call, the pictures as the simulated panel
takes them, a busy panel and a game without one, with the MUN build in
`mdk sim --container`, and the stand-in with FRT's own build
(`tests/test_godot3_front_display.py`). Not yet on a console.

## A game

To start one of your own, `./mdk new NAME --engine godot3` copies the sample
below under your name, with the adapter as the project's own copy;
[Your first MUN game](../../docs/first-game.md) walks through it.

[`samples/hello-mun-godot3`](../../samples/hello-mun-godot3) is the model:
the Godot project in `game/`, and beside it a `mun-project.toml` whose
entry is the engine and whose content holds the pack.

```sh
cd samples/hello-mun-godot3
../../mdk build
../../mdk check
../../mdk sim --container --env SDL_VIDEODRIVER=offscreen --env SDL_AUDIODRIVER=dummy \
    --env "MUN_HELLO_SCRIPT=up up save wait quit"
```

The sample's resources are text, so its pack is written by
`template/pack.py`, which packs `game/` as it is and imports nothing. A
game with imported resources (pictures, sounds, fonts) needs the pack the
Godot editor exports. `build/` is output: every build writes
`build/content/game.pck` again, so a pack put there by hand is replaced by
the next build. The order is:

1. Export the pack with the editor (Project > Export > Export PCK/Zip) to a
   file outside `build/`, for example `export/game.pck`.
2. Name it in `mun-project.toml`: `run = "make PCK=export/game.pck"`.
3. `mdk build` copies it to `build/content/game.pck`; `mdk check`, `mdk sim`
   and `mdk pack` then use that copy. The exported file is read, never
   written.
4. After a change to the game, export again and build again.

Keep `application/run/flush_stdout_on_print` on in `project.godot`, as the
sample has it. Without it the engine keeps what `print()` writes until the
game ends, and a game that is killed or crashes loses all of it.

The same export from a terminal, from the project's folder:

```sh
godot --no-window --path game --export-pack "Linux/X11" ../export/game.pck
```

`godot` is the Godot editor of the version in [`engine.pin`](engine.pin) (on macOS,
`Godot.app/Contents/MacOS/Godot`); a newer Godot 3 exports a pack this
engine refuses. `Linux/X11` is the name of one of the project's export
presets, which the editor keeps in `game/export_presets.cfg` once one is
added in Project > Export. The pack's path is read from `game/`, hence the
`../`. Whatever the editor has not imported yet it imports first. The
editor opens a connection to a display even with `--no-window`: on Linux
it needs a desktop session.

A file that is not a pack the engine would open is refused, by the build
and again by `mdk check` and `mdk pack` on the copy in `build/content/`
(`E-GODOT-PACK`): an empty file, another kind of file, one cut short, one
exported by Godot 4 or by a Godot 3 newer than this engine, or one without
the project's settings. The same question from a terminal is
`python3 engines/godot3/template/pack.py --check FILE.pck`. It looks at
the pack's header and index as the engine does when it opens one, and reads
no resource: a pack that passes can still lack a scene the game loads.

When each look happens: the build looks at the file `PCK=` names, every
time it copies it. `mdk check` and `mdk pack` look at
`build/content/game.pck` when the project's `mun-devkit.lock.json` says
`"engine": "godot3"`, which is what `mdk new --engine godot3` writes. A
project without that file, or without `engine` in it, is taken for a
program in C and its data is its own business: a Godot 3 project made
another way gets the second look by adding that line. A lock that is
damaged or names an unknown engine is an error (`E-DEVKIT-LOCK`), not a
program in C.

The devkit's tests run this order with a pack made by its own packer
standing in for the editor's: their Linux environment has no display for an
editor. An export by the official Godot editor of that version for macOS, with the
command above, was run through it once, from a project `mdk new --engine
godot3` made and given a picture, a sound and a font to import. The pack
passed both looks. In the simulator the engine loaded from it the picture,
with the pixels it was given, the sound, with its rate and length, and the
font, and the game saved and then restored its save. Exported a second
time, the pack was the same bytes. A pack exported this way was in the game
played on a console ([*On a console*](#on-a-console)).

The editor keeps its own state in `game/.import/`. It belongs to one
computer: the sample and a project made by `mdk new` leave it out of Git,
and `mdk new` does not copy it.

The engine is others' work under their own licences. The sample puts their
texts on the card, in `content/licenses/`; a game that ships the engine
does the same, or shows them in its credits.

`mdk check` adds one remark for such a project: it did not see the engine
being compiled, so the one option that leaves no mark in a program
(stack-clash protection) is known from `build.txt` only.

Two things about how the engine behaves, both seen in the simulator:

- **Script errors.** The engine a game ships leaves out checks the debug
  one makes. Comparing values of two types, for one, is reported by the
  debug engine and passes unseen in the other, where the script goes on
  with no defined result. Run your game with `mun-godot3-debug`
  (`../../mdk build` after setting `ENGINE` in the sample's Makefile, or
  `make ENGINE=mun-godot3-debug`) before trusting a run with the other.
- **Being stopped.** On SIGTERM, which is how a console stops a game, the
  engine ends its loop and exits with code 0, in the simulator well within
  the console's three seconds. The game is not asked:
  no quit request reaches it. Its nodes leave the tree as on any quit, so
  `_exit_tree` is the last code that runs: keep it short, and do not start
  a save there.

## What the engine loads to draw

It asks SDL for an OpenGL ES context, and SDL then loads `libGLESv2.so.2`,
and `libudev.so.1` to find input devices. `mdk check` does not see them: it
reads what a program links against, not what it loads later. `mdk sim
--container --libraries` does. The MUN OS revision the devkit is pinned to
promises both to the GL profile; an earlier one does not, and its system
image lacks them ([compatibility](../../docs/compatibility.md#engines)).

## On a console

On 20 December 2026 a game made with this part of the devkit was played on
a console. It had the engine as `template/build.sh` built it on 16
December (the same version and sources; the front display's client was
added later) and a pack exported by the Godot editor.
[Compatibility](../../docs/compatibility.md#what-a-console-has-shown) has
the versions and the whole list.

- **Seen:** the engine drew through SDL's KMS/DRM driver with OpenGL ES
  2.0 on the console's GPU, took a controller, saved, got its save back
  after power cycles, and ended when the system button asked it to.
- **Not seen:** the build with the front display's client, which has run
  only in the simulator and in MUN OS's virtual console; the frame rate; a
  game of any size.

## Changing the engine build

`engine.pin` is the only file that names the build: the FRT release, the
engine version it reports, the source archives and every hash. To move to
another one, change those lines, run `fetch.sh` and `template/build.sh`,
then the tests. A test fails if the version is written anywhere else in the
repository. That is enough while FRT keeps the names of its release files
and of what its build produces; if those change, the two scripts change too.

## The stock build

`engines/godot3/fetch.sh` downloads FRT's own release of the same version,
its release and debug files, into `.local/godot3/` and verifies them by
SHA-512. The adapter is also tested with it: it starts, reads the session's
facts and the restored save, and cannot save. Its release file needs
`libmvec.so.1`, which the profile's record does not list.
