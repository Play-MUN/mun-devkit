# Godot 3

For games made with Godot 3. Experimental. Checked with exactly one engine
build, the one named in [`engine.pin`](engine.pin): a release of
[FRT](https://github.com/efornara/frt), the Godot 3 platform for
single-board computers, for Linux ARM64. `fetch.sh` downloads it and
verifies it by SHA-512. No other build has been tried; a report of one that
works, or does not, is welcome.

| Part | State |
| --- | --- |
| `addons/mun/mun.gd`: session facts and the restored save, in GDScript | Tested with the pinned build against the session simulator |
| Saving | **Not yet**: Godot 3 has no UNIX-socket stream, so `save_write` answers `UNAVAILABLE` |
| `samples/hello-mun-godot3`: the probe (count, sound, exit) | Runs in the SDK environment, drawn off screen in software; never on a display or a console yet |
| A packed game for a console | **Not yet**: see below |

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

`save_write` always answers on a later frame, so it is called with `yield`
today and will be once it saves. In the editor and in desktop builds every
call reports `UNAVAILABLE`.

Numbers come back from a save as floating point, as JSON has one number
type in the engine: convert with `int()` what was saved as an integer.

## Changing the engine build

`engine.pin` is the only file that names the build: the FRT release, the
engine version it reports and the hashes of its two files. To move to
another one, change those lines, run `fetch.sh` and then the tests. A test
fails if the version is written anywhere else in the repository.

The pin has two files of the same build. The release file is what a game
ships. It does not check scripts: an error in one is not reported, and the
script goes on with no defined result. The debug file reports script
errors, so the adapter's tests run with it. Try your own game with the
debug file before trusting a run with the release one.

## What was seen with the pinned build

In the SDK environment, with the session simulator. Nothing here was seen
on a console.

- **It starts with the profile's libraries.** The release file is a
  position-independent executable of 30.6 MiB, under the 64 MiB a console
  allows. It needs `libSDL2-2.0.so.0`, `libm.so.6`, `libmvec.so.1` and
  `libc.so.6`, with glibc symbols up to 2.40. `libmvec.so.1` comes with
  glibc and is not yet in this repository's record of `linux-arm64-gl-v0`.
- **It draws.** FRT presents through SDL 2 and OpenGL ES, with no window
  system of its own, which is what MUN OS's runtime profiles offer a game.
  In the environment the probe draws off screen with Mesa's software
  renderer; a real display has not been tried.
- **A console's stop ends it cleanly.** On SIGTERM FRT ends its loop and
  the process exits with code 0, in well under the console's three seconds.
  The game is not asked: no quit request reaches it. Its nodes leave the
  tree as on any quit, so `_exit_tree` is the last code that runs: keep it
  short, and do not start a save there.

## What a game for a console still needs

None of this is in the repository yet.

1. **Saving.** The console takes a save over a UNIX socket and answers
   once the card holds it. Godot 3 has no stream for such a socket, and a
   card's content is not executable, so a GDNative library there cannot be
   loaded: the stream has to be a module compiled into the engine.
2. **Starting the game's pack with no arguments.** A console starts one
   executable with no arguments, in the session's working directory, and
   the game's `game.pck` is in the card's content. The engine looks for its
   main pack inside the executable, beside it and in the working directory:
   none of them is the content. A small boot pack inside the executable
   that loads `game.pck` afterwards comes too late for what the engine
   reads before any script runs, such as the project's settings, its
   translations and its audio bus layout. The engine has to take the main
   pack from the content directory itself.
3. **Hardening.** The stock release file has RELRO and a non-executable
   stack, and lacks immediate binding and branch protection: a project
   using it sets `hardening = "report"`.

The first two lead to the same step: building the engine from pinned
sources in the SDK environment, with a small module for the socket and the
main pack taken from `MUN_CONTENT_DIR`. The same build can then be
compiled with the devkit's hardening options.

## Fetching the engine

`engines/godot3/fetch.sh` downloads the pinned build's release and debug
files into `.local/godot3/` and verifies them by SHA-512. It needs `curl`
and `python3`.
