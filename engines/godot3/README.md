# Godot 3

For games made with Godot 3. Experimental: everything below was seen in
the session simulator, and nothing yet on a console.

A Godot 3 game for MUN is two files. The entry is the engine, the same file
for every game: the **MUN build** of
[FRT](https://github.com/efornara/frt), the Godot 3 platform for
single-board computers. The game itself is its pack, `game.pck`, in the
card's content. One engine build is used and checked, the one named in
[`engine.pin`](engine.pin).

| Part | State |
| --- | --- |
| `addons/mun/mun.gd`: session facts, restored save, acknowledged saves, in GDScript | Tested with the pinned build against the session simulator |
| `template/`: the MUN build of the engine | Built from the pinned sources in the SDK environment; `mdk check` finds it hardened and inside the profile |
| `samples/hello-mun-godot3`: the sample (count, sound, save, exit) | Builds, checks and runs in the simulator, drawn off screen in software |
| On a console | **Not tried yet**: a display, a sound device, a controller, a real card |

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

`save_write` never blocks a frame and always answers on a later one, so it
is called with `yield`. In the editor, in desktop builds and with any engine
build other than the MUN one, every call reports `UNAVAILABLE`.

Numbers come back from a save as floating point, as JSON has one number
type in the engine: convert with `int()` what was saved as an integer.

## The MUN build of the engine

```sh
./mdk env build                      # the SDK environment, once
engines/godot3/template/build.sh     # a few minutes the first time
```

It leaves, in `.local/godot3/<release>/mun/`:

| File | What it is |
| --- | --- |
| `mun-godot3` | The engine a game ships as its entry |
| `mun-godot3-debug` | The same with script checks, for trying a game |
| `licenses/` | The texts a game that ships the engine includes: Godot's licence and third-party notices, and FRT's licence |
| `build.txt` | What was built: sources, options, the environment's versions, hashes |

The sources are FRT's branch of Godot 3 and FRT itself, each as the archive
of one commit, verified by SHA-512. They are built unchanged, with three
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
- **The devkit's hardening options**, the ones in `mk/hardening.mk`.

The C library's vector math functions are left out, so the program needs
`libSDL2-2.0.so.0`, `libm.so.6` and `libc.so.6` and no library outside the
profile's record.

## A game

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

For your own game, export the pack with the Godot editor (Project > Export
> Export PCK/Zip) and put it at `build/content/game.pck`. The sample's
resources are text, so it uses `template/pack.py`, which packs a folder as
it is and imports nothing.

`mdk check` adds one remark for such a project: it did not see the engine
being compiled, so the one option that leaves no mark in a program
(stack-clash protection) is known from `build.txt` only.

Two things about how the engine behaves, both seen in the simulator:

- **Script errors.** The engine a game ships does not check scripts: an
  error in one is not reported, and the script goes on with no defined
  result. Run your game with `mun-godot3-debug` (`ENGINE` in the sample's
  Makefile) before trusting a run with the other.
- **A console's stop.** On SIGTERM the engine ends its loop and exits with
  code 0, well within the console's three seconds. The game is not asked:
  no quit request reaches it. Its nodes leave the tree as on any quit, so
  `_exit_tree` is the last code that runs: keep it short, and do not start
  a save there.

## Changing the engine build

`engine.pin` is the only file that names the build: the FRT release, the
engine version it reports, the source archives and every hash. To move to
another one, change those lines, run `fetch.sh` and `template/build.sh`,
then the tests. A test fails if the version is written anywhere else in the
repository.

## The stock build

`engines/godot3/fetch.sh` downloads FRT's own release of the same version,
its release and debug files, into `.local/godot3/` and verifies them by
SHA-512. The adapter is also tested with it: it starts, reads the session's
facts and the restored save, and cannot save. It needs `libmvec.so.1`,
which the profile's record does not list.
